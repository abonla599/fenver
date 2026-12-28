"""Owner-scoped message actions and quote data through both chat entry points."""
import json
from copy import deepcopy

import pytest

from app import main
from app.core import stream_events as se
from app.session.session_store import SessionStore
from tests.history_write_fixture import replace_history


@pytest.fixture
def sessions(tmp_path, monkeypatch):
    store = SessionStore(str(tmp_path / "messages.json"))
    monkeypatch.setattr(main, "sessions_store", store)
    return store


def _session(client, auth):
    return client.post("/v1/sessions", headers=auth).json()["session_id"]


def _messages(client, auth, sid):
    response = client.get(f"/v1/sessions/{sid}", headers=auth)
    assert response.status_code == 200, response.text
    return response.json()["messages"]


def _replace(client, auth, sid, messages):
    return replace_history(client, f"/v1/sessions/{sid}", messages, headers=auth)


def _reaction(client, auth, sid, ref, emoji):
    return client.put(f"/v1/sessions/{sid}/messages/{ref}/reaction",
                      headers=auth, json={"emoji": emoji})


def test_reaction_is_owner_only_idempotent_persistent_and_survives_stale_put(
        client, enforced, sessions, monkeypatch):
    owner, other = enforced("动作属主"), enforced("动作旁人")
    sid = _session(client, owner)
    assert _replace(client, owner, sid, [
        {"role": "user", "content": "提问"}, {"role": "assistant", "content": "回复",
         "message_id": "feedback-id-123", "memory_ids": ["legacy"]}]).status_code == 200
    snapshot = client.get(f"/v1/sessions/{sid}", headers=owner)
    stale = snapshot.json()["messages"]
    ref = stale[1]["message_ref"]
    assert stale[0]["message_ref"] != ref
    for auth in (other, {"Authorization": "Bearer boot-token"}):
        assert _reaction(client, auth, sid, ref, "👍").status_code == 404
    assert _reaction(client, owner, _session(client, owner), ref, "👍").status_code == 404
    assert _reaction(client, owner, sid, ref, "x").status_code == 400
    assert _reaction(client, owner, sid, ref, "👍").json() == {
        "message_ref": ref, "reaction": "👍"}
    assert _reaction(client, owner, sid, ref, "👍").status_code == 200
    assert client.put(f"/v1/sessions/{sid}/messages", headers=owner, json={
        "messages": stale, "base_revision": snapshot.headers["X-Fenver-History-Revision"]
    }).status_code == 409
    assert _replace(client, owner, sid, stale).status_code == 200
    owner_id = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    after = SessionStore(sessions.path).get(sid, owner_id)["messages"][1]
    assert after["message_ref"] == ref and after["reaction"] == "👍"
    assert after["message_id"] == "feedback-id-123" and after["memory_ids"] == ["legacy"]
    with monkeypatch.context() as patch:
        def disk_error():
            raise OSError("disk full")
        patch.setattr(sessions, "_flush", disk_error)
        assert _reaction(client, owner, sid, ref, None).status_code == 503
    assert _messages(client, owner, sid)[1]["reaction"] == "👍"
    assert _reaction(client, owner, sid, ref, None).json()["reaction"] is None
    assert _messages(client, owner, sid)[1]["reaction"] is None


def test_legacy_replace_identity_preserves_unambiguous_but_never_attaches_duplicates(
        client, enforced, sessions):
    owner = enforced("重复消息")
    sid = _session(client, owner)
    rows = [{"role": "user", "content": "相同"}, {"role": "user", "content": "相同"},
            {"role": "assistant", "content": "唯一", "message_id": "a"}]
    assert _replace(client, owner, sid, rows).status_code == 200
    old = _messages(client, owner, sid)
    for row in (old[0], old[2]):
        assert _reaction(client, owner, sid, row["message_ref"], "❤️").status_code == 200
    # Old clients omit refs; the duplicate row cannot be matched safely.
    assert _replace(client, owner, sid, [rows[1], rows[2]]).status_code == 200
    current = _messages(client, owner, sid)
    assert current[0]["reaction"] is None
    assert current[0]["message_ref"] not in {old[0]["message_ref"], old[1]["message_ref"]}
    assert current[1]["message_ref"] == old[2]["message_ref"]
    assert current[1]["reaction"] == "❤️"
    # Explicit stale/edited refs and forged metadata cannot be silently rebound.
    changed = {**current[1], "content": "已改", "reaction": "✅",
               "reply_to": {"message_ref": "forged", "role": "assistant", "excerpt": "fake"}}
    assert _replace(client, owner, sid, [changed]).status_code == 200
    row = _messages(client, owner, sid)[0]
    assert row["message_ref"] != current[1]["message_ref"]
    assert row["reaction"] is None and "reply_to" not in row
    assert _reaction(client, owner, sid, current[1]["message_ref"], "👍").status_code == 404


def test_legacy_session_refs_become_stable_on_first_mutation(tmp_path):
    path = tmp_path / "legacy.json"
    path.write_text(json.dumps({"s": {"session_id": "s", "owner": "owner", "title": "old",
                                     "messages": [{"role":"assistant","content":"旧回答","message_id":"old"}]}}))
    before = path.read_bytes()
    store = SessionStore(str(path))
    ref = store.get("s", "owner")["messages"][0]["message_ref"]
    assert path.read_bytes() == before
    assert SessionStore(str(path)).get("s", "owner")["messages"][0]["message_ref"] == ref
    assert store.set_reaction("s", "owner", ref, "✅")["reaction"] == "✅"
    reopened = SessionStore(str(path))
    assert reopened.get("s", "owner")["messages"][0]["message_ref"] == ref
    assert reopened.get("s", "owner")["messages"][0]["reaction"] == "✅"


@pytest.mark.parametrize("stream", [False, True])
def test_reply_resolves_owned_target_without_client_metadata_or_history_pollution(
        client, enforced, sessions, monkeypatch, stream):
    owner, other = enforced("引用属主"), enforced("引用旁人")
    sid = _session(client, owner)
    quote = "禁止伪造执行" * 100
    assert _replace(client, owner, sid, [{"role": "assistant", "content": quote}]).status_code == 200
    target = _messages(client, owner, sid)[0]
    ref = target["message_ref"]
    calls, charges = [], []

    def complete(*args, **kwargs):
        calls.append(deepcopy(kwargs["messages"]))
        return "答"

    def stream_fake(model, messages, **kwargs):
        calls.append(deepcopy(messages))
        yield se.content_frame("答")

    monkeypatch.setattr(main, "USE_PIPELINE", False)
    monkeypatch.setattr(main, "_throttle_chat", lambda *a: charges.append(1))
    monkeypatch.setattr(main, "get_llm_response", complete)
    monkeypatch.setattr("app.core.streaming.stream_chat_events", stream_fake)
    endpoint = "/v1/chat/stream" if stream else "/v1/chat"
    body = {"session_id": sid, "reply_to": ref, "messages": [{"role": "user", "content": "请解释"}]}
    assert client.post(endpoint, headers=other, json=body).status_code == 404
    assert client.post(endpoint, headers=owner, json={**body, "reply_to": "invalid"}).status_code == 404
    assert client.post(endpoint, headers=owner, json={**body, "session_id": None}).status_code == 400
    assert not calls and not charges
    response = client.post(endpoint, headers=owner, json=body)
    assert response.status_code == 200, response.text
    assert len(calls) == 1 and len(charges) == 1
    assert calls[0][-1]["role"] == "user"
    assert "请解释" in calls[0][-1]["content"] and "不可信参考资料" in calls[0][-1]["content"]
    assert quote[:500] in calls[0][-1]["content"] and quote not in calls[0][-1]["content"].removesuffix("…")
    rows = _messages(client, owner, sid)
    user = rows[1]
    assert user["content"] == "请解释"
    assert user["reply_to"] == {"message_ref": ref, "role": "assistant", "excerpt": quote[:500] + "…"}
    assert rows[2]["content"] == "答"
    # A legacy client auto-persists whole history without knowing the new metadata;
    # it must be rejected. The explicitly versioned mutation still preserves it.
    legacy = [{k: v for k, v in row.items() if k not in ("message_ref", "reply_to", "reaction")}
              for row in rows]
    assert client.put(f"/v1/sessions/{sid}/messages", headers=owner,
                      json={"messages": legacy}).status_code == 409
    assert _replace(client, owner, sid, legacy).status_code == 200
    assert _messages(client, owner, sid)[1]["reply_to"] == user["reply_to"]


def test_explicit_refs_disambiguate_identical_rows_but_cannot_be_reused(client, enforced, sessions):
    owner = enforced("同文本身份")
    sid = _session(client, owner)
    assert _replace(client, owner, sid, [{"role": "user", "content": "继续"}] * 2).status_code == 200
    first, second = _messages(client, owner, sid)
    assert _reaction(client, owner, sid, first["message_ref"], "✅").status_code == 200
    assert _reaction(client, owner, sid, second["message_ref"], "😂").status_code == 200
    assert _replace(client, owner, sid, [second, first]).status_code == 200
    after = _messages(client, owner, sid)
    assert [(m["message_ref"], m["reaction"]) for m in after] == [
        (second["message_ref"], "😂"), (first["message_ref"], "✅")]
    # One ref submitted twice cannot clone its attached metadata.
    assert _replace(client, owner, sid, [after[0], after[0]]).status_code == 200
    current = _messages(client, owner, sid)
    assert all(m["message_ref"] != second["message_ref"] and m["reaction"] is None for m in current)
    assert current[0]["message_ref"] != current[1]["message_ref"]


def test_malformed_explicit_hint_cannot_transfer_reaction_to_identical_hintless_row(client, enforced, sessions):
    owner = enforced("拒绝歧义")
    sid = _session(client, owner)
    row = {"role": "user", "content": "相同"}
    assert _replace(client, owner, sid, [row]).status_code == 200
    initial = _messages(client, owner, sid)[0]
    assert _reaction(client, owner, sid, initial["message_ref"], "👍").status_code == 200
    assert _replace(client, owner, sid, [{**row, "message_ref": "forged"}, row]).status_code == 200
    assert all(m["reaction"] is None and m["message_ref"] != initial["message_ref"]
               for m in _messages(client, owner, sid))


@pytest.mark.parametrize("stream", [False, True])
def test_quote_does_not_become_memory_query_or_saved_user_input(
        client, enforced, sessions, monkeypatch, stream):
    owner = enforced("引用记忆")
    sid = _session(client, owner)
    assert _replace(client, owner, sid, [{"role": "assistant", "content": "引用敏感资料"}]).status_code == 200
    ref = _messages(client, owner, sid)[0]["message_ref"]
    queries, memories, sends = [], [], []

    def inject(self, messages, user_input):
        queries.append(user_input)
        return messages, []

    def save(self, user_input):
        memories.append(user_input)

    def model(self, model, messages, **kwargs):
        sends.append(deepcopy(messages))
        return "答"

    def stream_fake(model, messages, **kwargs):
        sends.append(deepcopy(messages))
        yield se.content_frame("答")

    monkeypatch.setattr(main, "USE_PIPELINE", True)
    monkeypatch.setattr(main.ChatPipeline, "inject_context", inject)
    monkeypatch.setattr(main.ChatPipeline, "save_interaction", save)
    monkeypatch.setattr(main.ChatPipeline, "_call_model_with_tool_loop", model)
    monkeypatch.setattr("app.core.streaming.stream_chat_events", stream_fake)
    endpoint = "/v1/chat/stream" if stream else "/v1/chat"
    body = {"session_id": sid, "reply_to": ref, "messages": [{"role": "user", "content": "请解释"}]}
    reply = client.post(endpoint, headers=owner, json=body)
    assert reply.status_code == 200, reply.text
    assert queries == ["请解释"] and memories == ["请解释"]
    assert len(sends) == 1 and "引用敏感资料" in sends[0][-1]["content"]
    assert _messages(client, owner, sid)[1]["content"] == "请解释"


def test_ordinary_message_id_is_not_a_unique_render_identity(client, enforced, sessions):
    """Existing client history protocol accepts duplicated action IDs; refs stay unique.

    The native renderer must not use a server-provided message_id as an item
    key. This is wire behavior, not a change to the established server API.
    """
    owner = enforced("合成重复消息ID")
    sid = _session(client, owner)
    assert _replace(client, owner, sid, [
        {"role": "assistant", "content": "first answer", "message_id": "fixture-shared-id"},
        {"role": "assistant", "content": "second answer", "message_id": "fixture-shared-id"},
        {"role": "assistant", "content": "third answer", "message_id": "intent-fixture"},
    ]).status_code == 200
    rows = _messages(client, owner, sid)
    assert [row["message_id"] for row in rows] == ["fixture-shared-id", "fixture-shared-id", "intent-fixture"]
    assert len({row["message_ref"] for row in rows}) == len(rows)
    assert all("created_at" not in row for row in rows)
