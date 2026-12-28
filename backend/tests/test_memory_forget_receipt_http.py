"""Actual HTTP app/SSE routes; CI uses synthetic owners and a fake provider.

A model call, injection, or automatic save on a standalone privacy-control
turn fails the test. Chat receipt itself is not a delete operation.
"""
import json

import pytest

from app import main
from app.memory import memory_router as mr, signals
from app.memory.memory_manager import MemoryManager
from tests.test_message_actions import sessions, _session, _messages


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("pipeline_enabled", [False, True])
@pytest.mark.parametrize("text", ["不要记住这句话", "请删除全部记忆",
                                  "忘掉我叫测试姓名"])
def test_local_receipt_preserves_memory_and_chat_history(
        client, enforced, sessions, monkeypatch, stream, pipeline_enabled, text):
    owner, other = enforced("记忆回执甲"), enforced("记忆回执乙")
    sid = _session(client, owner)
    a = client.post("/v1/memory/add", headers=owner, json={"content": "甲的合成记忆"})
    b = client.post("/v1/memory/add", headers=other, json={"content": "乙的合成记忆"})
    assert a.status_code == b.status_code == 200
    before_a = client.get("/v1/memory/list", headers=owner).json()
    before_b = client.get("/v1/memory/list", headers=other).json()

    def forbidden(*args, **kwargs):
        raise AssertionError("local receipt must not touch model or automatic memory")

    monkeypatch.setattr(main, "USE_PIPELINE", pipeline_enabled)
    monkeypatch.setattr(main, "get_llm_response", forbidden)
    monkeypatch.setattr("app.core.streaming.stream_chat_events", forbidden)
    for name in ("process", "inject_context", "save_interaction"):
        monkeypatch.setattr(main.ChatPipeline, name, forbidden)

    endpoint = "/v1/chat/stream" if stream else "/v1/chat"
    payload = {"session_id": sid, "messages": [{"role": "user", "content": text}]}
    assert client.post(endpoint, headers=other, json=payload).status_code == 404
    r = client.post(endpoint, headers=owner, json=payload)
    assert r.status_code == 200, r.text
    receipt = signals.memory_control_receipt(text)
    if stream:
        frames = [json.loads(line[6:]) for line in r.text.splitlines()
                  if line.startswith("data: ")]
        assert "".join(f["text"] for f in frames if f["type"] == "content") == receipt
        assert frames[-1]["type"] == "done" and frames[-1]["status"] == "completed"
        msg_id = frames[-1]["message_id"]
    else:
        assert r.json()["reply"] == receipt
        msg_id = r.json()["message_id"]
    rows = _messages(client, owner, sid)
    assert [row["content"] for row in rows] == [text, receipt]
    assert rows[-1]["message_id"] == msg_id
    assert not rows[-1].get("ordinary_replay_admission")
    assert client.get("/v1/memory/list", headers=owner).json() == before_a
    assert client.get("/v1/memory/list", headers=other).json() == before_b


def test_real_store_noop_write_yields_503_and_never_deletes_nonowner(
        client, enforced, monkeypatch, tmp_path):
    owner, other = enforced("记忆删除甲"), enforced("记忆删除乙")
    mm = MemoryManager(persist_dir=str(tmp_path / "chroma"),
                       embedding_fn=lambda text: [1.0, 0.0, 0.0, 0.0])
    monkeypatch.setattr(mr, "memory_manager", mm)
    monkeypatch.setattr(mr, "memory_init_error", None)
    a = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    b = client.get("/v1/auth/me", headers=other).json()["user_id"]
    mine = mm.add_memory(a, "合成甲")
    theirs = mm.add_memory(b, "合成乙")
    old = mm.collection.get()
    class NoopCollection:
        def __init__(self, inner):
            self.inner = inner

        def __getattr__(self, name):
            return getattr(self.inner, name)

        def delete(self, **kwargs):
            return None

    with monkeypatch.context() as patch:
        patch.setattr(mm, "collection", NoopCollection(mm.collection))
        r = client.request("DELETE", "/v1/memory/delete", headers=owner,
                           json={"memory_ids": [mine, theirs]})
        assert r.status_code == 503, r.text
        assert "deleted_count" not in r.json()
        assert mm.collection.get() == old
    r = client.request("DELETE", "/v1/memory/delete", headers=owner,
                       json={"memory_ids": [mine, theirs, mine]})
    assert r.status_code == 200 and r.json()["deleted_count"] == 1
    assert mm.owned_ids(a, [mine]) == []
    assert mm.owned_ids(b, [theirs]) == [theirs]
    zero = client.request("DELETE", "/v1/memory/delete", headers=owner,
                          json={"memory_ids": [mine, theirs]})
    assert zero.status_code == 200 and zero.json()["deleted_count"] == 0
    assert "未确认删除" in zero.json()["message"]
