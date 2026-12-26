"""Real HTTP owner/session admission + durable scheduler; no actual egress."""
from datetime import datetime, timedelta, timezone
import uuid

import pytest

from app import main
from app.core import scheduled_actions as sa, search_keys
from app.scheduled_action_router import owner_active
from app.session.session_store import SessionStore
from tests.test_scheduled_actions_store import setup, propose, confirm, active, uid


def request_id():
    return str(uuid.uuid4())


def create_monitor(client, headers, owner, due):
    sid = client.post("/v1/sessions", headers=headers).json()["session_id"]
    response = client.post("/v1/automations/proposals", headers=headers, json={
        "request_id": request_id(), "session_id": sid, "expected_user_id": owner,
        "kind": "search_monitor", "title": "合成监控", "text": "合成检查",
        "due_at": sa._iso(due), "interval_minutes": 60, "max_runs": 3,
        "query": "synthetic fixture", "match_text": "target", "source": "bocha",
    })
    assert response.status_code == 202, response.text
    proposal = response.json()
    accepted = client.post(
        f"/v1/automations/proposals/{proposal['proposal_id']}/confirm",
        headers=headers,
        json={"expected_user_id": owner, "session_id": sid, "decision": "allow"})
    assert accepted.status_code == 202, accepted.text
    return sid, accepted.json()["automation_id"]


def test_deleted_recipient_cannot_consume_other_owners_last_quota(
        client, enforced, monkeypatch, tmp_path):
    dead, live = enforced("已删会话用户"), enforced("仍有会话用户")
    dead_owner = client.get("/v1/auth/me", headers=dead).json()["user_id"]
    live_owner = client.get("/v1/auth/me", headers=live).json()["user_id"]
    clock = [datetime(2030, 1, 1, tzinfo=timezone.utc)]
    store = sa.ScheduledActions(str(tmp_path / "actions.json"), clock=lambda: clock[0])
    sessions = SessionStore(str(tmp_path / "sessions.json"))
    monkeypatch.setattr(sa, "service", lambda: store)
    monkeypatch.setattr(main, "sessions_store", sessions)
    monkeypatch.setenv("FENVER_SCHEDULED_SEARCH_ENABLED", "1")
    monkeypatch.setenv("FENVER_SCHEDULED_SEARCH_GLOBAL_DAILY_CAP", "1")
    monkeypatch.setenv("FENVER_SCHEDULED_SEARCH_OWNER_DAILY_CAP", "1")
    monkeypatch.setattr(search_keys, "get", lambda source: "synthetic-fixture-only")
    due = clock[0] + timedelta(minutes=5)
    dead_sid, dead_aid = create_monitor(client, dead, dead_owner, due)
    live_sid, live_aid = create_monitor(client, live, live_owner, due)
    stale_sid, stale_aid = create_monitor(client, dead, dead_owner, due + timedelta(hours=1))
    assert client.delete("/v1/sessions/" + dead_sid, headers=dead).status_code == 200
    assert client.delete("/v1/sessions/" + stale_sid, headers=dead).status_code == 200
    calls = []

    def check(row, who):
        calls.append((row["automation_id"], who))
        return [{"title": "target baseline", "url": "https://example.invalid/base"}], "ok"

    clock[0] = due
    store.run_due(sessions, owner_active, check=check)
    dead_row = client.get("/v1/automations/" + dead_aid, headers=dead).json()
    live_row = client.get("/v1/automations/" + live_aid, headers=live).json()
    assert dead_row["status"] == "failed"
    assert dead_row["last_run"]["reason"] == "owner_or_session_unavailable"
    assert not dead_row["last_run"]["notified"]
    assert calls == [(live_aid, live_owner)]
    assert live_row["runs_started"] == 1
    assert live_row["last_run"]["reason"] == "baseline_recorded"
    assert store.data["budget"] == {clock[0].date().isoformat(): {
        "total": 1, "owners": {live_owner: 1}}}
    assert client.get("/v1/automations/" + live_aid, headers=dead).status_code == 404
    assert client.get("/v1/sessions/" + live_sid, headers=dead).status_code == 404

    # Full global cap must not block a truthful local failure receipt.
    body = {"expected_user_id": dead_owner, "session_id": stale_sid, "action": "run_now",
            "request_id": request_id(), "expected_state": "active", "expected_revision": 0}
    state = f"/v1/automations/{stale_aid}/state"
    first = client.post(state, headers=dead, json=body)
    assert first.status_code == 200, first.text
    receipt = first.json()["manual_run"]
    assert receipt["status"] == "failed" and receipt["reason"] == "owner_or_session_unavailable"
    assert not receipt["notified"] and first.json()["runs_started"] == 0
    previous_budget = store.data["budget"]
    reopened = sa.ScheduledActions(store.file, clock=lambda: clock[0])
    monkeypatch.setattr(sa, "service", lambda: reopened)
    replay = client.post(state, headers=dead, json=body)
    assert replay.status_code == 200 and replay.json()["replayed"]
    assert replay.json()["manual_run"] == receipt
    assert reopened.data["budget"] == previous_budget
    reopened.run_due(SessionStore(sessions.path), owner_active,
                     check=lambda *_: pytest.fail("no duplicate or stale check"))
    assert reopened.data["budget"] == previous_budget
    assert len(sessions.get(live_sid, live_owner)["messages"]) == 1


@pytest.mark.parametrize("unavailable", ["deleted", "disabled"])
def test_known_unavailable_scheduled_target_settles_even_if_clock_rolled_back(
        setup, unavailable):
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock, True))["automation_id"]
    original = clock()
    clock.advance(1440)
    store.run_now("owner", aid, sid, sessions, active, uid(),
                  check=lambda *_: ([{"title": "target", "url": "https://example.invalid/one"}], "ok"))
    clock.now = original + timedelta(minutes=5)
    if unavailable == "deleted":
        sessions.delete(sid, "owner")
    owner_check = (lambda _: False) if unavailable == "disabled" else active
    before = store.data["budget"]
    store.run_due(sessions, owner_check, check=lambda *_: pytest.fail("unavailable recipient"))
    final = store.detail("owner", aid)
    assert final["status"] == "failed" and final["next_run_at"] is None
    assert final["last_run"]["status"] == "failed"
    assert final["last_run"]["reason"] == "owner_or_session_unavailable"
    assert not final["last_run"]["notified"]
    assert store.data["budget"] == before


@pytest.mark.parametrize("initially_available", [False, True])
def test_recipient_change_around_claim_keeps_reservation_rule(setup, initially_available):
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock, True))["automation_id"]
    store.deliver(sessions, active)
    clock.advance(5)
    owner_checks = []

    def owner_flaps(owner):
        assert owner == "owner"
        owner_checks.append(owner)
        # Initially unavailable cannot be revived by a later callback after
        # a terminal no-cost receipt. Initially available may lose authority
        # just after reservation; that conservative charge must never refund.
        return initially_available if len(owner_checks) == 1 else not initially_available

    store.run_due(sessions, owner_flaps, check=lambda *_: pytest.fail("no network allowed"))
    row = store.detail("owner", aid)
    assert row["status"] == "failed" and row["last_run"]["reason"] == "owner_or_session_unavailable"
    assert row["runs_started"] == 1 and not row["last_run"]["notified"]
    budget = ({clock().date().isoformat(): {"total": 1, "owners": {"owner": 1}}}
              if initially_available else {})
    assert store.data["budget"] == budget
    assert len(owner_checks) == (2 if initially_available else 1)
    reopened = sa.ScheduledActions(store.file, clock=clock)
    reopened.run_due(SessionStore(sessions.path), active,
                     check=lambda *_: pytest.fail("terminal claim must not be replayed"))
    assert reopened.detail("owner", aid) == row
    assert reopened.data["budget"] == budget


def test_failed_disk_write_of_no_cost_terminal_receipt_does_not_claim(setup, monkeypatch):
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock, True))["automation_id"]
    store.deliver(sessions, active)
    sessions.delete(sid, "owner")
    clock.advance(5)
    with monkeypatch.context() as m:
        def fail_commit(*_):
            raise OSError("synthetic disk failure")
        m.setattr(sa, "write_json_atomic", fail_commit)
        with pytest.raises(sa.ActionError) as failed_write:
            store.run_due(sessions, active, check=lambda *_: pytest.fail("no search"))
        assert failed_write.value.status == 503
    assert store.detail("owner", aid)["last_run"] is None and store.data["budget"] == {}
    reopened = sa.ScheduledActions(store.file, clock=clock)
    reopened.run_due(SessionStore(sessions.path), active, check=lambda *_: pytest.fail("no search"))
    settled = reopened.detail("owner", aid)
    assert settled["runs_started"] == 1 and settled["last_run"]["reason"] == "owner_or_session_unavailable"
    assert reopened.data["budget"] == {}
    reopened.run_due(SessionStore(sessions.path), active, check=lambda *_: pytest.fail("no replay"))
    assert reopened.detail("owner", aid) == settled
