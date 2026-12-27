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


def test_real_method_search_passes_owner_filter_and_uses_exact_embedding(capsys):
    """Exercise the production query method, not FakeMemoryStore search."""
    manager_type = _class("memory/memory_manager.py", "MemoryManager", {"search_memory"})
    manager = manager_type()
    embedded = []
    queries = []

    def embed(text):
        embedded.append(text)
        return [0.1, 0.2, 0.3]

    def query(**kwargs):
        queries.append(kwargs)
        # Synthetic store implements the actual where boundary; a missing
        # where is a test failure rather than a fixture silently filtering.
        assert kwargs["where"] == {"user_id": OWNER}
        return {
            "ids": [["synthetic-own-id"]],
            "documents": [[CONTENT]],
            "distances": [[0.25]],
            "metadatas": [[{"user_id": OWNER, "weight": 1.0}]],
        }

    manager._embed = embed
    manager.collection = SimpleNamespace(count=lambda: 2, query=query)
    hits = manager.search_memory(OWNER, QUERY, top_k=1)
    assert embedded == [QUERY]
    assert queries == [{
        "query_embeddings": [[0.1, 0.2, 0.3]], "n_results": 2,
        "where": {"user_id": OWNER},
    }]
    assert hits == [(
        CONTENT, 0.25, {"user_id": OWNER, "weight": 1.0, "memory_id": "synthetic-own-id"}
    )]
    out = capsys.readouterr()
    assert all(marker not in out.out + out.err for marker in (CONTENT, QUERY, OWNER, OTHER))


def test_real_method_failed_mutations_keep_owner_gate_and_do_not_log_raw_error(capsys):
    import traceback  # also permits executing the unfixed release for negative control

    manager_type = _class("memory/memory_manager.py", "MemoryManager",
                          {"owned_ids", "delete_memories_batch", "update_memory"},
                          traceback=traceback)
    manager = manager_type()
    own_id, other_id = "synthetic-own-id", "synthetic-other-id"
    raw_error = CONTENT + QUERY + OWNER
    accesses = []

    def get(ids, where=None):
        accesses.append((set(ids), where))
        if where is not None:
            assert where == {"user_id": OWNER}
            return {"ids": [own_id] if own_id in ids else []}
        assert ids == [own_id]
        return {"ids": [own_id], "documents": [CONTENT],
                "metadatas": [{"user_id": OWNER, "weight": 1.0}]}

    def delete(**kwargs):
        assert kwargs == {"ids": [own_id]}
        raise RuntimeError(raw_error)

    def update(**kwargs):
        assert kwargs["ids"] == [own_id]
        assert kwargs["documents"] == [CONTENT + QUERY]
        assert kwargs["metadatas"] == [{"user_id": OWNER, "weight": 1.0}]
        raise RuntimeError(raw_error)

    manager._embed = lambda _: [0.1, 0.2, 0.3]
    manager.collection = SimpleNamespace(get=get, delete=delete, update=update)
    # Unowned update stays an ordinary not_found without reaching the mutation.
    assert manager.update_memory(other_id, OWNER, new_content=CONTENT) == {"status": "not_found"}
    assert manager.delete_memories_batch([own_id, other_id], OWNER) == {
        "error": raw_error, "count": 0,
    }
    assert manager.update_memory(own_id, OWNER, new_content=CONTENT + QUERY) == {
        "error": raw_error,
    }
    assert accesses == [
        ({other_id}, {"user_id": OWNER}), ({own_id, other_id}, {"user_id": OWNER}),
        ({own_id}, {"user_id": OWNER}), ({own_id}, None),
    ]
    out = capsys.readouterr()
    assert "批量删除记忆失败" in out.out and "更新记忆失败" in out.out
    assert all(marker not in out.out + out.err for marker in (CONTENT, QUERY, OWNER, OTHER))


def test_real_method_decay_empty_owner_keeps_scope_without_logging_identity(capsys):
    manager_type = _class("memory/memory_manager.py", "MemoryManager", {"decay_weights"})
    manager = manager_type()
    reads = []

    def get(**kwargs):
        reads.append(kwargs)
        return {"ids": [], "metadatas": []}

    def never_update(**kwargs):
        raise AssertionError("empty collection must not be rewritten")

    manager.collection = SimpleNamespace(get=get, update=never_update)
    manager.decay_weights(OWNER)
    assert reads == [{"where": {"user_id": OWNER}}]
    out = capsys.readouterr()
    assert "未找到" in out.out
    assert OWNER not in out.out + out.err and OTHER not in out.out + out.err
