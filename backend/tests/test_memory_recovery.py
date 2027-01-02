"""FEI-88: startup recovery keeps the existing embedding space and records."""
from pathlib import Path
from threading import Event, Thread
from types import SimpleNamespace
from unittest.mock import patch

import chromadb
import httpx
import pytest
from openai import APIConnectionError

from app.memory.memory_manager import EmbeddingDimConflict, MemoryManager
from app.memory.recovery import MemoryRecoveryWorker


def transient():
    return APIConnectionError(request=httpx.Request("POST", "https://example.invalid/embeddings"))


class FakeOpenAI:
    def __init__(self, value):
        self.value = value
        self.embeddings = self

    def with_options(self, **kwargs):
        return self

    def create(self, **kwargs):
        if isinstance(self.value, Exception):
            raise self.value
        return SimpleNamespace(data=[SimpleNamespace(embedding=self.value)])


@pytest.fixture
def existing(tmp_path, monkeypatch):
    root = tmp_path / "memory"
    chroma = chromadb.PersistentClient(path=str(root))
    metadata = {"embedding_model": "synthetic-original", "embedding_dim": "1024",
                "hnsw:space": "cosine"}
    collection = chroma.get_or_create_collection("user_memories", metadata=metadata)
    collection.add(ids=["synthetic-id"], embeddings=[[0.1] * 1024],
                   documents=["synthetic-only"], metadatas=[{"user_id": "synthetic-user"}])
    monkeypatch.setenv("EMBEDDINGS_PROVIDER_ID", "")
    monkeypatch.setenv("api_key", "synthetic-key")
    monkeypatch.setenv("EMBEDDINGS_BASE_URL", "https://example.invalid")
    monkeypatch.setenv("EMBEDDINGS_MODEL", "synthetic-original")

    def assert_unchanged():
        assert collection.count() == 1
        assert collection.metadata == metadata
        assert collection.get(ids=["synthetic-id"])["documents"] == ["synthetic-only"]
    yield root, assert_unchanged
    assert_unchanged()


def fake_dummy(manager):
    manager.embed_model = "dummy"
    manager._dummy_embed = True
    manager._dummy_embed_dim = 384


def test_transient_startup_existing_store_is_recoverable_without_fallback(existing, monkeypatch):
    root, check = existing
    calls = []
    monkeypatch.setattr(MemoryManager, "_init_local_embed", lambda self: calls.append(True))
    with patch("app.memory.memory_manager.OpenAI", return_value=FakeOpenAI(transient())):
        with pytest.raises(APIConnectionError) as error:
            MemoryManager(persist_dir=str(root))
        assert error.value.retryable_cloud_startup is True
    assert not calls
    check()
    with patch("app.memory.memory_manager.OpenAI", return_value=FakeOpenAI([0.1] * 1024)):
        recovered = MemoryManager(persist_dir=str(root), recover_existing=True)
        assert recovered.embed_dim == 1024
        assert recovered.embed_model == "synthetic-original"
        assert recovered.collection.count() == 1
    check()


def test_wrong_dimension_remains_fail_closed(existing):
    root, check = existing
    with patch("app.memory.memory_manager.OpenAI", return_value=FakeOpenAI([0.2] * 384)):
        with pytest.raises(EmbeddingDimConflict) as error:
            MemoryManager(persist_dir=str(root), recover_existing=True)
        assert not getattr(error.value, "retryable_cloud_startup", False)
    check()


def test_wrong_model_same_dimension_not_recoverable(existing, monkeypatch):
    root, check = existing
    monkeypatch.setenv("EMBEDDINGS_MODEL", "synthetic-different")
    with patch("app.memory.memory_manager.OpenAI", return_value=FakeOpenAI([0.1] * 1024)):
        with pytest.raises(RuntimeError, match="模型冲突"):
            MemoryManager(persist_dir=str(root), recover_existing=True)
    check()


def test_recovery_never_falls_back_on_cloud_failure(existing, monkeypatch):
    root, check = existing
    calls = []
    monkeypatch.setattr(MemoryManager, "_init_local_embed", lambda self: calls.append(True))
    with patch("app.memory.memory_manager.OpenAI", return_value=FakeOpenAI(transient())):
        with pytest.raises(APIConnectionError):
            MemoryManager(persist_dir=str(root), recover_existing=True)
    assert not calls
    check()


def test_recovery_does_not_create_missing_database(existing, tmp_path):
    missing = tmp_path / "missing-db"
    with patch("app.memory.memory_manager.OpenAI", return_value=FakeOpenAI([0.1] * 1024)):
        with pytest.raises(RuntimeError, match="will not create"):
            MemoryManager(persist_dir=str(missing), recover_existing=True)
    assert not missing.exists()


def test_recovery_refuses_missing_collection(existing):
    root, check = existing
    with patch("app.memory.memory_manager.OpenAI", return_value=FakeOpenAI([0.1] * 1024)):
        with pytest.raises(Exception):
            MemoryManager(collection_name="not-present", persist_dir=str(root), recover_existing=True)
    names = chromadb.PersistentClient(path=str(root)).list_collections()
    assert "not-present" not in [getattr(item, "name", item) for item in names]
    check()


def test_recovery_refuses_injected_embedding(existing):
    root, check = existing
    with pytest.raises(ValueError, match="injected"):
        MemoryManager(persist_dir=str(root), recover_existing=True, embedding_fn=lambda _: [0.1]*1024)
    check()


def test_worker_recovers_once_after_transient():
    calls, published, errors = [], [], []
    done = Event()
    def factory():
        calls.append(1)
        if len(calls) == 1:
            raise TimeoutError()
        return "known-backend"
    def publish(manager):
        published.append(manager)
        done.set()
    worker = MemoryRecoveryWorker(factory, publish, errors.append,
                                  lambda e: isinstance(e, TimeoutError), delays=(0, 0, 0))
    assert worker.start()
    assert not worker.start()
    assert done.wait(2)
    worker.stop()
    assert len(calls) == 2
    assert published == ["known-backend"]
    assert len(errors) == 1


def test_worker_terminal_failure_no_more_attempts():
    calls, errors = [], []
    done = Event()
    def factory():
        calls.append(1)
        raise ValueError("wrong model")
    def report(e):
        errors.append(e)
        done.set()
    worker = MemoryRecoveryWorker(factory, lambda _: pytest.fail("published"), report,
                                  lambda e: isinstance(e, TimeoutError), delays=(0, 0, 0))
    worker.start()
    assert done.wait(2)
    worker.stop()
    assert len(calls) == 1
    assert isinstance(errors[0], ValueError)


def test_worker_bounded_three_failures():
    calls, errors = [], []
    done = Event()
    def factory():
        calls.append(1)
        raise TimeoutError()
    def report(e):
        errors.append(e)
        if len(errors)==3:
            done.set()
    worker = MemoryRecoveryWorker(factory, lambda _: pytest.fail("published"), report,
                                  lambda e: True, delays=(0, 0, 0))
    worker.start()
    assert done.wait(2)
    worker.stop()
    assert len(calls)==len(errors)==3


def test_worker_shutdown_waits_and_never_publishes_after_cancel():
    entered, release, finished = Event(), Event(), Event()
    published = []
    def factory():
        entered.set()
        assert release.wait(2)
        return "candidate"
    worker = MemoryRecoveryWorker(factory, published.append, lambda _: None,
                                  lambda e: True, delays=(0,))
    worker.start()
    assert entered.wait(2)
    stop_thread = Thread(target=lambda: (worker.stop(), finished.set()))
    stop_thread.start()
    assert worker._cancel.wait(2)
    assert not finished.is_set()
    release.set()
    assert finished.wait(2)
    stop_thread.join()
    assert not published


def test_router_recovers_existing_store_and_new_pipeline_uses_same_instance(existing, monkeypatch):
    from app.memory import memory_router as router
    from app.pipeline import ChatPipeline
    from app.core import selfcheck
    from fastapi import HTTPException

    root, check = existing
    initial = transient()
    initial.retryable_cloud_startup = True
    monkeypatch.setattr(router, "use_fake_store", False)
    monkeypatch.setattr(router, "memory_manager", None)
    monkeypatch.setattr(router, "memory_init_error", initial)
    monkeypatch.setattr(router, "_recovery_worker", None)
    entered, allow, published = Event(), Event(), Event()
    calls = []
    def factory(**kwargs):
        calls.append(kwargs)
        entered.set()
        assert allow.wait(2)
        return MemoryManager(persist_dir=str(root), **kwargs)
    def worker_factory(factory, publish, report_failure, can_retry):
        def tracked_publish(manager):
            publish(manager)
            published.set()
        return MemoryRecoveryWorker(factory, tracked_publish, report_failure,
                                    can_retry, delays=(0, 0, 0))

    monkeypatch.setattr(router, "MemoryManager", factory)
    monkeypatch.setattr(router, "MemoryRecoveryWorker", worker_factory)
    with patch("app.memory.memory_manager.OpenAI", return_value=FakeOpenAI([0.1] * 1024)):
        try:
            assert router.start_memory_recovery()
            assert entered.wait(2)
            assert not router.start_memory_recovery()
            assert ChatPipeline("synthetic-user").memory is None
            with pytest.raises(HTTPException) as error:
                router.safe_call(lambda: "real", lambda: pytest.fail("fake used"))
            assert error.value.status_code == 503
            assert selfcheck._check_memory_backend()[0] == selfcheck.BROKEN
            allow.set()
            assert published.wait(3)
            manager = router.memory_manager
            assert router.memory_init_error is None
            assert ChatPipeline("synthetic-user").memory is manager
            assert selfcheck._check_memory_backend()[0] == selfcheck.OK
            assert router.safe_call(lambda: "real", lambda: pytest.fail("fake used")) == "real"
            assert manager.collection.count() == 1
            assert calls == [{"recover_existing": True}]
        finally:
            allow.set()
            router.stop_memory_recovery()
    check()


def test_router_does_not_schedule_on_permanent_or_fake_failure(monkeypatch):
    from app.memory import memory_router as router
    monkeypatch.setattr(router, "_recovery_worker", None)
    monkeypatch.setattr(router, "memory_manager", None)
    monkeypatch.setattr(router, "memory_init_error", EmbeddingDimConflict("wrong space"))
    monkeypatch.setattr(router, "use_fake_store", False)
    assert not router.start_memory_recovery()
    initial = transient()
    initial.retryable_cloud_startup = True
    monkeypatch.setattr(router, "memory_init_error", initial)
    monkeypatch.setattr(router, "use_fake_store", True)
    assert not router.start_memory_recovery()
    assert router._recovery_worker is None
