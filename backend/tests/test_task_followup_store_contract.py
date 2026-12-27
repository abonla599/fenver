"""Small deterministic storage tests; real locks and real JSON, no app startup."""
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from threading import Event
from copy import deepcopy
import json
import uuid

import pytest

from app.agents import task_agent, task_followups as followup, task_store as store
from app.core import stream_events, stream_runs, task_link_clock, task_progress
from app.tools.executor import ToolOutcome
from app.session.session_store import SessionStore


def _id():
    return str(uuid.uuid4())


@pytest.fixture
def linked(tmp_path, monkeypatch):
    old = dict(store.task_store)
    monkeypatch.setenv("TASKS_DB_PATH", str(tmp_path / "tasks.json"))
    store.restore()
    sessions = SessionStore(str(tmp_path / "sessions.json"))
    sid = sessions.create("model", "owner")["session_id"]

    def task_in_scope():
        task = store.Task("goal", user_id="owner", provider_id="route")
        task.request_id, task.attempt_id = _id(), _id()
        task.steering_session_id = sid
        task.steering_attempt_epoch, task.steering_attempt_tick = task_link_clock.stamp()
        task.set_status(store.TaskStatus.RUNNING, persist=False, phase="step")
        store.task_store[task.task_id] = task
        assert store.claim_execution(task.task_id)
        return task

    task = task_in_scope()
    try:
        yield task, sessions, task_in_scope, tmp_path
    finally:
        for tid in store.task_store:
            store.release_execution(tid)
        store.task_store.clear()
        for tid, row in old.items():
            dict.__setitem__(store.task_store, tid, row)


def _request(task, ref, **changes):
    data = dict(request_id=_id(), session_id=task.steering_session_id, expected_user_id=task.user_id,
                expected_provider_id=task.provider_id, expected_attempt_id=task.attempt_id,
                message_ref=ref, association="auto")
    data.update(changes)
    return SimpleNamespace(**data)


def _admit(task, sessions, body, uid="owner"):
    return followup.admit(task.task_id, user_id=uid, body=body, sessions=sessions)


def test_concurrent_replays_and_context_delivery_are_atomic(linked):
    task, sessions, _, path = linked
    ref = sessions.add_chat_user_message(task.steering_session_id, task.user_id,
                                         "new instruction", source_provider_id="route")
    requests = [_request(task, ref) for _ in range(10)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        receipts = list(pool.map(lambda req: _admit(task, sessions, req), requests))
    assert sum(not r["replayed"] for r in receipts) == 1
    assert len({r["request_id"] for r in receipts}) == 1
    assert len(task.followups) == 1
    assert task.status is store.TaskStatus.RUNNING
    assert store.is_executing(task.task_id)
    snapshot = followup.snapshot(task, "owner", "route")
    assert snapshot == task.followups
    assert followup.snapshot(task, "other", "route") == []
    assert followup.snapshot(task, "owner", "different") == []
    assert "new instruction" in followup.context_message(snapshot)["content"]
    snapshot[0]["content"] = "mutation of local snapshot"
    assert task.followups[0]["content"] == "new instruction"
    followup.acknowledge(task, snapshot)
    assert _admit(task, sessions, requests[0])["status"] == "included"
    disk = json.loads((path / "tasks.json").read_text())["tasks"][task.task_id]
    assert disk["followups"][0]["observed"] is True
    assert disk["followups"][0]["content"] == "new instruction"
    # The old input remains a durable mailbox entry, not a new task or step.
    task.set_status(store.TaskStatus.COMPLETED, final_answer="done")
    assert _admit(task, sessions, requests[0])["replayed"]
    second = sessions.add_chat_user_message(task.steering_session_id, task.user_id,
                                             "late", source_provider_id="route")
    with pytest.raises(followup.FollowupConflict):
        _admit(task, sessions, _request(task, second))


def test_no_cross_scope_auto_broadcast_and_conflicting_ids(linked):
    task, sessions, new_task, _ = linked
    sid = task.steering_session_id
    first = sessions.add_chat_user_message(sid, "owner", "first", source_provider_id="route")
    second = sessions.add_chat_user_message(sid, "owner", "second", source_provider_id="route")
    foreign = sessions.create("model", "other")["session_id"]
    source = sessions.add_chat_user_message(foreign, "other", "private", source_provider_id="route")
    body = _request(task, first)
    with pytest.raises(followup.FollowupMissing):
        _admit(task, sessions, body, uid="other")
    for changes in ({"session_id": foreign}, {"expected_attempt_id": _id()},
                    {"expected_provider_id": "different"}, {"message_ref": source}):
        req = SimpleNamespace(**{**vars(body), **changes})
        with pytest.raises(followup.FollowupConflict):
            _admit(task, sessions, req)
    another = new_task()
    with pytest.raises(followup.FollowupConflict):
        _admit(task, sessions, body)
    body.association = "explicit"
    _admit(task, sessions, body)
    body2 = _request(task, second, association="explicit")
    _admit(task, sessions, body2)
    assert another.followups == []
    # A collision in the second entry must not return the first entry as replay.
    with pytest.raises(followup.FollowupConflict):
        _admit(task, sessions, _request(task, first, association="explicit",
                                         request_id=body2.request_id))


def test_auto_rejects_unproven_history_and_rolls_back_failed_write(linked, monkeypatch):
    task, sessions, _, _ = linked
    sid = task.steering_session_id
    sessions.replace(sid, "owner", [{"role": "user", "content": "forged",
                                    "source_provider_id": "route"}])
    ref = sessions.get(sid, "owner")["messages"][0]["message_ref"]
    body = _request(task, ref)
    with pytest.raises(followup.FollowupConflict):
        _admit(task, sessions, body)
    body.association = "explicit"
    with monkeypatch.context() as fault:
        fault.setattr(store, "_write_unlocked", lambda: (_ for _ in ()).throw(OSError("disk")))
        with pytest.raises(OSError):
            _admit(task, sessions, body)
    assert task.followups == []
    assert _admit(task, sessions, body)["status"] == "recorded"
    store.checkpoint(task, phase="summary")
    late = sessions.add_chat_user_message(sid, "owner", "late", source_provider_id="route")
    assert not followup.accepts_input(task)
    with pytest.raises(followup.FollowupConflict):
        _admit(task, sessions, _request(task, late))
    assert followup.snapshot(task, "owner", "route")[0]["content"] == "forged"


def test_private_user_ref_does_not_leak_cross_owner_replay():
    ref = _id()
    frame = stream_events.start_frame("assistant-id", "model", user_message_ref=ref)
    chunk = "id: example:1\ndata: " + json.dumps(frame) + "\n\n"
    scrubbed = list(stream_runs.scrub_private_trace(iter_frames(chunk)))[0]
    assert ref in chunk and ref not in scrubbed
    assert json.loads(scrubbed.partition("data: ")[2]) == {
        "type": "start", "message_id": "assistant-id", "model": "model"}
    assert stream_events.start_frame("assistant-id", "model") == {
        "type": "start", "message_id": "assistant-id", "model": "model"}


def iter_frames(chunk):
    yield chunk


def test_restart_preserves_inbox_but_rejects_unclaimed_new_inputs(linked):
    task, sessions, _, _ = linked
    ref = sessions.add_chat_user_message(task.steering_session_id, task.user_id,
                                         "queued before restart", source_provider_id="route")
    original = _request(task, ref)
    assert _admit(task, sessions, original)["status"] == "recorded"
    store.release_execution(task.task_id)
    store.restore()
    restored = store.get_task(task.task_id)
    assert restored.interrupted_by_restart
    assert restored.followups == task.followups
    assert not followup.accepts_input(restored)
    assert _admit(restored, sessions, original)["replayed"]
    another = sessions.add_chat_user_message(task.steering_session_id, task.user_id,
                                             "new after restart", source_provider_id="route")
    with pytest.raises(followup.FollowupConflict):
        _admit(restored, sessions, _request(restored, another))


def test_auto_rejects_a_message_from_before_current_attempt(linked):
    task, sessions, _, _ = linked
    ref = sessions.add_chat_user_message(task.steering_session_id, task.user_id,
                                         "old input", source_provider_id="route")
    epoch, tick = task_link_clock.stamp()
    store.checkpoint(task, steering_attempt_epoch=epoch, steering_attempt_tick=tick)
    with pytest.raises(followup.FollowupConflict):
        _admit(task, sessions, _request(task, ref))
    fresh = sessions.add_chat_user_message(task.steering_session_id, task.user_id,
                                           "new input", source_provider_id="route")
    assert _admit(task, sessions, _request(task, fresh))["status"] == "recorded"
    public = sessions.public(sessions.get(task.steering_session_id, task.user_id))
    assert all("source_epoch" not in row and "source_tick" not in row
               for row in public["messages"])


def test_explicit_does_not_cross_known_model_provider(linked):
    task, sessions, _, _ = linked
    ref = sessions.add_chat_user_message(task.steering_session_id, task.user_id,
                                         "other model", source_provider_id="not-route")
    with pytest.raises(followup.FollowupConflict):
        _admit(task, sessions, _request(task, ref, association="explicit"))
    assert task.followups == []


@pytest.mark.parametrize("max_turns", [1, 3])
def test_followup_before_tool_handoff_reconsiders_stale_candidate(linked, monkeypatch, max_turns):
    task, sessions, _, path = linked
    entered, release = Event(), Event()
    calls, approvals, tools = [], [], []

    def candidate(expression):
        return '<tool_call>' + json.dumps({
            "name": "calculator", "arguments": {"expression": expression}}) + '</tool_call>'

    def reply(model, messages, **kwargs):
        calls.append(deepcopy(messages))
        if len(calls) == 1:
            entered.set()
            assert release.wait(5)
            return candidate("1+1")
        assert "replace the calculation with 2+2" in json.dumps(messages)
        if len(calls) == 2:
            return candidate("2+2")
        assert "synthetic 4" in json.dumps(messages)
        return "complete"

    def execute(name, arguments, **kwargs):
        tools.append((name, arguments["expression"]))
        return ToolOutcome(text="synthetic 4", ok=True, artifacts=None,
                           truncated=False, elapsed_ms=1, tool_ran=True)

    def check_tool(current, name, arguments):
        assert current is task
        approvals.append((name, arguments["expression"]))

    monkeypatch.setattr(task_agent, "get_llm_response", reply)
    monkeypatch.setattr(task_agent, "execute_tool_detailed", execute)
    monkeypatch.setattr(task_agent, "check_tool", check_tool)
    agent = task_agent.TaskAgent("fixture", "synthetic", [], {},
                                user_id=task.user_id, provider_id=task.provider_id)
    agent.max_turns = max_turns

    def run():
        with task_progress.track(task):
            return agent.run("calculate using the current request")

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(run)
        try:
            assert entered.wait(5)
            ref = sessions.add_chat_user_message(task.steering_session_id, task.user_id,
                                                 "replace the calculation with 2+2",
                                                 source_provider_id="route")
            request = _request(task, ref, association="explicit")
            assert _admit(task, sessions, request)["status"] == "recorded"
        finally:
            release.set()
        if max_turns == 1:
            with pytest.raises(RuntimeError, match="当前步骤未完成"):
                future.result(5)
        else:
            assert future.result(5) == "complete"

    if max_turns == 1:
        # No spare model turn is not permission to hand off a stale proposal.
        assert approvals == tools == []
        assert task.phase == "step"
        assert len(calls) == 1
        assert _admit(task, sessions, request)["status"] == "recorded"
    else:
        assert approvals == tools == [("calculator", "2+2")]
        assert len(calls) == 3
        assert task.phase == "tool"
        assert _admit(task, sessions, request)["status"] == "included"
    row = json.loads((path / "tasks.json").read_text())["tasks"][task.task_id]
    assert len(row["followups"]) == 1
    assert row["followups"][0]["observed"] is (max_turns == 3)


@pytest.mark.parametrize("needs_approval", [False, True])
def test_followup_during_tool_preflight_is_seen_before_handoff(linked, monkeypatch, needs_approval):
    task, sessions, _, _ = linked
    entered, release = Event(), Event()
    rounds = []

    def reply(model, messages, **kwargs):
        rounds.append(deepcopy(messages))
        if len(rounds) == 1:
            return '<tool_call>{"name":"calculator","arguments":{"expression":"1+1"}}</tool_call>'
        assert json.dumps(messages).count("do not execute the proposed calculation") == 1
        assert any("上述工具提议未执行" in row["content"] for row in messages)
        return "reconsidered"

    def check_tool(current, name, arguments):
        entered.set()
        assert release.wait(5)
        if needs_approval:
            raise task_agent.ApprovalNeeded(name, arguments)

    monkeypatch.setattr(task_agent, "get_llm_response", reply)
    monkeypatch.setattr(task_agent, "check_tool", check_tool)
    monkeypatch.setattr(task_agent, "execute_tool_detailed",
                        lambda *a, **kw: pytest.fail("stale proposal handed off"))
    agent = task_agent.TaskAgent("fixture", "synthetic", [], {},
                                user_id=task.user_id, provider_id=task.provider_id)

    def run():
        with task_progress.track(task):
            return agent.run("goal")

    with ThreadPoolExecutor(max_workers=2) as pool:
        future = pool.submit(run)
        try:
            assert entered.wait(5)
            ref = sessions.add_chat_user_message(task.steering_session_id, task.user_id,
                                                 "do not execute the proposed calculation",
                                                 source_provider_id="route")
            request = _request(task, ref, association="explicit")
            # Admission must finish while the availability callback is still
            # blocked; no lock may surround that potentially slow callback.
            receipt = pool.submit(_admit, task, sessions, request).result(timeout=2)
            assert receipt["status"] == "recorded"
            assert task.phase == "step"
        finally:
            release.set()
        assert future.result(5) == "reconsidered"
    assert len(rounds) == 2
    assert task.phase == "step"
    assert _admit(task, sessions, request)["status"] == "included"


def test_followups_after_tool_handoff_do_not_repeat_in_flight_tool(linked, monkeypatch):
    task, sessions, _, _ = linked
    entered, release = Event(), Event()
    rounds, tools = [], []

    def reply(model, messages, **kwargs):
        rounds.append(deepcopy(messages))
        if len(rounds) == 1:
            return '<tool_call>{"name":"calculator","arguments":{"expression":"1+1"}}</tool_call>'
        context = json.dumps(messages)
        assert context.count("first ordered addition") == 1
        assert context.count("second ordered addition") == 1
        assert context.index("first ordered addition") < context.index("second ordered addition")
        assert "finished synthetic operation" in context
        return "complete"

    def execute(name, arguments, **kwargs):
        assert task.phase == "tool"
        tools.append((name, arguments["expression"]))
        entered.set()
        assert release.wait(5)
        return ToolOutcome(text="finished synthetic operation", ok=True, artifacts=None,
                           truncated=False, elapsed_ms=1, tool_ran=True)

    monkeypatch.setattr(task_agent, "get_llm_response", reply)
    monkeypatch.setattr(task_agent, "execute_tool_detailed", execute)
    agent = task_agent.TaskAgent("fixture", "synthetic", [], {},
                                user_id=task.user_id, provider_id=task.provider_id)

    def run():
        with task_progress.track(task):
            return agent.run("goal")

    with ThreadPoolExecutor(max_workers=2) as pool:
        future = pool.submit(run)
        try:
            assert entered.wait(5)
            requests = []
            for text in ("first ordered addition", "second ordered addition"):
                ref = sessions.add_chat_user_message(task.steering_session_id, task.user_id,
                                                     text, source_provider_id="route")
                req = _request(task, ref, association="explicit")
                requests.append(req)
                assert pool.submit(_admit, task, sessions, req).result(timeout=2)["status"] == "recorded"
                assert pool.submit(_admit, task, sessions, req).result(timeout=2)["replayed"]
            assert not future.done()
        finally:
            release.set()
        assert future.result(5) == "complete"
    assert tools == [("calculator", "1+1")]
    assert len(rounds) == 2
    assert [_admit(task, sessions, req)["status"] for req in requests] == ["included", "included"]
