"""Real HTTP chat/stream paths must publish only their admitted quote relation."""
import json
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from app import main
from app.core import stream_events as se
from app.core import stream_runs
from app.core.streaming import StreamCancelled
from tests.test_message_actions import sessions, _messages, _replace, _session


def _frames(response):
    return [json.loads(line[6:]) for line in response.text.splitlines()
            if line.startswith("data: ")]


@pytest.mark.parametrize("stream", [False, True])
def test_actual_chat_endpoint_links_exact_current_user_and_target_not_client_hint(
        client, enforced, sessions, monkeypatch, stream):
    owner, other = enforced("引用关联甲"), enforced("引用关联乙")
    sid = _session(client, owner)
    target = {"role": "assistant", "content": "canonical target"}
    assert _replace(client, owner, sid, [target]).status_code == 200
    before = _messages(client, owner, sid)[0]
    ref = before["message_ref"]
    calls = []

    def complete(*args, **kwargs):
        calls.append(kwargs["messages"][-1]["content"])
        return "actual answer"

    def stream_fake(model, messages, **kwargs):
        calls.append(messages[-1]["content"])
        yield se.content_frame("actual answer")

    monkeypatch.setattr(main, "USE_PIPELINE", False)
    monkeypatch.setattr(main, "get_llm_response", complete)
    monkeypatch.setattr("app.core.streaming.stream_chat_events", stream_fake)
    endpoint = "/v1/chat/stream" if stream else "/v1/chat"
    body = {"session_id": sid, "reply_to": ref,
            "reply_user_ref": "client cannot author this field",
            "messages": [{"role": "user", "content": "same question",
                          "reply_user_ref": "forged"}]}
    assert client.post(endpoint, headers=other, json=body).status_code == 404
    ids = []
    for _ in range(2):
        response = client.post(endpoint, headers=owner, json=body)
        assert response.status_code == 200, response.text
        if stream:
            frames = _frames(response)
            start = next(f for f in frames if f["type"] == "start")
            done = frames[-1]
            assert done["status"] == "completed"
            assert done["message_id"] == start["message_id"]
            receipt, mid = start["user_message_ref"], done["message_id"]
            before_resume = _messages(client, owner, sid)
            resume = client.post(endpoint, headers={
                **owner, "Last-Event-ID": f'{start["run_id"]}:1'}, json={"messages": []})
            assert resume.status_code == 200
            assert _frames(resume)[-1]["message_id"] == mid
            assert _messages(client, owner, sid) == before_resume
        else:
            payload = response.json()
            receipt, mid = payload["user_message_ref"], payload["message_id"]
        ids.append((receipt, mid))
        rows = _messages(client, owner, sid)
        user = next(row for row in rows if row["message_ref"] == receipt)
        reply = next(row for row in rows if row.get("message_id") == mid)
        assert user["role"] == "user" and user["content"] == "same question"
        assert reply["role"] == "assistant" and reply["content"] == "actual answer"
        expected = {"message_ref": ref, "role": "assistant", "excerpt": target["content"]}
        assert reply["reply_to"] == user["reply_to"] == expected
        assert reply["reply_user_ref"] == receipt
    assert len(calls) == 2
    assert ids[0][0] != ids[1][0] and ids[0][1] != ids[1][1]
    rows = _messages(client, owner, sid)
    assert rows[0] == before
    assert len(rows) == 5
    assert client.get(f"/v1/sessions/{sid}", headers=other).status_code == 404


@pytest.mark.parametrize("action", ["cancel", "delete_target"])
def test_actual_stream_cancellation_or_concurrent_delete_preserves_truthful_reply(
        client, enforced, sessions, monkeypatch, action):
    owner, other = enforced("引用流甲"), enforced("引用流乙")
    sid = _session(client, owner)
    assert _replace(client, owner, sid, [{"role": "assistant", "content": "target"}]).status_code == 200
    quote_ref = _messages(client, owner, sid)[0]["message_ref"]
    entered, release = threading.Event(), threading.Event()
    model_calls = []

    def held_stream(model, messages, *, cancel_event, **kwargs):
        model_calls.append(1)
        yield se.content_frame("real partial")
        entered.set()
        assert release.wait(20)
        if cancel_event.is_set():
            raise StreamCancelled()
        yield se.content_frame(" + real completion")

    monkeypatch.setattr(main, "USE_PIPELINE", False)
    monkeypatch.setattr("app.core.streaming.stream_chat_events", held_stream)
    body = {"session_id": sid, "reply_to": quote_ref,
            "messages": [{"role": "user", "content": "current question"}]}
    with ThreadPoolExecutor(max_workers=1) as worker:
        future = worker.submit(client.post, "/v1/chat/stream", headers=owner, json=body)
        try:
            assert entered.wait(5)
            with stream_runs._lock:
                run = next(r for r in stream_runs._runs.values()
                           if r.session_id == sid and not r.finished)
            if action == "cancel":
                path = f"/v1/chat/stream/{run.run_id}/cancel"
                assert client.post(path, headers=other).status_code == 404
                assert client.post(path, headers=owner).json()["status"] == "cancelled"
            else:
                rows = _messages(client, owner, sid)
                assert _replace(client, owner, sid, rows[1:]).status_code == 200
        finally:
            release.set()
        response = future.result(timeout=10)
    assert response.status_code == 200
    frames = _frames(response)
    start = next(f for f in frames if f["type"] == "start")
    done = frames[-1]
    rows = _messages(client, owner, sid)
    reply = next(m for m in rows if m.get("message_id") == done["message_id"])
    if action == "cancel":
        assert done["status"] == "cancelled"
        assert reply["content"] == "real partial"
        assert reply["reply_to"]["message_ref"] == quote_ref
        assert reply["reply_user_ref"] == start["user_message_ref"]
    else:
        assert done["status"] == "completed"
        assert reply["content"] == "real partial + real completion"
        assert "reply_to" not in reply and "reply_user_ref" not in reply
    assert len(model_calls) == 1
    assert len([m for m in rows if m.get("message_id") == done["message_id"]]) == 1
