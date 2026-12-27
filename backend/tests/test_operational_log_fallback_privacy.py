"""Synthetic failure paths: preserve audit/fallback results, not operator log content."""
from app.core import audit, security_log
from app.tools import builtin_tools, fetch_core, http_fetch

MARKER = "synthetic_private_operational_error_marker"
ACTION = "synthetic_private_operational_action_marker"


def _fail(*args, **kwargs):
    raise OSError(MARKER)


def test_search_usage_write_failure_does_not_echo_exception(monkeypatch, capsys):
    monkeypatch.setattr(builtin_tools.search_usage, "record_search", _fail)
    builtin_tools._note_search_usage([], True)
    out = capsys.readouterr()
    assert "这本账在漏" in out.out + out.err
    assert MARKER not in out.out + out.err


def test_fetch_allowlist_failure_is_closed_without_raw_exception(monkeypatch, capsys):
    monkeypatch.setattr(http_fetch.config_store, "fetch_allowed_hosts", _fail)
    assert http_fetch.fetch_available() is False
    out = capsys.readouterr()
    assert "读取白名单失败" in out.out + out.err
    assert MARKER not in out.out + out.err


def test_fetch_audit_failure_does_not_echo_arbitrary_action_or_error(monkeypatch, capsys):
    monkeypatch.setattr(fetch_core.audit, "log", _fail)
    fetch_core.audit_fetch(ACTION, "synthetic_owner", "example.invalid", "/", "ok", 1, 0)
    out = capsys.readouterr()
    assert "这本账在漏" in out.out + out.err
    assert MARKER not in out.out + out.err and ACTION not in out.out + out.err


def test_audit_write_failure_keeps_return_but_not_raw_action_or_error(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("AUDIT_LOG_PATH", str(tmp_path / "audit.jsonl"))
    monkeypatch.setattr(audit, "ensure_parent", _fail)
    rec = audit.log({"user_id": "synthetic_owner"}, ACTION)
    assert rec["action"] == ACTION
    out = capsys.readouterr()
    assert "没能落盘" in out.err
    assert MARKER not in out.err and ACTION not in out.err


def test_security_log_record_failure_does_not_echo_exception(monkeypatch, tmp_path, capsys):
    security_log.reset_for_tests(path=str(tmp_path / "security.jsonl"), autoflush=False)
    monkeypatch.setattr(security_log, "redact_ip", _fail)
    try:
        assert security_log.record("auth.fail", ip="203.0.113.77", account="synthetic",
                                   route="/v1/auth/login", status=401) is None
        out = capsys.readouterr()
        assert "安全日志在漏" in out.err
        assert MARKER not in out.err
    finally:
        security_log.reset_for_tests(path=str(tmp_path / "security-reset.jsonl"), autoflush=False)


def test_fetch_allowlist_stays_closed_even_when_diagnostic_sink_fails(monkeypatch):
    monkeypatch.setattr(http_fetch.config_store, "fetch_allowed_hosts", _fail)
    monkeypatch.setattr(http_fetch, "print", _fail, raising=False)
    assert http_fetch.fetch_available() is False


def test_usage_and_fetch_audit_survive_diagnostic_sink_failure(monkeypatch):
    monkeypatch.setattr(builtin_tools.search_usage, "record_search", _fail)
    monkeypatch.setattr(builtin_tools, "print", _fail, raising=False)
    monkeypatch.setattr(fetch_core.audit, "log", _fail)
    monkeypatch.setattr(fetch_core, "print", _fail, raising=False)
    builtin_tools._note_search_usage([], True)
    fetch_core.audit_fetch(ACTION, "synthetic_owner", "example.invalid", "/", "ok", 1, 0)
