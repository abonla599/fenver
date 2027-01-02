import pytest
from app.memory.memory_manager import MemoryManager
from app.memory import signals

@pytest.mark.parametrize("endpoint", ["/v1/chat", "/v1/chat/stream"])
@pytest.mark.parametrize("utterance", [
    "这次请不要动用我的长期记忆，我叫测试甲",
    "本轮请不要参考我之前保存的记忆，我叫测试甲",
    "这次不要读取我以前的记忆，我叫测试甲",
    "For this turn please do not use my saved memories; call me Test A",
    "Please do not use any of my saved memories; call me Test A",
    "本轮不要读取我的长期记忆，我叫测试甲",
])
def test_explicit_read_optout_variants_http(client, monkeypatch, tmp_path, endpoint, utterance):
    mm = MemoryManager(persist_dir=str(tmp_path / "chroma"), embedding_fn=lambda _: [1., 0., 0., 0.])
    from copy import deepcopy
    import json
    from types import SimpleNamespace
    import app.pipeline as pipeline_mod
    from app.core import streaming
    from tests import conftest

    memory_text = "SYNTHETIC_OWNER_MEMORY"
    preference_text = "SYNTHETIC_OWNER_PREFERENCE"
    mm.add_memory("default_user", memory_text)
    mm.add_memory("synthetic-other", "SYNTHETIC_OTHER_MEMORY")
    before = mm.collection.get()
    calls = []
    seen = []
    original_search = mm.search_memory

    def spy_search(*args, **kwargs):
        calls.append("search")
        return original_search(*args, **kwargs)

    def spy_pref(owner):
        calls.append("preference")
        return preference_text

    def create(**kwargs):
        seen.append(deepcopy(kwargs["messages"]))
        msg = SimpleNamespace(content="（测试回复）", tool_calls=None,
                              model_dump=lambda: {"role": "assistant", "content": "（测试回复）"})
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)], usage=None)

    def fake_stream(model, messages, **kwargs):
        seen.append(deepcopy(messages))
        yield "（测试回复）"

    monkeypatch.setattr(pipeline_mod.memory_backend, "memory_manager", mm)
    monkeypatch.setattr(mm, "search_memory", spy_search)
    monkeypatch.setattr(pipeline_mod, "read_preference", spy_pref)
    monkeypatch.setattr(pipeline_mod, "build_client", lambda _: SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
    monkeypatch.setattr(streaming, "stream_chat", fake_stream)
    monkeypatch.setattr(streaming, "stream_chat_events", conftest.text_as_events(fake_stream))

    msgs = [
        {"role": "system", "content": "EXPLICIT_PERSONA"},
        {"role": "user", "content": "先前问题"},
        {"role": "assistant", "content": "先前回答"},
        {"role": "user", "content": utterance},
    ]
    response = client.post(endpoint, json={"model": "deepseek-chat", "messages": msgs})
    assert response.status_code == 200, response.text
    if endpoint.endswith("/stream"):
        frames = [json.loads(line[6:]) for line in response.text.splitlines()
                  if line.startswith("data: ")]
        assert any(frame.get("type") == "done" and frame.get("full_text") == "（测试回复）"
                   and frame.get("status") == "completed" for frame in frames), frames
    else:
        assert response.json()["reply"] == "（测试回复）"
    assert len(seen) == 1
    assert [m["role"] for m in seen[0]] == [m["role"] for m in msgs]
    assert seen[0][1:] == msgs[1:]
    system = seen[0][0]["content"]
    assert system.startswith("EXPLICIT_PERSONA")
    assert "今天是" in system
    assert "未删除" in system and "会话历史" in system
    assert memory_text not in system and preference_text not in system
    assert "SYNTHETIC_OTHER_MEMORY" not in system
    assert calls == []
    after = mm.collection.get()
    assert after["ids"] == before["ids"]
    assert after["documents"] == before["documents"]
    assert after["metadatas"] == before["metadatas"]

@pytest.mark.parametrize("utterance", [
    "不要删除我的长期记忆",
    "如何读取我之前保存的记忆？",
    "请使用我之前保存的记忆回答",
    "Please remember my saved preferences",
    "Can you read any of my saved memories?",
    "For this turn use my saved memories",
    "不要忘记我叫测试甲",
    "请不要记住我叫测试甲",
    "不要参考我以前的项目，我叫测试甲",
    "Do not use any of my old files; call me Test A",
])
def test_explicit_read_optout_variants_negative_controls(utterance):
    assert not signals.skip_stored_context(utterance)

@pytest.mark.parametrize("endpoint", ["/v1/chat", "/v1/chat/stream"])
def test_optout_stays_private_across_real_recovery_worker(client, monkeypatch, tmp_path, endpoint):
    """Actual HTTP paths before/after a real bounded worker; synthetic storage and provider."""
    import chromadb
    import json
    from copy import deepcopy
    from threading import Event
    from types import SimpleNamespace
    from unittest.mock import patch
    from tests.test_memory_recovery import FakeOpenAI, transient
    from app.memory import memory_router as router
    from app.memory.recovery import MemoryRecoveryWorker
    from app.core import streaming, selfcheck
    import app.pipeline as pipeline_mod
    from tests import conftest

    root = tmp_path / "synthetic-recovery"
    owner, other = "default_user", "private-synthetic-other"
    db=chromadb.PersistentClient(path=str(root))
    metadata={"embedding_model":"synthetic-recovery-space","embedding_dim":"1024","hnsw:space":"cosine"}
    coll=db.get_or_create_collection("user_memories",metadata=metadata)
    coll.add(ids=["owner-marker","other-marker"],embeddings=[[0.1]*1024,[0.1]*1024],
             documents=["ONLY_OWNER_SYNTHETIC","ONLY_OTHER_SYNTHETIC"],
             metadatas=[{"user_id":owner},{"user_id":other}])
    before=coll.get()
    monkeypatch.setenv("EMBEDDINGS_PROVIDER_ID","")
    monkeypatch.setenv("api_key","synthetic-key")
    monkeypatch.setenv("EMBEDDINGS_BASE_URL","https://example.invalid")
    monkeypatch.setenv("EMBEDDINGS_MODEL","synthetic-recovery-space")
    monkeypatch.setattr(router,"use_fake_store",False)
    monkeypatch.setattr(router,"memory_manager",None)
    monkeypatch.setattr(router,"_recovery_worker",None)
    # Obtain the real startup exception through the actual constructor.
    with patch("app.memory.memory_manager.OpenAI",return_value=FakeOpenAI(transient())):
        with pytest.raises(Exception) as e:
            MemoryManager(persist_dir=str(root))
    assert getattr(e.value,"retryable_cloud_startup",False)
    monkeypatch.setattr(router,"memory_init_error",e.value)
    entered,allow,published=Event(),Event(),Event()
    calls=[]; seen=[]; pref_calls=[]; factory_calls=[]
    def factory(**kwargs):
        factory_calls.append(kwargs)
        entered.set()
        assert allow.wait(5)
        mm=MemoryManager(persist_dir=str(root), **kwargs)
        original=mm.search_memory
        def traced(*a,**k):
            calls.append(("search",a[0]))
            return original(*a,**k)
        original_add=mm.add_memory
        def tracked_add(*a,**k):
            calls.append(("add",a[0]))
            return original_add(*a,**k)
        mm.search_memory=traced
        mm.add_memory=tracked_add
        return mm
    def worker_factory(factory,publish,report_failure,can_retry):
        def tracked_publish(manager):
            publish(manager)
            published.set()
        return MemoryRecoveryWorker(factory,tracked_publish,report_failure,can_retry,delays=(0,0,0))
    def pref(owner_arg):
        pref_calls.append(owner_arg)
        return "OWNER_PREFERENCE_SYNTHETIC"
    def create(**kwargs):
        seen.append(deepcopy(kwargs["messages"]))
        msg=SimpleNamespace(content="测试回答",tool_calls=None,
                            model_dump=lambda:{"role":"assistant","content":"测试回答"})
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)],usage=None)
    def fake_stream(model,messages,**kwargs):
        seen.append(deepcopy(messages))
        yield "测试回答"
    monkeypatch.setattr(router,"MemoryManager",factory)
    monkeypatch.setattr(router,"MemoryRecoveryWorker",worker_factory)
    monkeypatch.setattr(pipeline_mod,"read_preference",pref)
    monkeypatch.setattr(pipeline_mod,"build_client",lambda _: SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
    monkeypatch.setattr(streaming,"stream_chat",fake_stream)
    monkeypatch.setattr(streaming,"stream_chat_events",conftest.text_as_events(fake_stream))

    def ask(text):
        msgs=[{"role":"system","content":"PERSONA"},{"role":"user","content":text}]
        result=client.post(endpoint,json={"model":"deepseek-chat","messages":msgs})
        assert result.status_code==200,result.text
        if endpoint.endswith("/stream"):
            frames=[json.loads(line[6:]) for line in result.text.splitlines() if line.startswith("data: ")]
            assert any(f.get("type")=="done" and f.get("status")=="completed" for f in frames)
        else:
            assert result.json()["reply"]=="测试回答"
        assert seen[-1][0]["content"].startswith("PERSONA")
        return seen[-1][0]["content"]

    with patch("app.memory.memory_manager.OpenAI",return_value=FakeOpenAI([0.1]*1024)):
        try:
            assert router.start_memory_recovery()
            assert entered.wait(2)
            assert not router.start_memory_recovery()
            assert router.memory_manager is None
            assert selfcheck._check_memory_backend()[0]==selfcheck.BROKEN
            opt="本轮请不要参考我之前保存的记忆，我叫测试甲"
            system=ask(opt)
            assert "未删除" in system and "ONLY_OWNER_SYNTHETIC" not in system
            assert "OWNER_PREFERENCE_SYNTHETIC" not in system and pref_calls==[] and calls==[]
            allow.set()
            assert published.wait(3)
            assert selfcheck._check_memory_backend()[0]==selfcheck.OK
            assert router.memory_manager.collection.metadata==metadata
            assert factory_calls==[{"recover_existing":True}]
            system=ask(opt)
            assert "未删除" in system and "ONLY_OWNER_SYNTHETIC" not in system
            assert "OWNER_PREFERENCE_SYNTHETIC" not in system and pref_calls==[] and calls==[]
            # Next ordinary turn restores intended owner context, never the other owner.
            system=ask("请解释一个例子")
            assert "ONLY_OWNER_SYNTHETIC" in system and "ONLY_OTHER_SYNTHETIC" not in system
            assert "OWNER_PREFERENCE_SYNTHETIC" in system
            assert pref_calls==[owner] and calls==[("search",owner)]
            assert coll.get()==before
        finally:
            allow.set()
            router.stop_memory_recovery()
