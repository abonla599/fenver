from datetime import datetime, timedelta, timezone
import threading

import pytest

from app.core import scheduled_actions as sa
from app.core.scheduled_recurrence import next_due
from tests.test_scheduled_actions_store import setup, propose, confirm, active, uid


def dt(text):
    return datetime.fromisoformat(text)


@pytest.mark.parametrize("anchor,rule,zone,after,expected", [
    ("2026-03-07T02:30:00-05:00", "daily", "America/New_York",
     "2026-03-07T02:30:00-05:00", "2026-03-08T03:00:00-04:00"),
    ("2026-10-31T01:30:00-04:00", "daily", "America/New_York",
     "2026-10-31T01:30:00-04:00", "2026-11-01T01:30:00-04:00"),
    ("2026-10-31T01:30:00-04:00", "daily", "America/New_York",
     "2026-11-01T01:30:00-04:00", "2026-11-02T01:30:00-05:00"),
    ("2030-01-04T09:00:00+08:00", "weekdays", "Asia/Shanghai",
     "2030-01-04T09:00:00+08:00", "2030-01-07T09:00:00+08:00"),
    ("2030-01-01T09:00:00+08:00", "weekly", "Asia/Shanghai",
     "2030-01-09T09:00:00+08:00", "2030-01-15T09:00:00+08:00"),
    ("2030-01-31T09:00:00+08:00", "monthly", "Asia/Shanghai",
     "2030-01-31T09:00:00+08:00", "2030-02-28T09:00:00+08:00"),
    ("2030-01-31T09:00:00+08:00", "monthly", "Asia/Shanghai",
     "2030-02-28T09:00:00+08:00", "2030-03-31T09:00:00+08:00"),
])
def test_wall_calendar_gap_fold_weekday_and_month_end(anchor, rule, zone, after, expected):
    assert next_due(dt(anchor), rule, zone, None, dt(after)) == dt(expected)


def test_elapsed_period_skips_missed_and_single_has_no_repeat():
    anchor = dt("2030-01-01T09:00:00+00:00")
    after = dt("2030-01-01T09:45:00+00:00")
    assert next_due(anchor, "periodic", "UTC", 30, after) == dt("2030-01-01T10:00:00+00:00")
    assert next_due(anchor, "once", "UTC", None, anchor) is None


def test_manual_single_is_separate_and_notification_toggle_is_real(setup):
    store, sessions, sid, clock = setup
    proposal = propose(store, sid, clock, notification_enabled=False)
    aid = confirm(store, sessions, sid, proposal)["automation_id"]
    before = store.detail("owner", aid)
    req = uid()
    manual = store.run_now("owner", aid, sid, sessions, active, req)
    assert manual["status"] == "active" and manual["next_run_at"] == before["next_run_at"]
    assert manual["runs_started"] == 0 and manual["manual_runs_started"] == 1
    assert manual["manual_run"]["notification_status"] == "disabled"
    assert len(sessions.get(sid, "owner")["messages"]) == 1  # only real confirmation
    clock.advance(5)
    store.run_due(sessions, active)
    after = store.detail("owner", aid)
    assert after["status"] == "completed" and after["runs_started"] == 1
    assert not after["last_run"]["notified"] and after["last_run"]["notification_status"] == "disabled"
    assert len(sessions.get(sid, "owner")["messages"]) == 1
    replay = store.run_now("owner", aid, sid, sessions, active, req)
    assert replay["replayed"] and replay["manual_run"] == manual["manual_run"]


def test_edit_revision_idempotence_preserves_original_rule_and_prior_runs(setup):
    store, sessions, sid, clock = setup
    proposal = propose(store, sid, clock, interval_minutes=30)
    aid = confirm(store, sessions, sid, proposal)["automation_id"]
    clock.advance(5)
    store.run_due(sessions, active)
    current = store.detail("owner", aid)
    assert current["runs_started"] == 1
    request = uid()
    config = dict(sa.normalize(current), title="edited title")
    edited = store.edit("owner", aid, sid, request, 0, config)
    assert edited["revision"] == 1 and edited["runs_started"] == 1
    assert edited["next_run_at"] == current["next_run_at"]
    assert store.edit("owner", aid, sid, request, 0, config)["replayed"]
    with pytest.raises(sa.ActionError):
        store.edit("owner", aid, sid, request, 0, {**config, "title": "conflict"})
    with pytest.raises(sa.ActionError):
        store.edit("owner", aid, sid, uid(), 0, config)
    edit2 = dict(config, recurrence="monthly", interval_minutes=None, timezone="Asia/Shanghai",
                 due_at="2030-01-31T09:00:00+08:00")
    new = store.edit("owner", aid, sid, uid(), 1, edit2)
    assert new["runs_started"] == 0 and new["total_runs_started"] == 1
    assert new["next_run_at"] == "2030-01-31T01:00:00+00:00"
    assert new["revision"] == 2 and new["recurrence"] == "monthly"
    assert store.proposals("owner", sid)[0]["title"] == proposal["title"]
    restored = sa.ScheduledActions(store.file, clock=clock)
    canonical = {k: v for k, v in new.items() if k not in ("applied_revision", "request_id", "replayed")}
    assert restored.detail("owner", aid) == canonical


def test_worker_uses_real_background_thread(setup, monkeypatch):
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock))["automation_id"]
    clock.advance(5)
    observed = threading.Event()
    real = store.run_due

    def run(*a, **kw):
        real(*a, **kw)
        observed.set()

    monkeypatch.setattr(store, "run_due", run)
    monkeypatch.setattr(sa, "service", lambda: store)
    try:
        sa.enable_scheduler(lambda: sessions, active)
        assert observed.wait(3)
    finally:
        sa.disable_scheduler()
    row = store.detail("owner", aid)
    assert row["status"] == "completed" and row["last_run"]["notified"]


def test_calendar_rejects_unsupported_zone_and_wrong_weekday(setup):
    store, sessions, sid, clock = setup
    with pytest.raises(sa.ActionError):
        propose(store, sid, clock, recurrence="daily", timezone="Not/A_Real_Zone")
    with pytest.raises(sa.ActionError):
        propose(store, sid, clock, recurrence="weekdays", timezone="Asia/Shanghai",
                due_at="2030-01-05T09:00:00+08:00")


def test_paused_manual_keeps_status_and_schedule(setup):
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock, interval_minutes=30))["automation_id"]
    paused = store.transition("owner", aid, sid, "pause")
    ran = store.run_now("owner", aid, sid, sessions, active, uid())
    assert ran["status"] == "paused" and ran["next_run_at"] == paused["next_run_at"]
    assert ran["runs_started"] == 0 and ran["manual_runs_started"] == 1
    assert ran["manual_run"]["status"] == "succeeded" and ran["manual_run"]["notified"]


def test_manual_monitor_does_not_confirm_rapid_repeat_or_reschedule(setup):
    store, sessions, sid, clock = setup
    aid = confirm(store, sessions, sid, propose(store, sid, clock, True))["automation_id"]
    previous = [{"title": "target original", "url": "https://example.invalid/original"}]
    new = [{"title": "target fresh", "url": "https://example.invalid/fresh"}]
    def initial(*_):
        return previous, "ok"
    def found(*_):
        return new, "ok"
    before = store.detail("owner", aid)["next_run_at"]
    store.run_now("owner", aid, sid, sessions, active, uid(), check=initial)
    store.run_now("owner", aid, sid, sessions, active, uid(), check=found)
    third = store.run_now("owner", aid, sid, sessions, active, uid(), check=found)
    assert third["manual_run"]["reason"] == "no_verified_change"
    assert third["status"] == "active" and third["next_run_at"] == before
    assert len(sessions.get(sid, "owner")["messages"]) == 1
    clock.advance(60)
    fourth = store.run_now("owner", aid, sid, sessions, active, uid(), check=found)
    assert fourth["manual_run"]["reason"] == "new_result_verified"
    assert fourth["status"] == "active" and fourth["next_run_at"] == before
    assert fourth["runs_started"] == 0 and fourth["manual_runs_started"] == 4
    assert len(sessions.get(sid, "owner")["messages"]) == 2


# Fixed UTC instants and independently specified plan-local labels for Web cards.
PLAN_TIME_CASES = [
    ('DST repeat', 'America/New_York', 'periodic', 60,
     '2027-11-07T05:30:00+00:00', '2027-11-07T06:30:00+00:00',
     '2027-11-07 01:30:00 GMT-04:00', '2027-11-07 01:30:00 GMT-05:00'),
    ('DST gap', 'America/New_York', 'daily', None,
     '2027-03-13T07:30:00+00:00', '2027-03-14T07:00:00+00:00',
     '2027-03-13 02:30:00 GMT-05:00', '2027-03-14 03:00:00 GMT-04:00'),
    ('quarter hour', 'Asia/Kathmandu', 'daily', None,
     '2027-01-01T18:30:00+00:00', '2027-01-02T18:30:00+00:00',
     '2027-01-02 00:15:00 GMT+05:45', '2027-01-03 00:15:00 GMT+05:45'),
    ('half hour', 'Australia/Adelaide', 'daily', None,
     '2027-06-01T14:45:00+00:00', '2027-06-02T14:45:00+00:00',
     '2027-06-02 00:15:00 GMT+09:30', '2027-06-03 00:15:00 GMT+09:30'),
    ('fraction', 'Europe/Paris', 'daily', None,
     '2027-01-01T23:59:59.123456+00:00', '2027-01-02T23:59:59.123456+00:00',
     '2027-01-02 00:59:59.123456 GMT+01:00', '2027-01-03 00:59:59.123456 GMT+01:00'),
    ('weekend', 'Asia/Shanghai', 'weekdays', None,
     '2027-01-01T00:15:00+00:00', '2027-01-04T00:15:00+00:00',
     '2027-01-01 08:15:00 GMT+08:00', '2027-01-04 08:15:00 GMT+08:00'),
    ('non-leap month', 'Pacific/Auckland', 'monthly', None,
     '2027-01-30T11:05:00+00:00', '2027-02-27T11:05:00+00:00',
     '2027-01-31 00:05:00 GMT+13:00', '2027-02-28 00:05:00 GMT+13:00'),
]


@pytest.mark.parametrize("case", PLAN_TIME_CASES, ids=lambda case: case[0])
def test_plan_occurrence_exact_instant(case):
    _, zone, rule, interval, start, following, _, _ = case
    anchor = dt(start)
    assert next_due(anchor, rule, zone, interval, anchor) == dt(following)
