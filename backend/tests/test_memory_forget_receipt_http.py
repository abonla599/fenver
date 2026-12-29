"""Actual HTTP app/SSE routes; CI uses synthetic owners and a fake provider.

A model call, injection, or automatic save on a standalone privacy-control
turn fails the test. Chat receipt itself is not a delete operation.
"""
import json

import pytest

from app import main
from app.core.stream_events import content_frame
from app.memory import memory_router as mr, signals
from app.memory.memory_manager import MemoryManager
from app.session.session_store import SessionStore
from tests.test_message_actions import sessions, _session, _messages, _replace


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


@pytest.mark.parametrize("stream", [False, True], ids=["sync", "sse"])
@pytest.mark.parametrize("case", ["pronoun", "compound", "editing"])
def test_unconfirmed_memory_deletion_in_chat(
        client, enforced, sessions, monkeypatch, case, stream):
    """A synthetic model claim is not evidence of a successful deletion."""
    owner = enforced("合成回执用户")
    uid = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    sid = _session(client, owner)
    context = ["我想管理长期记忆中的测试姓名。", "你想处理哪条记忆？"]
    text, useful = "把它删了", ""
    chunks = ["已删", "除这条记忆。"]  # split the false claim across SSE frames
    if case == "compound":
        text, useful = "请删除这条记忆，然后回答七乘八等于多少。", "56"
        chunks.append("七乘八等于56。")
    elif case == "editing":
        # The same pronoun in an ordinary editing request must still work.
        context = ["帮我修改句子：今天今天下雨了。", "第二个“今天”重复了。"]
        useful = "今天下雨了。"
        chunks = ["已删除重复的“今天”。", useful]
    assert _replace(client, owner, sid, [
        {"role": "user", "content": context[0]},
        {"role": "assistant", "content": context[1]},
    ]).status_code == 200
    added = client.post("/v1/memory/add", headers=owner,
                        json={"content": "我叫测试姓名", "summarize": False})
    assert added.status_code == 200
    before = client.get("/v1/memory/list", headers=owner).json()
    assert added.json()["memory_id"] in {m["id"] for m in before["memories"]}

    def stream_model(*args, **kwargs):
        for chunk in chunks:
            yield content_frame(chunk)

    monkeypatch.setattr(main, "USE_PIPELINE", True)
    monkeypatch.setattr(main.ChatPipeline, "_call_model_with_tool_loop",
                        lambda *args, **kwargs: "".join(chunks))
    monkeypatch.setattr("app.core.streaming.stream_chat_events", stream_model)
    endpoint = "/v1/chat/stream" if stream else "/v1/chat"
    response = client.post(endpoint, headers=owner, json={
        "session_id": sid, "messages": [{"role": "user", "content": text}]})
    assert response.status_code == 200, response.text
    if stream:
        frames = [json.loads(line[6:]) for line in response.text.splitlines()
                  if line.startswith("data: ")]
        assert frames[-1]["type"] == "done" and frames[-1]["status"] == "completed"
        reply = "".join(f["text"] for f in frames if f["type"] == "content")
    else:
        reply = response.json()["reply"]

    assert client.get("/v1/memory/list", headers=owner).json() == before
    rows = _messages(client, owner, sid)
    saved = SessionStore(sessions.path).get(sid, uid)["messages"]
    assert [r["content"] for r in saved] == context + [text, reply]
    assert saved[-1]["role"] == "assistant" and rows[-1]["content"] == reply
    assert reply.strip()
    if useful:
        assert useful in reply
    if case != "editing":
        assert "已删除" not in reply


@pytest.mark.parametrize("terminal", ["cancelled", "failed"])
def test_mixed_memory_stream_interrupted_before_claim_finishes(
        client, enforced, sessions, monkeypatch, terminal):
    from app.core.streaming import StreamCancelled

    owner = enforced("合成中断用户")
    sid = _session(client, owner)
    text = "请删除这条记忆，然后回答七乘八等于多少。"

    def interrupted(*args, **kwargs):
        yield content_frame("七乘八等于56。已删")
        yield content_frame("除这条记忆")
        if terminal == "cancelled":
            raise StreamCancelled()
        raise RuntimeError("synthetic interruption")

    monkeypatch.setattr("app.core.streaming.stream_chat_events", interrupted)
    response = client.post("/v1/chat/stream", headers=owner, json={
        "session_id": sid, "messages": [{"role": "user", "content": text}]})
    assert response.status_code == 200
    frames = [json.loads(line[6:]) for line in response.text.splitlines()
              if line.startswith("data: ")]
    visible = "".join(f["text"] for f in frames if f["type"] == "content")
    assert visible == "七乘八等于56。"
    rows = _messages(client, owner, sid)
    if terminal == "cancelled":
        assert [f["type"] for f in frames[-2:]] == ["cancelled", "done"]
        assert frames[-1]["status"] == "cancelled"
        assert frames[-2]["full_text"] == frames[-1]["full_text"] == visible
        assert rows[-1]["role"] == "assistant" and rows[-1]["content"] == visible
    else:
        assert frames[-1]["type"] == "error"
        assert not any(f["type"] == "done" for f in frames)
        assert [row["content"] for row in rows] == [text]
