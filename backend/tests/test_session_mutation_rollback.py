"""A failed pre-replace write must not leak uncommitted session state into a later flush."""
import os

import pytest

from app.session.session_store import SessionStore


@pytest.fixture
def store(tmp_path):
    return SessionStore(str(tmp_path / "sessions.json"))


@pytest.fixture
def fail_next_replace(monkeypatch, store):
    """Inject a real atomic writer failure at its last pre-commit operation."""
    replace = os.replace
    armed = False

    def fail_once(src, dst):
        nonlocal armed
        if armed and os.fspath(dst) == store.path:
            armed = False
            raise OSError("simulated session replace failure")
        return replace(src, dst)

    monkeypatch.setattr(os, "replace", fail_once)

    def arm():
        nonlocal armed
        armed = True

    return arm


def test_failed_create_is_not_listed_or_committed_by_next_write(store, fail_next_replace):
    retained = store.create("model", "owner")["session_id"]
    fail_next_replace()
    with pytest.raises(OSError):
        store.create("model", "owner")
    assert [s["session_id"] for s in store.list_summaries("owner")] == [retained]
    assert store.add_message(retained, "owner", "user", "unrelated successful write")
    reopened = SessionStore(store.path)
    assert [s["session_id"] for s in reopened.list_summaries("owner")] == [retained]


def test_failed_first_append_restores_title_and_history(store, fail_next_replace):
    sid = store.create("model", "owner")["session_id"]
    initial = store.get(sid, "owner")
    fail_next_replace()
    with pytest.raises(OSError):
        store.add_message(sid, "owner", "user", "failed first message")
    assert store.get(sid, "owner") == initial
    assert store.add_message(sid, "owner", "user", "successful first message")
    reopened = SessionStore(store.path).get(sid, "owner")
    assert reopened["title"] == "successful first mes"
    assert [m["content"] for m in reopened["messages"]] == ["successful first message"]


def test_failed_reply_is_never_visible_or_flushed_by_reaction(store, fail_next_replace):
    sid = store.create("model", "owner")["session_id"]
    assert store.add_message(sid, "owner", "assistant", "reference")
    before = store.get(sid, "owner")
    ref = before["messages"][0]["message_ref"]
    quote = store.resolve_reply(sid, "owner", ref)
    fail_next_replace()
    with pytest.raises(OSError):
        store.add_message(sid, "owner", "user", "failed quoted reply", reply_to=quote)
    assert store.get(sid, "owner") == before
    assert store.set_reaction(sid, "owner", ref, "👍")["reaction"] == "👍"
    reopened = SessionStore(store.path).get(sid, "owner")
    assert reopened["messages"] == [{**before["messages"][0], "reaction": "👍"}]


def test_failed_delete_preserves_refs_and_reactions_until_success(store, fail_next_replace):
    sid = store.create("model", "owner")["session_id"]
    assert store.add_message(sid, "owner", "assistant", "reference")
    ref = store.get(sid, "owner")["messages"][0]["message_ref"]
    assert store.set_reaction(sid, "owner", ref, "❤️")
    before = store.get(sid, "owner")
    fail_next_replace()
    with pytest.raises(OSError):
        store.delete(sid, "owner")
    assert store.get(sid, "owner") == before
    assert store.get(sid, "other") is None
    # A different session write may not silently commit the failed deletion.
    store.create("model", "other")
    assert SessionStore(store.path).get(sid, "owner") == before
    assert store.delete(sid, "owner")
    assert SessionStore(store.path).get(sid, "owner") is None


def test_failed_stream_user_save_cannot_call_upstream_or_leak_reply(
        client, enforced, store, fail_next_replace, monkeypatch):
    from app import main
    from app.core import stream_events as se

    owner = enforced("写入失败属主")
    monkeypatch.setattr(main, "sessions_store", store)
    monkeypatch.setattr(main, "USE_PIPELINE", False)
    paid_calls = []

    def fake_stream(*args, **kwargs):
        paid_calls.append(1)
        yield se.content_frame("unexpected")

    monkeypatch.setattr("app.core.streaming.stream_chat_events", fake_stream)
    sid = client.post("/v1/sessions", headers=owner).json()["session_id"]
    path = f"/v1/sessions/{sid}"
    assert client.put(path + "/messages", headers=owner,
                      json={"messages": [{"role": "assistant", "content": "reference"}],
                            "base_revision": client.get(path, headers=owner).headers["X-Fenver-History-Revision"]}).status_code == 200
    before = client.get(path, headers=owner).json()
    ref = before["messages"][0]["message_ref"]
    fail_next_replace()
    response = client.post("/v1/chat/stream", headers=owner,
                           json={"session_id": sid, "reply_to": ref,
                                 "messages": [{"role": "user", "content": "failed reply"}]})
    assert response.status_code == 200
    assert '"type": "error"' in response.text
    assert '"type": "done"' not in response.text
    assert paid_calls == []
    assert client.get(path, headers=owner).json() == before
    assert client.put(path + f"/messages/{ref}/reaction", headers=owner,
                      json={"emoji": "✅"}).status_code == 200
    monkeypatch.setattr(main, "sessions_store", SessionStore(store.path))
    assert client.get(path, headers=owner).json()["messages"] == [
        {**before["messages"][0], "reaction": "✅"}]
