from app.core import usage


def test_rolling_week_only_uses_existing_owner_counters(tmp_path, monkeypatch):
    path = tmp_path / 'usage.json'
    monkeypatch.setenv('USAGE_DB_PATH', str(path))
    usage.restore(str(path))
    try:
        usage.record_call('a', 'p', 'operator', total_tokens=8, day='2026-12-29')
        usage.record_call('a', 'q', 'user', day='2026-12-29')
        usage.record_call('a', 'p', 'user', total_tokens=3, day='2027-01-01')
        usage.record_call('b', 'q', 'operator', total_tokens=99999, day='2027-01-01')
        usage.record_call('a', 'q', 'user', total_tokens=9999, day='2026-12-25')
        before = path.read_bytes()
        rows = usage.daily_history_for_user('a', '2027-01-01')
        assert [x['day'] for x in rows] == ['2026-12-26','2026-12-27','2026-12-28','2026-12-29','2026-12-30','2026-12-31','2027-01-01']
        assert rows[0] == dict(day='2026-12-26', calls=0, total_tokens=0, unknown_usage=0)
        assert rows[3] == dict(day='2026-12-29', calls=2, total_tokens=8, unknown_usage=1)
        assert rows[-1] == dict(day='2027-01-01', calls=1, total_tokens=3, unknown_usage=0)
        assert path.read_bytes() == before
        assert all(x['calls'] == 0 for x in usage.daily_history_for_user('no-owner','2027-01-01'))
    finally:
        usage.restore(str(tmp_path / 'empty.json'))


def test_invalid_legacy_date_does_not_invent_a_week():
    assert usage.daily_history_for_user('a', '2026-02-30') is None
    assert usage.daily_history_for_user('a', '0001-01-02') is None
