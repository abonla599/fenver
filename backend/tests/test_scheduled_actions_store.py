"""Real persisted scheduler/receipts, with no external API calls."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
import threading
import subprocess
import sys
import uuid

import pytest

from app.core import scheduled_actions as sa
from app.session.session_store import SessionStore, AutomationMessageConflict
from app.tools import scheduled_action_tools as proposal_tool


def uid():
    return str(uuid.uuid4())


class Clock:
    now = datetime(2030, 1, 1, tzinfo=timezone.utc)

    def __call__(self):
        return self.now

    def advance(self, minutes):
        self.now += timedelta(minutes=minutes)


@pytest.fixture
def setup(tmp_path):
    clock = Clock()
    store = sa.ScheduledActions(str(tmp_path / "actions.json"), clock=clock)
    sessions = SessionStore(str(tmp_path / "sessions.json"))
    sid = sessions.create("model", "owner")["session_id"]
    return store, sessions, sid, clock


def spec(clock, monitor=False, **changes):
    base = {"kind": "search_monitor" if monitor else "reminder", "title": "test",
            "text": "synthetic test", "due_at": sa._iso(clock() + timedelta(minutes=5))}
    if monitor:
        base.update(interval_minutes=60, query="synthetic search", match_text="target", source="bocha")
    base.update(changes)
    return base


def propose(store, sid, clock, monitor=False, **changes):
    return store.propose("owner", sid, uid(), spec(clock, monitor, **changes),
                         available=lambda _: True)


def confirm(store, sessions, sid, proposal):
    return store.confirmation("owner", proposal["proposal_id"], sid, "allow", sessions,
                              available=lambda _: True)


def active(owner):
    return owner == "owner"


def test_unconfirmed_never_runs_and_concurrent_confirm_creates_once(setup):
    store, sessions, sid, clock = setup
    proposal = propose(store, sid, clock)
    store.run_due(sessions, active, check=lambda *_: pytest.fail("no check"))
    assert not store.actions("owner") and sessions.get(sid, "owner")["messages"] == []
    with ThreadPoolExecutor(max_workers=4) as pool:
        receipts = list(pool.map(lambda _: confirm(store, sessions, sid, proposal), range(12)))
    assert sum(not r["replayed"] for r in receipts) == 1
    aid = receipts[0]["automation_id"]
    assert all(r["automation_id"] == aid for r in receipts)
    store.deliver(sessions, active)
    store.deliver(sessions, active)
    assert len(sessions.get(sid, "owner")["messages"]) == 1
    assert store.detail("owner", aid)["confirmation_delivery"]["status"] == "published"
    clock.advance(4)
    store.run_due(sessions, active)
    assert store.detail("owner", aid)["runs_started"] == 0
    clock.advance(1)
    store.run_due(sessions, active, check=lambda *_: pytest.fail("reminder makes no search"))
    row = store.detail("owner", aid)
    assert row["status"] == "completed" and row["last_run"]["notified"]
    history = sessions.get(sid, "owner")["messages"]
    assert len(history) == 2 and all(m["role"] == "assistant" for m in history)
    assert history[-1]["content"].startswith("提醒：")
    assert history[-1]["message_ref"] == row["last_run"]["message_ref"]
    reopened = sa.ScheduledActions(store.file, clock=clock)
    reopened.run_due(SessionStore(sessions.path), active)
    assert len(SessionStore(sessions.path).get(sid, "owner")["messages"]) == 2


def test_proposal_requires_owner_session_real_assistant_anchor_and_expiry(setup):
    store, sessions, sid, clock = setup
    mid = uid()
    prop = store.propose("owner", sid, uid(), spec(clock), assistant_message_id=mid)
    with pytest.raises(sa.ActionError) as missing:
        confirm(store, sessions, sid, prop)
    assert missing.value.status == 409
    with pytest.raises(sa.ActionError) as denied:
        store.confirmation("stranger", prop["proposal_id"], sid, "allow", sessions)
    assert denied.value.status == 404
    sessions.add_message(sid, "owner", "assistant", "real proposal", message_id=mid)
    aid = confirm(store, sessions, sid, prop)["automation_id"]
    assert store.actions("stranger") == []
    with pytest.raises(sa.ActionError):
        store.transition("owner", aid, "other-session", "cancel")
    other = propose(store, sid, clock)
    clock.advance(6)
    assert store.proposals("owner", sid)[-1]["status"] == "expired"
    with pytest.raises(sa.ActionError):
        confirm(store, sessions, sid, other)
    assert len(store.actions("owner")) == 1


def test_monitor_uses_two_successes_and_never_reports_empty_as_change(setup):
    store, sessions, sid, clock = setup
    with pytest.raises(sa.ActionError):
        store.propose("owner", sid, uid(), spec(clock, True), available=lambda _: False)
    aid = confirm(store, sessions, sid, propose(store, sid, clock, True))["automation_id"]
    store.deliver(sessions, active)
    previous = {"title": "target old", "url": "https://example.invalid/old", "snippet": ""}
    new = {"title": "target new", "url": "https://example.invalid/new", "snippet": "target"}
    other = {"title": "unrelated", "url": "https://example.invalid/unrelated", "snippet": ""}
    outputs = [([previous], "ok"), ([previous, new], "ok"), ([], "network"),
               ([other, new], "ok"), ([new, previous], "ok")]
    calls = []

    def check(row, owner):
        calls.append((row["source"], row["query"], owner))
        return outputs.pop(0)

    clock.advance(5)
    for index in range(5):
        store.run_due(sessions, active, check=check)
        assert len(sessions.get(sid, "owner")["messages"]) == (2 if index == 4 else 1)
        clock.advance(60)
    row = store.detail("owner", aid)
    assert row["status"] == "completed" and row["last_run"]["reason"] == "new_result_verified"
    assert len(calls) == 5 and all(c == ("bocha", "synthetic search", "owner") for c in calls)
    message = sessions.get(sid, "owner")["messages"][-1]["content"]
    assert "不代表现实事件已证实" in message and "https://example.invalid/new" in message


def test_pause_resume_manual_replay_and_no_duplicate_run(setup):
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock, interval_minutes=30))["automation_id"]
    assert store.transition("owner", aid, sid, "pause")["status"] == "paused"
    clock.advance(10)
    store.run_due(sessions, active)
    assert store.detail("owner", aid)["runs_started"] == 0
    assert store.transition("owner", aid, sid, "resume")["status"] == "active"
    next_before = store.detail("owner", aid)["next_run_at"]
    request = uid()
    first = store.run_now("owner", aid, sid, sessions, active, request)
    assert first["manual_run"]["request_id"] == request and first["manual_run"]["status"] == "succeeded"
    replay = store.run_now("owner", aid, sid, sessions, active, request)
    assert replay["replayed"] and replay["manual_run"] == first["manual_run"]
    assert replay["runs_started"] == 0 and replay["manual_runs_started"] == 1
    assert replay["next_run_at"] == next_before
    assert len(sessions.get(sid, "owner")["messages"]) == 2
    assert store.transition("owner", aid, sid, "cancel")["status"] == "cancelled"
    clock.advance(30)
    store.run_due(sessions, active)
    assert store.detail("owner", aid)["runs_started"] == 0


def test_interrupted_network_claim_not_replayed_and_budget_durable(setup, monkeypatch):
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock, True))["automation_id"]
    clock.advance(5)
    with store.lock:
        claim = store._claim(aid)
    assert claim["last_run"]["status"] == "running"
    reopened = sa.ScheduledActions(store.file, clock=clock)
    reopened.run_due(sessions, active, check=lambda *_: pytest.fail("uncertain request must not replay"))
    assert reopened.detail("owner", aid)["last_run"]["reason"] == "interrupted"
    assert reopened.detail("owner", aid)["runs_started"] == 1
    monkeypatch.setattr(sa, "OWNER_DAILY_SEARCH_CAP", 1)
    with pytest.raises(sa.ActionError) as capped:
        reopened.run_now("owner", aid, sid, sessions, active, uid(),
                         check=lambda *_: pytest.fail("budget must block"))
    assert capped.value.status == 429


def test_outbox_recovers_after_session_append_before_checkpoint(setup, monkeypatch):
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock))["automation_id"]
    with monkeypatch.context() as m:
        m.setattr(store, "_commit", lambda *_: (_ for _ in ()).throw(sa.ActionError("disk", 503)))
        with pytest.raises(sa.ActionError):
            store.deliver(sessions, active)
    first = sessions.get(sid, "owner")["messages"]
    assert len(first) == 1 and store.detail("owner", aid)["confirmation_delivery"]["status"] == "pending"
    reopened = sa.ScheduledActions(store.file, clock=clock)
    reopened.deliver(SessionStore(sessions.path), active)
    assert reopened.detail("owner", aid)["confirmation_delivery"]["status"] == "published"
    assert SessionStore(sessions.path).get(sid, "owner")["messages"] == first


def test_notices_survive_stale_history_replace_and_do_not_recreate_deleted_session(setup):
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock))["automation_id"]
    store.deliver(sessions, active)
    previous = sessions.get(sid, "owner")["messages"]
    assert sessions.replace(sid, "owner", [])
    assert sessions.get(sid, "owner")["messages"] == previous
    with pytest.raises(AutomationMessageConflict):
        sessions.replace(sid, "owner", [dict(previous[0], content="forged")])
    assert sessions.delete(sid, "owner")
    clock.advance(5)
    store.run_due(sessions, active)
    assert sessions.get(sid, "owner") is None and store.detail("owner", aid)["status"] == "failed"


def test_model_tool_only_creates_typed_proposal_not_plan(setup, monkeypatch):
    store, sessions, sid, clock = setup
    monkeypatch.setattr(sa, "service", lambda: store)
    data = spec(clock)
    assert not proposal_tool.propose_scheduled_action(user_id="owner", **data).success
    mid = uid()
    with proposal_tool.proposal_scope("owner", sid, mid):
        assert proposal_tool.propose_scheduled_action(user_id="owner", **data).success
        assert not proposal_tool.propose_scheduled_action(user_id="other", **data).success
    assert store.actions("owner") == []
    proposals = store.proposals("owner", sid)
    assert len(proposals) == 1 and proposals[0]["assistant_message_id"] == mid
    assert proposals[0]["status"] == "pending"


def test_manual_request_preconditions_replay_receipt_but_never_run_changed_config(setup):
    store, sessions, sid, clock = setup
    p = propose(store, sid, clock, interval_minutes=30)
    aid = confirm(store, sessions, sid, p)["automation_id"]
    original = store.detail("owner", aid)
    request = uid()
    first = store.run_now("owner", aid, sid, sessions, active, request,
                          expected_revision=0, expected_state="active")
    edited = store.edit("owner", aid, sid, uid(), 0,
                        spec(clock, interval_minutes=30, title="changed"))
    assert edited["revision"] == 1
    store.transition("owner", aid, sid, "pause", expected_revision=1, expected_state="active")
    replay = store.run_now("owner", aid, sid, sessions, active, request,
                           expected_revision=0, expected_state="active")
    assert replay["replayed"] and replay["manual_run"] == first["manual_run"]
    assert replay["manual_runs_started"] == 1
    with pytest.raises(sa.ActionError) as stale:
        store.run_now("owner", aid, sid, sessions, active, uid(),
                      expected_revision=0, expected_state="active")
    assert stale.value.status == 412
    with pytest.raises(sa.ActionError):
        store.run_now("owner", aid, sid, sessions, active, uid(),
                      expected_revision=1, expected_state="active")
    with pytest.raises(sa.ActionError):
        store.transition("owner", aid, sid, "resume", expected_revision=0, expected_state="paused")
    with pytest.raises(sa.ActionError):
        store.transition("owner", aid, sid, "cancel", expected_revision=1, expected_state="active")
    blocked = store.detail("owner", aid)
    assert blocked["status"] == "paused" and blocked["manual_runs_started"] == 1
    fresh = store.run_now("owner", aid, sid, sessions, active, uid(),
                          expected_revision=1, expected_state="paused")
    assert fresh["manual_runs_started"] == 2
    assert fresh["runs_started"] == 0
    assert fresh["next_run_at"] == original["next_run_at"]
    assert store.transition("owner", aid, sid, "resume", expected_revision=1,
                            expected_state="paused")["status"] == "active"


def test_observed_expiry_remains_terminal_across_restart_and_clock_rollback(setup):
    store, sessions, sid, clock = setup
    request = uid()
    config = spec(clock)
    proposal = store.propose("owner", sid, request, config)
    clock.advance(6)
    assert store.proposals("owner", sid)[0]["status"] == "expired"
    clock.advance(-6)
    restarted = sa.ScheduledActions(store.file, clock=clock)
    assert restarted.proposals("owner", sid)[0]["status"] == "expired"
    assert restarted.propose("owner", sid, request, config)["status"] == "expired"
    for decision in ("allow", "reject"):
        with pytest.raises(sa.ActionError):
            restarted.confirmation("owner", proposal["proposal_id"], sid, decision, sessions)
    assert restarted.actions("owner") == []


def test_manual_local_recovery_replay_delivers_exact_notice_once(setup):
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock))["automation_id"]
    request = uid()
    with store.lock:
        claim = store._claim(aid, manual=True, request_id=request)
    assert claim["last_run"]["status"] == "running"
    clock.advance(-1)
    reopened = sa.ScheduledActions(store.file, clock=clock)
    first = reopened.run_now("owner", aid, sid, sessions, active, request)
    assert first["replayed"]
    assert first["manual_run"]["status"] == "succeeded" and first["manual_run"]["notified"]
    assert first["manual_run"]["finished_at"] >= first["manual_run"]["started_at"]
    assert first["manual_runs_started"] == 1 and first["runs_started"] == 0
    assert len(sessions.get(sid, "owner")["messages"]) == 2
    second = reopened.run_now("owner", aid, sid, sessions, active, request)
    assert second["manual_run"] == first["manual_run"]
    assert len(sessions.get(sid, "owner")["messages"]) == 2


@pytest.mark.parametrize("lost", ["owner", "session", "cancel"])
def test_interrupted_reminder_never_succeeds_after_target_disappears(setup, lost):
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock))["automation_id"]
    clock.advance(5)
    with store.lock:
        store._claim(aid)
    owner_active = active
    if lost == "owner":
        owner_active = lambda _: False
    elif lost == "session":
        assert sessions.delete(sid, "owner")
    else:
        store.transition("owner", aid, sid, "cancel")
    reopened = sa.ScheduledActions(store.file, clock=clock)
    reopened.run_due(sessions, owner_active)
    row = reopened.detail("owner", aid)
    assert row["last_run"]["status"] == ("discarded" if lost == "cancel" else "failed")
    assert not row["last_run"]["notified"] and row["next_run_at"] is None
    assert row["status"] == ("cancelled" if lost == "cancel" else "failed")


def test_confirmation_outbox_preserves_original_approved_spec_after_edit(setup):
    store, sessions, sid, clock = setup
    original = propose(store, sid, clock)
    aid = confirm(store, sessions, sid, original)["automation_id"]
    store.edit("owner", aid, sid, uid(), 0, spec(clock, title="new title",
                 due_at=sa._iso(clock() + timedelta(minutes=15))))
    reopened = sa.ScheduledActions(store.file, clock=clock)
    reopened.deliver(sessions, active)
    text = sessions.get(sid, "owner")["messages"][0]["content"]
    assert "已创建计划：test。" in text and original["due_at"] in text
    assert "new title" not in text
    assert reopened.detail("owner", aid)["title"] == "new title"


@pytest.mark.parametrize("change", ["cancel", "delete_session", "disable_owner"])
def test_live_check_cannot_publish_after_target_changes(setup, change):
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock, True))["automation_id"]
    available = True
    def owner_active(owner):
        return available and active(owner)
    calls = []
    def check(*_):
        nonlocal available
        calls.append("called")
        if change == "cancel":
            store.transition("owner", aid, sid, "cancel")
        elif change == "delete_session":
            sessions.delete(sid, "owner")
        else:
            available = False
        return [{"title": "target", "url": "https://example.invalid/target"}], "ok"
    clock.advance(5)
    store.run_due(sessions, owner_active, check=check)
    row = store.detail("owner", aid)
    assert calls == ["called"] and row["runs_started"] == 1
    assert row["last_run"]["status"] == ("discarded" if change == "cancel" else "failed")
    assert row["next_run_at"] is None and not row["last_run"]["notified"]
    assert row["last_run"]["reason"] == ("user_state_changed" if change == "cancel" else "owner_or_session_unavailable")

def test_two_worker_threads_and_pause_during_check_never_repeat_claim(setup):
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock, True))["automation_id"]
    entered, release = threading.Event(), threading.Event()
    calls = []
    request = uid()
    def check(*_):
        calls.append("check")
        entered.set()
        assert release.wait(5)
        return [{"title": "target", "url": "https://example.invalid/new"}], "ok"
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(store.run_now, "owner", aid, sid, sessions, active, request, check)
        try:
            assert entered.wait(5)
            with pytest.raises(sa.ActionError) as busy:
                store.run_now("owner", aid, sid, sessions, active, request, check)
            assert busy.value.status == 409
            store.run_due(sessions, active, check=check)
            assert store.transition("owner", aid, sid, "pause")["status"] == "paused"
        finally:
            release.set()
        result = first.result(timeout=5)
    assert result["manual_run"]["status"] == "discarded"
    assert result["manual_run"]["reason"] == "user_state_changed"
    assert result["manual_runs_started"] == 1 and result["runs_started"] == 0
    replay = store.run_now("owner", aid, sid, sessions, active, request, check)
    assert replay["replayed"] and replay["manual_run"] == result["manual_run"]
    assert calls == ["check"]
    assert len(sessions.get(sid, "owner")["messages"]) == 1


def test_missed_periods_across_restart_and_backward_clock_not_replayed(setup):
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock, interval_minutes=30))["automation_id"]
    clock.advance(95)
    reopened = sa.ScheduledActions(store.file, clock=clock)
    reopened.run_due(sessions, active)
    first = reopened.detail("owner", aid)
    assert first["runs_started"] == 1
    assert first["next_run_at"] == sa._iso(clock() + timedelta(minutes=30))
    clock.advance(-75)
    reopened.run_due(sessions, active)
    assert reopened.detail("owner", aid) == first
    clock.advance(105)
    reopened.run_due(sessions, active)
    next_row = reopened.detail("owner", aid)
    assert next_row["runs_started"] == 2
    assert len(sessions.get(sid, "owner")["messages"]) == 3

def test_unclean_worker_exit_keeps_claim_and_never_retries_external_check(setup):
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock, True))["automation_id"]
    request = uid()
    # A separate process really terminates after writing the durable claim,
    # before obtaining any provider result or normal shutdown cleanup.
    child = subprocess.run([sys.executable, "-c", """
import os, sys
from datetime import datetime
from app.core.scheduled_actions import ScheduledActions
store = ScheduledActions(sys.argv[1], clock=lambda: datetime.fromisoformat(sys.argv[2]))
with store.lock:
    claim = store._claim(sys.argv[3], manual=True, request_id=sys.argv[4])
assert claim["last_run"]["status"] == "running"
os._exit(23)
""", store.file, sa._iso(clock()), aid, request],
                           cwd=Path(__file__).resolve().parents[1],
                           capture_output=True, timeout=15)
    assert child.returncode == 23, child.stderr.decode(errors="replace")
    reopened = sa.ScheduledActions(store.file, clock=clock)
    result = reopened.run_now("owner", aid, sid, sessions, active, request,
                              check=lambda *_: pytest.fail("uncertain network claim must never run again"))
    assert result["replayed"] and result["manual_runs_started"] == 1
    assert result["manual_run"]["status"] == "failed"
    assert result["manual_run"]["reason"] == "interrupted"
    assert result["runs_started"] == 0

@pytest.mark.parametrize("execution", ["due", "manual"])
@pytest.mark.parametrize("state_change", ["pause", "cancel"])
def test_user_state_change_after_claim_before_search_dispatch(setup, monkeypatch, execution, state_change):
    """Cancel/pause completes after the claim, BEFORE external check starts."""
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock, True))["automation_id"]
    requests = []
    def check(*_):
        requests.append("unexpected dispatch")
        return [{"title": "target", "url": "https://example.invalid/new"}], "ok"
    entered, release = threading.Event(), threading.Event()
    original_run = store._run
    def held_run(*args, **kwargs):
        # run_due / run_now has dropped its claim lock at this point. No
        # network/check invocation has occurred and the user can transition.
        entered.set()
        assert release.wait(5)
        return original_run(*args, **kwargs)
    monkeypatch.setattr(store, "_run", held_run)
    rid = uid()
    clock.advance(5)
    with ThreadPoolExecutor(max_workers=1) as pool:
        if execution == "due":
            running = pool.submit(store.run_due, sessions, active, check=check)
        else:
            running = pool.submit(store.run_now, "owner", aid, sid, sessions, active, rid, check)
        try:
            assert entered.wait(5)
            assert not requests
            status = store.transition("owner", aid, sid, state_change)
            assert status["status"] == ("paused" if state_change=="pause" else "cancelled")
            assert not requests
        finally:
            release.set()
        running.result(timeout=5)
    assert requests == [], "state change already acknowledged before search dispatch"
    row = store.detail("owner", aid)
    assert row["last_run"]["status"] == "discarded"
    assert row["last_run"]["reason"] == "user_state_changed"
    assert not row["last_run"]["notified"]
    assert row["runs_started"] == (1 if execution=="due" else 0)
    assert row["manual_runs_started"] == (1 if execution=="manual" else 0)
    if state_change=="cancel":
        assert row["status"]=="cancelled" and row["next_run_at"] is None
    if execution=="manual":
        replay=store.run_now("owner", aid, sid, sessions, active, rid, check)
        assert replay["replayed"] and replay["manual_run"]["status"]=="discarded"
    assert len(sessions.get(sid, "owner")["messages"])==1  # confirmation receipt only

@pytest.mark.parametrize("lost", ["session", "owner"])
def test_recipient_lost_after_claim_before_search_dispatch(setup, monkeypatch, lost):
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock, True))["automation_id"]
    available = True
    calls = []
    original_run = store._run
    def invoke(*args, **kwargs):
        nonlocal available
        if lost == "session":
            assert sessions.delete(sid, "owner")
        else:
            available = False
        return original_run(*args, **kwargs)
    monkeypatch.setattr(store, "_run", invoke)
    clock.advance(5)
    def check(*_):
        calls.append("unexpected dispatch")
        return [], "ok"
    store.run_due(sessions, lambda owner: available and active(owner), check=check)
    row = store.detail("owner", aid)
    assert not calls
    assert row["status"] == "failed"
    assert row["last_run"]["reason"] == "owner_or_session_unavailable"
    assert row["runs_started"] == 1 and row["next_run_at"] is None
    # The existing conservative reservation remains, even though this local
    # gate proved the recipient unavailable before dispatch.
    assert store.data["budget"][clock().date().isoformat()]["total"] == 1


def test_manual_dispatch_explicitly_started_while_paused_is_allowed(setup):
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock, True))["automation_id"]
    assert store.transition("owner", aid, sid, "pause")["status"] == "paused"
    calls = []
    def check(*_):
        calls.append("check")
        return [{"title": "target", "url": "https://example.invalid/new"}], "ok"
    rid = uid()
    result = store.run_now("owner", aid, sid, sessions, active, rid, check,
                           expected_revision=0, expected_state="paused")
    assert result["status"] == "paused"
    assert result["manual_run"]["status"] == "succeeded"
    assert result["manual_runs_started"] == 1 and result["runs_started"] == 0
    replay = store.run_now("owner", aid, sid, sessions, active, rid, check)
    assert replay["replayed"] and replay["manual_run"] == result["manual_run"]
    assert calls == ["check"]

@pytest.mark.parametrize("changed_key", ["automation_id", "owner", "session_id", "revision", "run_id"])
def test_stale_or_mismatched_claim_cannot_dispatch_or_settle_current_run(setup, changed_key):
    """An internal stale snapshot cannot borrow another active run's egress."""
    from copy import deepcopy
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock, True))["automation_id"]
    clock.advance(5)
    with store.lock:
        claim = store._claim(aid)
    wrong = deepcopy(claim)
    if changed_key == "run_id":
        wrong["last_run"]["run_id"] = uid()
    elif changed_key == "revision":
        wrong["revision"] += 1
    else:
        wrong[changed_key] = uid()
    calls=[]
    def check(*args):
        calls.append("unexpected dispatch")
        return [], "ok"
    store._run(wrong, sessions, active, check)
    row=store.detail("owner", aid)
    assert not calls and row["last_run"] == claim["last_run"]
    # Recovery, not a mismatched caller, settles the durable unknown attempt.
    store.run_due(sessions, active, check=check)
    assert not calls
    assert store.detail("owner", aid)["last_run"]["reason"] == "interrupted"


@pytest.mark.parametrize("blocked_notice", ["confirmation", "result"])
def test_retryable_notice_failure_does_not_starve_other_scheduled_actions(
        setup, monkeypatch, blocked_notice):
    """A session-specific write failure cannot stop unrelated due reminders."""
    store, sessions, sid, clock = setup
    blocked = confirm(store, sessions, sid, propose(store, sid, clock))["automation_id"]
    other_sid = sessions.create("model", "other-owner")["session_id"]

    def other_active(owner):
        return owner in ("owner", "other-owner")

    other_proposal = store.propose("other-owner", other_sid, uid(), spec(
        clock, title="healthy other", due_at=sa._iso(clock() + timedelta(minutes=10))))
    healthy = store.confirmation("other-owner", other_proposal["proposal_id"], other_sid,
                                 "allow", sessions)["automation_id"]

    # In the result scenario, persist the original confirmation before the
    # first reminder becomes due. Fail only the chosen session/event append.
    if blocked_notice == "result":
        store.deliver(sessions, other_active)
    original_flush = SessionStore._flush

    def fail_blocked_append(instance):
        messages = instance._sessions[sid]["messages"]
        if any(row.get("automation_id") == blocked
               and row["content"].startswith("已创建计划：" if blocked_notice == "confirmation"
                                             else "提醒：") for row in messages):
            raise OSError("synthetic session-specific write failure")
        original_flush(instance)

    monkeypatch.setattr(SessionStore, "_flush", fail_blocked_append)
    clock.advance(5)
    store.run_due(sessions, other_active, check=lambda *_: pytest.fail("no egress"))
    # Reopen both real stores while the same recipient-specific failure
    # persists: the outbox must survive, not replay a claimed execution.
    store = sa.ScheduledActions(store.file, clock=clock)
    sessions = SessionStore(sessions.path)
    clock.advance(5)
    store.run_due(sessions, other_active, check=lambda *_: pytest.fail("no egress"))
    store.run_due(sessions, other_active, check=lambda *_: pytest.fail("no egress"))
    healthy_row = store.detail("other-owner", healthy)
    assert healthy_row["status"] == "completed"
    assert healthy_row["runs_started"] == 1 and healthy_row["last_run"]["notified"]
    healthy_messages = sessions.get(other_sid, "other-owner")["messages"]
    assert len(healthy_messages) == 2
    blocked_row = store.detail("owner", blocked)
    assert blocked_row["runs_started"] == (0 if blocked_notice == "confirmation" else 1)
    assert len(sessions.get(sid, "owner")["messages"]) == (0 if blocked_notice == "confirmation" else 1)

    # Recovery retries only the durable pending events and executes a
    # previously unclaimed reminder once. A second restart must be inert.
    monkeypatch.setattr(SessionStore, "_flush", original_flush)
    store.run_due(sessions, other_active, check=lambda *_: pytest.fail("no egress"))
    store = sa.ScheduledActions(store.file, clock=clock)
    sessions = SessionStore(sessions.path)
    store.run_due(sessions, other_active, check=lambda *_: pytest.fail("no egress"))
    row = store.detail("owner", blocked)
    assert row["status"] == "completed" and row["runs_started"] == 1
    assert row["last_run"]["notified"]
    assert len(sessions.get(sid, "owner")["messages"]) == 2
    assert sessions.get(other_sid, "other-owner")["messages"] == healthy_messages


def test_background_delivery_failure_defers_search_without_budget_or_egress(setup, monkeypatch):
    store, sessions, sid, clock = setup
    monitor = confirm(store, sessions, sid, propose(store, sid, clock, True))["automation_id"]
    original_publish = SessionStore.publish_automation_notice
    calls = []

    def fail_confirmation(instance, *args):
        assert args[0] == sid and args[1] == "owner" and args[2] == monitor
        raise OSError("synthetic failure")

    def check(row, owner):
        calls.append((row["automation_id"], owner))
        return [{"title": "target", "url": "https://example.invalid/result"}], "ok"

    monkeypatch.setattr(SessionStore, "publish_automation_notice", fail_confirmation)
    clock.advance(5)
    # Explicit/manual delivery has not become best effort.
    with pytest.raises(OSError):
        store.deliver(sessions, active, only=monitor)
    for _ in range(2):
        store.run_due(sessions, active, check=check)
    assert not calls and store.data["budget"] == {}
    assert store.detail("owner", monitor)["runs_started"] == 0

    monkeypatch.setattr(SessionStore, "publish_automation_notice", original_publish)
    store.run_due(sessions, active, check=check)
    store.run_due(sessions, active, check=check)
    assert calls == [(monitor, "owner")]
    assert store.data["budget"][clock().date().isoformat()]["total"] == 1


def test_background_delivery_scheduler_commit_failure_stays_fail_closed(setup, monkeypatch):
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock, True))["automation_id"]
    clock.advance(5)
    original_commit = store._commit
    with monkeypatch.context() as m:
        m.setattr(store, "_commit", lambda *_: (_ for _ in ()).throw(sa.ActionError("disk", 503)))
        with pytest.raises(sa.ActionError) as failed:
            store.run_due(sessions, active, check=lambda *_: pytest.fail("no egress"))
        assert failed.value.status == 503
    assert store._commit == original_commit
    initial = sessions.get(sid, "owner")["messages"]
    assert len(initial) == 1
    assert store.detail("owner", aid)["confirmation_delivery"]["status"] == "pending"
    assert store.data["budget"] == {} and store.detail("owner", aid)["runs_started"] == 0
    reopened = sa.ScheduledActions(store.file, clock=clock)
    reopened.deliver(SessionStore(sessions.path), active)
    assert reopened.detail("owner", aid)["confirmation_delivery"]["status"] == "published"
    assert SessionStore(sessions.path).get(sid, "owner")["messages"] == initial
