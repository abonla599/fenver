"""Actual auth, conversation routes, background worker and durable steering receipts."""
from copy import deepcopy
import json
import threading
import uuid

import pytest

from app import main, task_center
from app.agents import task_agent, task_store, task_followups, orchestrator
from app.core import stream_events, streaming
from app.session.session_store import SessionStore
from tests.test_task_center import isolated, owner, charges, create, read


def _id():
    return str(uuid.uuid4())


def _session(client, headers):
    response = client.post("/v1/sessions?model=fake-chat", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["session_id"]


def _chat(client, headers, sid, pid, text, monkeypatch):
    # Exercise the actual streaming admission and persistence, not a fake
    # session row or a manufactured message_ref. No real model/network.
    def stream(*args, **kwargs):
        yield stream_events.content_frame("ordinary chat reply")

    monkeypatch.setattr(streaming, "stream_chat_events", stream)
    response = client.post("/v1/chat/stream", headers=headers, json={
        "session_id": sid, "provider": pid,
        "messages": [{"role": "user", "content": text}]})
    assert response.status_code == 200, response.text
    frames = [json.loads(line[6:]) for line in response.text.splitlines()
              if line.startswith("data: ")]
    assert frames[0]["type"] == "start", frames
    ref = frames[0]["user_message_ref"]
    messages = client.get("/v1/sessions/" + sid, headers=headers).json()["messages"]
    matching = [message for message in messages if message["message_ref"] == ref]
    assert len(matching) == 1 and matching[0]["role"] == "user"
    assert matching[0]["content"] == text and matching[0]["source_provider_id"] == pid
    return ref, frames[0]["run_id"]


def _body(detail, ref, **changes):
    link = detail["steering"]
    return dict({
        "request_id": _id(), "session_id": link["session_id"],
        "expected_user_id": detail["user_id"], "expected_provider_id": link["provider_id"],
        "expected_attempt_id": link["attempt_id"], "message_ref": ref,
        "association": "explicit",
    }, **changes)


@pytest.fixture
def sessions(monkeypatch, tmp_path):
    store = SessionStore(str(tmp_path / "sessions-steering.json"))
    monkeypatch.setattr(main, "sessions_store", store)
    return store


def test_active_worker_accepts_real_chat_receipt_once_without_interrupting(
        client, owner, enforced, isolated, sessions, charges, monkeypatch):
    entered, release, summarizing, finish = (threading.Event() for _ in range(4))
    step_calls, summary_calls = [], []
    monkeypatch.setattr(main.orchestrator.planner, "plan", lambda *a, **k: ["first", "second"])

    def reply(model, messages, **kwargs):
        step_calls.append(deepcopy(messages))
        if len(step_calls) == 1:
            entered.set()
            assert release.wait(15)
        return ["prior draft", "first result", "second result"][len(step_calls) - 1]

    def summary(**kwargs):
        summary_calls.append(deepcopy(kwargs["messages"]))
        summarizing.set()
        assert finish.wait(15)
        return "complete"

    monkeypatch.setattr(task_agent, "get_llm_response", reply)
    monkeypatch.setattr(orchestrator, "get_llm_response", summary)
    foreign, admin = enforced("其他人"), {"Authorization": "Bearer boot-token"}
    sid = _session(client, owner)
    other_sid = _session(client, owner)
    uid = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    start_id = _id()
    tid = create(client, owner, request_id=start_id, session_id=sid, expected_user_id=uid)
    url = f"/v1/tasks/{tid}/followups"
    try:
        assert entered.wait(10)
        detail = read(client, owner, tid)
        original_attempt = detail["steering"]["attempt_id"]
        pid = detail["steering"]["provider_id"]
        assert detail["steering"]["accepts_input"]
        assert detail["steering"]["session_id"] == sid
        rows = client.get("/v1/tasks?mine=true", headers=owner).json()["tasks"]
        link = next(row["steering"] for row in rows if row["task_id"] == tid)
        assert link["attempt_id"] == original_attempt and "followups" not in link
        assert "steering" not in read(client, admin, tid)
        admin_rows = client.get("/v1/tasks", headers=admin).json()["tasks"]
        assert "steering" not in next(row for row in admin_rows if row["task_id"] == tid)
        # Same start id cannot silently bind another conversation.
        assert client.post("/v1/tasks", headers=owner, json={"goal": "形成简报",
            "request_id": start_id, "session_id": other_sid}).status_code == 409
        assert client.post("/v1/tasks", headers=foreign, json={"goal": "foreign",
            "request_id": _id(), "session_id": sid}).status_code == 404

        ref, run_id = _chat(client, owner, sid, pid, "please include the figures", monkeypatch)
        # The old task is still in the same first model call while the new
        # ordinary chat completed and received its own real response.
        assert len(step_calls) == 1 and not release.is_set()
        assert read(client, owner, tid)["status"] == "running"
        # Cross-owner replay cannot expose a private source reference.
        replay = client.post("/v1/chat/stream", headers={**admin,
                     "Last-Event-ID": f"{run_id}:0"}, json={"messages": [{"role": "user", "content": "unused"}]})
        assert replay.status_code == 200
        assert ref not in replay.text and "ordinary chat reply" in replay.text

        body = _body(detail, ref)
        for headers in (foreign, admin):
            assert client.post(url, headers=headers, json=body).status_code == 404
        for mutation in ({"session_id": other_sid}, {"expected_provider_id": "wrong"},
                         {"expected_attempt_id": _id()}, {"expected_user_id": "wrong"},
                         {"message_ref": _id()}):
            assert client.post(url, headers=owner, json={**body, **mutation}).status_code == 409
        # Old clients may label an ordinary turn as auto even if it is
        # unrelated. Such a request is now denied *before* the mailbox write.
        assert client.post(url, headers=owner, json={**body,"association":"auto"}).status_code == 409
        assert read(client, owner, tid)["steering"]["followups"] == []
        # A source with no server provider receipt is not auto-forwarded.
        sessions.add_message(sid, uid, "user", "legacy input")
        legacy = sessions.get(sid, uid)["messages"][-1]["message_ref"]
        assert client.post(url, headers=owner, json={**body, "message_ref": legacy,"association":"auto"}).status_code == 409

        accepted = client.post(url, headers=owner, json=body)
        assert accepted.status_code == 202 and accepted.json() == {
            "request_id": body["request_id"], "message_ref": ref,
            "status": "recorded", "replayed": False}
        for updated in (body, {**body, "request_id": _id()}, {**body, "association":"auto"}):
            replayed = client.post(url, headers=owner, json=updated)
            assert replayed.status_code == 202 and replayed.json()["replayed"]
            assert replayed.json()["request_id"] == body["request_id"]
        # Request UUID cannot be reused for another source.
        assert client.post(url, headers=owner, json={**body, "message_ref": legacy,
                                                    "association": "explicit"}).status_code == 409
        disk = json.loads(isolated.read_text("utf-8"))["tasks"][tid]
        assert disk["followups"] == [{
            "request_id": body["request_id"], "message_ref": ref,
            "content": "please include the figures", "observed": False}]
        assert disk["status"] == "running" and disk["attempt_id"] == original_attempt
        # Failed storage writes never create an in-memory accepted receipt.
        with monkeypatch.context() as fault:
            fault.setattr(task_store, "_write_unlocked",
                          lambda: (_ for _ in ()).throw(OSError("disk")))
            rejected = client.post(url, headers=owner, json=_body(detail, legacy, association="explicit"))
            assert rejected.status_code == 503
        assert len(read(client, owner, tid)["steering"]["followups"]) == 1

        release.set()
        assert summarizing.wait(10)
        # The old step was not restarted; one safe reconsideration of its
        # draft includes the follow-up, and the second step still runs once.
        assert len(step_calls) == 3
        assert "please include the figures" not in json.dumps(step_calls[0])
        assert "please include the figures" in json.dumps(step_calls[1])
        assert "prior draft" in json.dumps(step_calls[1])
        assert "please include the figures" in json.dumps(step_calls[2])
        assert "please include the figures" in json.dumps(summary_calls[0])
        middle = read(client, owner, tid)
        assert middle["steering"]["followups"][0]["status"] == "included"
        assert not middle["steering"]["accepts_input"]
        assert middle["steering"]["attempt_id"] == original_attempt
        # Catch late arrivals rather than promise delivery after the final
        # snapshot. The original conversation message is still available.
        assert client.post(url, headers=owner, json=_body(detail, legacy, association="explicit")).status_code == 409
        assert sessions.resolve_task_followup(sid, uid, legacy)["content"] == "legacy input"
    finally:
        release.set()
        finish.set()
        task_center.pool.shutdown()
    done = read(client, owner, tid)
    assert done["status"] == "completed" and done["step_results"] == ["first result", "second result"]
    assert done["steering"]["attempt_id"] == original_attempt
    assert done["steering"]["followups"][0]["status"] == "included"
    result = done["result_publication"]
    assert result["status"] == "published"
    history = client.get("/v1/sessions/" + sid, headers=owner).json()["messages"]
    task_rows = [row for row in history if row.get("task_result_id") == tid]
    assert len(task_rows) == 1 and task_rows[0]["role"] == "assistant"
    assert task_rows[0]["message_ref"] == result["message_ref"] and task_rows[0]["content"] == "complete"
    assert client.post(url, headers=owner, json=body).json()["replayed"]
    assert client.post(url, headers=owner, json=_body(detail, legacy, association="explicit")).status_code == 409
    task_store.restore()
    assert read(client, owner, tid)["steering"] == done["steering"]
    # One original task start and one ordinary chat; steering did not debit
    # another task start or run any new tool.
    assert len(charges) == 2


def test_explicit_selection_with_multiple_running_tasks_autoforward_refused(
        client, owner, sessions, isolated, monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(main.orchestrator.planner, "plan",
                        lambda *a, **kw: (release.wait(15) and ["step"]))
    monkeypatch.setattr(task_agent, "get_llm_response", lambda *a, **kw: "result")
    monkeypatch.setattr(orchestrator, "get_llm_response", lambda *a, **kw: "complete")
    sid = _session(client, owner)
    uid = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    first = create(client, owner, session_id=sid)
    second = create(client, owner, session_id=sid)
    try:
        details = [read(client, owner, tid) for tid in (first, second)]
        link = details[0]["steering"]
        # The post-send picker starts from a genuine persisted chat row. Opening
        # the picker is read-only, even when two tasks share this conversation.
        ref, _ = _chat(client, owner, sid, link["provider_id"], "one new requirement", monkeypatch)
        picker = client.get("/v1/tasks?mine=true&status=running", headers=owner)
        assert picker.status_code == 200
        candidates = [row for row in picker.json()["tasks"] if row["user_id"] == uid
                      and row.get("steering", {}).get("session_id") == sid
                      and row["steering"]["provider_id"] == link["provider_id"]
                      and row["steering"]["accepts_input"]]
        assert {row["task_id"] for row in candidates} == {first, second}
        assert all(not read(client, owner, tid)["steering"]["followups"] for tid in (first, second))
        assert not release.is_set()
        url = f"/v1/tasks/{first}/followups"
        body = _body(details[0], ref, association="auto")
        assert client.post(url, headers=owner, json=body).status_code == 409
        assert client.post(url, headers=owner, json={**body, "association": "explicit"}).status_code == 202
        assert len(read(client, owner, first)["steering"]["followups"]) == 1
        assert read(client, owner, second)["steering"]["followups"] == []
        # Explicitly connecting the already delivered message never creates a
        # second conversation turn or starts/cancels a different task.
        replay = client.post(url, headers=owner, json={**body, "association": "explicit"})
        assert replay.status_code == 202 and replay.json()["replayed"]
        chat = client.get("/v1/sessions/" + sid, headers=owner).json()["messages"]
        assert sum(row["message_ref"] == ref for row in chat) == 1
        assert all(read(client, owner, tid)["status"] == "running" for tid in (first, second))
    finally:
        release.set()
        task_center.pool.shutdown()


def test_source_provider_cannot_be_forged_by_history_replacement(sessions):
    sid = sessions.create("model", "owner")["session_id"]
    ref = sessions.add_chat_user_message(sid, "owner", "genuine", source_provider_id="route-a")
    before = sessions.get(sid, "owner")["messages"]
    assert sessions.replace(sid, "owner", [
        dict(before[0], source_provider_id="forged"),
        {"role": "user", "content": "not admitted", "source_provider_id": "route-a"}])
    assert sessions.resolve_task_followup(sid, "owner", ref)["provider_id"] == "route-a"
    new = sessions.get(sid, "owner")["messages"][-1]["message_ref"]
    assert sessions.resolve_task_followup(sid, "owner", new)["provider_id"] is None
    assert sessions.resolve_task_followup(sid, "other", ref) is None


def test_malformed_persisted_inbox_fails_closed():
    task = task_store.Task(goal="goal", user_id="owner", provider_id="model")
    body = dict(task.to_dict(), steering_session_id="sid",
                followups=[{"content": "not a valid entry"}])
    restored = task_store.Task.from_dict(body)
    assert restored.steering_invalid and restored.followups == []
    assert restored.to_dict()["steering_invalid"] is True
    assert not task_followups.accepts_input(restored)


def test_accepted_stop_during_step_never_publishes_success(client, owner, isolated, sessions, monkeypatch):
    entered, unblock = threading.Event(), threading.Event()
    monkeypatch.setattr(main.orchestrator.planner, "plan", lambda *a, **kw: ["step"])

    def step(*a, **kw):
        entered.set()
        assert unblock.wait(10)
        return "partial result"

    monkeypatch.setattr(task_agent, "get_llm_response", step)
    monkeypatch.setattr(orchestrator, "get_llm_response",
                        lambda **kw: pytest.fail("stopped task cannot summarize"))
    sid = _session(client, owner)
    tid = create(client, owner, session_id=sid)
    try:
        assert entered.wait(5)
        response = client.post(f"/v1/tasks/{tid}/cancel", headers=owner)
        assert response.status_code == 200 and response.json()["status"] == "stopping"
    finally:
        unblock.set()
        task_center.pool.shutdown()
    done = read(client, owner, tid)
    assert done["status"] == "cancelled"
    assert done["result_publication"]["status"] == "not_ready"
    assert not client.get("/v1/sessions/" + sid, headers=owner).json()["messages"]


def test_unaccepted_summary_cancel_is_not_claimed_as_stopped(client, owner, isolated, sessions, monkeypatch):
    entered, unblock = threading.Event(), threading.Event()
    monkeypatch.setattr(main.orchestrator.planner, "plan", lambda *a, **kw: ["step"])
    monkeypatch.setattr(task_agent, "get_llm_response", lambda *a, **kw: "result")

    def summary(**kw):
        entered.set()
        assert unblock.wait(10)
        return "actual completed result"

    monkeypatch.setattr(orchestrator, "get_llm_response", summary)
    sid = _session(client, owner)
    tid = create(client, owner, session_id=sid)
    try:
        assert entered.wait(5)
        assert client.post(f"/v1/tasks/{tid}/cancel", headers=owner).status_code == 409
    finally:
        unblock.set()
        task_center.pool.shutdown()
    done = read(client, owner, tid)
    assert done["status"] == "completed" and done["result_publication"]["status"] == "published"
    messages = client.get("/v1/sessions/" + sid, headers=owner).json()["messages"]
    assert len(messages) == 1 and messages[0]["content"] == "actual completed result"


def test_stop_during_model_rejects_later_tool_handoff(client, owner, isolated, sessions, monkeypatch):
    entered, unblock = threading.Event(), threading.Event()
    calls = []
    monkeypatch.setattr(main.orchestrator.planner, "plan", lambda *a, **kw: ["step"])
    def step(*args, **kwargs):
        calls.append("model")
        entered.set()
        assert unblock.wait(10)
        return '<tool_call>{"name":"calculator","arguments":{"expression":"1+1"}}</tool_call>'
    monkeypatch.setattr(task_agent, "get_llm_response", step)
    monkeypatch.setattr(task_agent, "execute_tool_detailed",
                        lambda *a, **kw: calls.append("tool"))
    monkeypatch.setattr(orchestrator, "get_llm_response",
                        lambda **kw: calls.append("summary"))
    sid = _session(client, owner)
    tid = create(client, owner, session_id=sid)
    try:
        assert entered.wait(5)
        assert client.post(f"/v1/tasks/{tid}/cancel", headers=owner).json()["status"] == "stopping"
    finally:
        unblock.set()
        task_center.pool.shutdown()
    assert calls == ["model"]
    assert read(client, owner, tid)["status"] == "cancelled"
    assert not client.get("/v1/sessions/" + sid, headers=owner).json()["messages"]
