"""Execute the exact storage method bodies with synthetic data and no model calls.

This isolated behavior check (unlike a source string search) catches plaintext
leaks in success and fallback paths even without Chroma/OpenAI dependencies.
Full route and real-Chroma coverage remains in test_memory_real_branches.py.
"""
import ast
import uuid
from pathlib import Path
from types import SimpleNamespace

from app.memory.ranking import weighted_rank

APP = Path(__file__).resolve().parents[1] / "app"
CONTENT = "合成记忆-普通文本-不得进入日志"
QUERY = "合成查询-普通文本-不得进入日志"
OWNER = "synthetic-owner-only"
OTHER = "synthetic-other-only"


def _class(path, name, method_names=None, **namespace):
    tree = ast.parse((APP / path).read_text(encoding="utf-8"))
    node = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == name)
    if method_names is not None:
        node.body = [m for m in node.body if isinstance(m, ast.FunctionDef) and m.name in method_names]
        assert {m.name for m in node.body} == set(method_names)
    scope = {"uuid": uuid, "weighted_rank": weighted_rank, **namespace}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), scope)
    return scope[name]


def test_production_add_persists_exact_synthetic_value_without_log_content(capsys):
    manager_type = _class("memory/memory_manager.py", "MemoryManager", {"add_memory"})
    collection = SimpleNamespace(rows=[], add=lambda **kw: collection.rows.append(kw))
    manager = manager_type()
    manager.use_local_embed = True
    manager._dummy_embed = False
    manager._embed = lambda text: [0.1, 0.2, 0.3]
    manager.collection = collection
    ref = manager.add_memory(OWNER, CONTENT, {"user_id": OTHER, "kind": "test"})
    row = collection.rows[0]
    assert row["ids"] == [ref] and row["documents"] == [CONTENT]
    assert row["metadatas"][0]["user_id"] == OWNER
    out = capsys.readouterr()
    assert "记忆已添加" in out.out
    assert all(marker not in out.out + out.err for marker in (CONTENT, OWNER, OTHER))


def test_fake_store_add_and_search_preserve_owner_data_without_log_content(capsys):
    store_type = _class("memory/memory_router.py", "FakeMemoryStore", {"__init__", "add", "search"})
    store = store_type()
    store.add(OWNER, CONTENT + QUERY, {"user_id": OTHER})
    store.add(OTHER, QUERY)
    rows = store.search(OWNER, QUERY)
    assert len(rows) == 1 and rows[0]["content"] == CONTENT + QUERY
    assert rows[0]["metadata"]["user_id"] == OWNER
    out = capsys.readouterr()
    assert "添加记忆" in out.out and "搜索记忆" in out.out
    assert all(marker not in out.out + out.err for marker in (CONTENT, QUERY, OWNER, OTHER))


def test_summary_fallback_never_logs_exception_body(capsys):
    class BrokenClient:
        def create(self, **kwargs):
            raise RuntimeError(CONTENT + QUERY)

    manager_type = _class("memory/memory_manager.py", "MemoryManager", {"_summarize"},
        provider_store=SimpleNamespace(resolve=lambda: {"model": "fixture"}),
        build_client=lambda _: SimpleNamespace(chat=SimpleNamespace(completions=BrokenClient())))
    manager = manager_type()
    manager.use_local_embed = False
    manager._dummy_embed = False
    source = CONTENT * 20
    assert manager._summarize(source, max_length=30) == source[:30]
    out = capsys.readouterr()
    assert "摘要失败" in out.out
    assert CONTENT not in out.out + out.err and QUERY not in out.out + out.err


def test_failed_memory_save_retains_nonfatal_behavior_without_raw_exception(capsys):
    from app.memory import signals

    def broken(*args, **kwargs):
        raise RuntimeError(CONTENT + QUERY)
    pipeline_type = _class("pipeline.py", "ChatPipeline", {"save_interaction"}, signals=signals)
    pipeline = pipeline_type()
    pipeline.user_id = OWNER
    pipeline.memory = SimpleNamespace(search_memory=broken)
    pipeline.save_interaction("记住" + CONTENT)
    out = capsys.readouterr()
    assert "记忆保存失败" in out.out
    assert CONTENT not in out.out + out.err and QUERY not in out.out + out.err


def test_store_error_keeps_503_without_raw_log(capsys):
    from fastapi import HTTPException
    import pytest

    path = APP / "memory/memory_router.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_unavailable")
    scope = {"HTTPException": HTTPException, "_client_detail": lambda _: "安全的错误说明"}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), scope)
    with pytest.raises(HTTPException) as exc:
        scope["_unavailable"]("更新", CONTENT + QUERY)
    assert exc.value.status_code == 503 and exc.value.detail == "记忆更新失败：安全的错误说明"
    out = capsys.readouterr()
    assert "记忆更新失败" in out.out
    assert CONTENT not in out.out + out.err and QUERY not in out.out + out.err
