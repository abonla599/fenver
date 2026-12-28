"""Server-authored per-message instants, exact identity preservation and no old-time guesses."""
from datetime import datetime, timedelta, timezone
import json

from app.session.message_time import message_created_now, public_message_created_at
from app.session import session_store
from app.session.session_store import SessionStore


def rows(store, sid):
    return store.public(store.get(sid, "owner"))["messages"]


def test_real_append_times_are_utc_and_durable(tmp_path):
    store = SessionStore(str(tmp_path / "sessions.json"))
    sid = store.create("model", "owner")["session_id"]
    start = datetime.now(timezone.utc) - timedelta(seconds=1)
    user = store.add_chat_user_message(sid, "owner", "ask", source_provider_id="model")
    assert store.add_chat_assistant_message(sid, "owner", "answer", "answer-id", user_message_ref=user)
    original = rows(store, sid)
    end = datetime.now(timezone.utc) + timedelta(seconds=1)
    for row in original:
        stamp = datetime.fromisoformat(row["created_at"])
        assert stamp.utcoffset() == timedelta(0) and start <= stamp <= end
    assert original[0]["message_ref"] == user
    assert rows(SessionStore(store.path), sid) == original
    assert store.get(sid, "other") is None
    assert not store.add_chat_user_message(sid, "other", "intrusion", source_provider_id="model")
    assert not store.replace(sid, "other", [])
    assert rows(store, sid) == original


def test_put_never_authors_timestamp_and_keeps_only_exact_unchanged_message(tmp_path, monkeypatch):
    store = SessionStore(str(tmp_path / "sessions.json"))
    sid = store.create("model", "owner")["session_id"]
    stamps = iter(["2026-12-25T07:00:00+00:00", "2026-12-25T07:00:01+00:00"])
    monkeypatch.setattr(session_store, "message_created_now", lambda: next(stamps))
    assert store.add_message(sid, "owner", "user", "same")
    assert store.add_message(sid, "owner", "user", "same")
    first, second = rows(store, sid)
    forged = "1999-01-01T00:00:00+00:00"
    assert store.replace(sid, "owner", [dict(first, created_at=forged),
        dict(second, content="edited", created_at=forged),
        {"role": "assistant", "content": "client supplied", "created_at": forged}])
    current = rows(store, sid)
    assert current[0]["message_ref"] == first["message_ref"]
    assert current[0]["created_at"] == first["created_at"]
    assert current[1]["message_ref"] != second["message_ref"]
    assert "created_at" not in current[1] and "created_at" not in current[2]
    assert all(row.get("created_at") != forged for row in current)
    # Old no-ref PUT can preserve an unchanged *unique* row only via its existing identity match.
    assert store.replace(sid, "owner", [{"role": "user", "content": "same", "created_at": forged}])
    assert rows(store, sid)[0]["created_at"] == first["created_at"]


def test_legacy_missing_naive_or_malformed_time_is_not_backfilled_or_leaked(tmp_path):
    path = tmp_path / "sessions.json"
    path.write_text(json.dumps({"old": {"owner": "owner", "session_id": "old", "created_at": "2000-01-01T00:00:00", "messages": [
        {"role": "user", "content": "no timestamp"},
        {"role": "assistant", "content": "naive", "created_at": "2026-12-25T07:00:00"},
        {"role": "assistant", "content": "bad", "created_at": 123},
        {"role": "assistant", "content": "prior actual offset event", "created_at": "2026-12-25T15:00:00+08:00"},
    ]}}), encoding="utf-8")
    before = path.read_bytes()
    store = SessionStore(str(path))
    history = rows(store, "old")
    assert all("created_at" not in m for m in history[:3])
    assert history[3]["created_at"] == "2026-12-25T07:00:00+00:00"
    assert path.read_bytes() == before
    assert store.replace("old", "owner", history)
    assert all("created_at" not in m for m in rows(store, "old")[:3])
    assert "created_at" not in rows(store, "old")[0]
    assert public_message_created_at(None) is None
    assert public_message_created_at("garbage") is None
    assert datetime.fromisoformat(message_created_now()).utcoffset() == timedelta(0)


def test_async_result_and_automation_time_are_server_owned_idempotent_and_preserved(tmp_path, monkeypatch):
    store = SessionStore(str(tmp_path / "sessions.json"))
    sid = store.create("model", "owner")["session_id"]
    stamps = iter(["2026-12-25T07:00:00+00:00", "2026-12-25T07:00:01+00:00"])
    monkeypatch.setattr(session_store, "message_created_now", lambda: next(stamps))
    result = store.publish_task_result(sid, "owner", "task", "result")
    notice = store.publish_automation_notice(sid, "owner", "automation", "event", "notice")
    assert result[0] == notice[0] == "published"
    assert store.publish_task_result(sid, "owner", "task", "new") == result
    assert store.publish_automation_notice(sid, "owner", "automation", "event", "new") == notice
    history = rows(store, sid)
    assert [m["created_at"] for m in history] == ["2026-12-25T07:00:00+00:00", "2026-12-25T07:00:01+00:00"]
    assert store.replace(sid, "owner", [])
    assert rows(store, sid) == history
    assert store.publish_task_result(sid, "other", "task", "no")[0] == "session_missing"


def test_put_fake_timestamp_is_rejected_as_history_metadata_by_real_router(client, enforced, monkeypatch, tmp_path):
    from app import main
    owner = enforced("时间属主")
    other = enforced("时间旁人")
    monkeypatch.setattr(main, "sessions_store", SessionStore(str(tmp_path / "router.json")))
    sid = client.post("/v1/sessions", headers=owner).json()["session_id"]
    path = f"/v1/sessions/{sid}"
    body = {"messages": [{"role": "user", "content": "client authored", "created_at": "1999-01-01T00:00:00+00:00"}]}
    body["base_revision"] = client.get(path, headers=owner).headers["X-Fenver-History-Revision"]
    assert client.put(path + "/messages", headers=owner, json=body).status_code == 200
    assert "created_at" not in client.get(path, headers=owner).json()["messages"][0]
    assert client.get(path, headers=other).status_code == 404
    assert client.put(path + "/messages", headers=other, json=body).status_code == 404
