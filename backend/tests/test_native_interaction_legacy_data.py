"""Combined owner-private data regression across a simulated server-store reopen.

The fixtures use legacy persisted shapes, not a physical APK upgrade. Requests
exercise the real mounted auth, profile, model settings and conversation APIs.
"""
import json

from app import main
from app.core import authz, avatar, providers
from app.core.auth import AuthStore
from app.session.session_store import SessionStore


def _read(client, path, auth):
    res = client.get(path, headers=auth)
    assert res.status_code == 200, (path, res.status_code)
    return res.json()


def test_legacy_account_settings_and_history_survive_switch_reopen_and_exact_logout(
    client, enforced, monkeypatch, tmp_path,
):
    first = enforced("Legacy profile owner")
    second = enforced("Legacy profile visitor")
    uid1 = _read(client, "/v1/auth/me", first)["user_id"]
    uid2 = _read(client, "/v1/auth/me", second)["user_id"]
    users_path = tmp_path / "users.json"
    rows = json.loads(users_path.read_text(encoding="utf-8"))
    for record in rows.values():
        record.pop("avatar_key", None)
        record.pop("avatar_preset_id", None)
    users_path.write_text(json.dumps(rows), encoding="utf-8")

    history_path = tmp_path / "legacy-sessions.json"
    history_path.write_text(json.dumps({
        "fixture-a": {
            "session_id": "fixture-a", "owner": uid1, "title": "First history",
            "messages": [{"role": "assistant", "content": "Only first",
                          "message_id": "legacy-first-feedback"}],
        },
        "fixture-b": {
            "session_id": "fixture-b", "owner": uid2, "title": "Second history",
            "messages": [{"role": "assistant", "content": "Only second",
                          "message_id": "legacy-second-feedback"}],
        },
    }), encoding="utf-8")

    # Synthetic old provider records with inline credentials and persisted
    # per-owner defaults. Reopening must migrate the keys without returning
    # them in display records or mixing the owners' private selections.
    provider_path = tmp_path / "providers.json"
    keys = ["legacy-fixture-alpha", "legacy-fixture-beta"]
    provider_rows = []
    for i, uid in enumerate((uid1, uid2)):
        provider_rows.append({
            "id": f"legacy-model-{i}", "label": f"Private model {i}",
            "owner": uid, "paid_by": "user", "shared": False,
            "base_url": "https://example.invalid/v1", "api_key": keys[i],
            "model": "fixture", "supports_vision": False,
            "is_default": False,
        })
    provider_path.write_text(json.dumps(provider_rows), encoding="utf-8")
    (tmp_path / "provider_prefs.json").write_text(json.dumps({
        uid1: "legacy-model-0", uid2: "legacy-model-1",
    }), encoding="utf-8")

    # Mount new instances as a process restart would read the stored bytes.
    def reopen():
        monkeypatch.setattr(authz, "auth_store", AuthStore(str(users_path)))
        monkeypatch.setattr(main, "sessions_store", SessionStore(str(history_path)))
        provider_store = providers.ProviderStore(str(provider_path))
        monkeypatch.setattr(providers, "store", provider_store)
        monkeypatch.setattr(main, "provider_store", provider_store)

    reopen()
    assert not any("api_key" in row for row in json.loads(provider_path.read_text()))
    profiles, messages = {}, {}
    for auth, uid, sid, pid, content in (
        (first, uid1, "fixture-a", "legacy-model-0", "Only first"),
        (second, uid2, "fixture-b", "legacy-model-1", "Only second"),
    ):
        profile = _read(client, "/v1/auth/avatar", auth)
        assert profile["preset_id"] == avatar.legacy_preset(uid)
        profiles[uid] = profile
        models = _read(client, "/v1/me/providers", auth)
        assert models["default"] == pid
        assert [p["id"] for p in models["mine"]] == [pid]
        assert all(key not in json.dumps(models) for key in keys)
        assert [s["session_id"] for s in _read(client, "/v1/sessions", auth)["sessions"]] == [sid]
        msg = _read(client, f"/v1/sessions/{sid}", auth)["messages"][0]
        assert msg["content"] == content and msg["message_ref"]
        messages[uid] = msg

    assert client.get("/v1/sessions/fixture-a", headers=second).status_code == 404
    assert client.post("/v1/me/providers/default", headers=second,
                       json={"provider_id": "legacy-model-0"}).status_code == 404

    changed = client.put("/v1/auth/avatar", headers=first, json={"preset_id": "sun"})
    assert changed.status_code == 200
    ref = messages[uid1]["message_ref"]
    reaction = client.put(f"/v1/sessions/fixture-a/messages/{ref}/reaction",
                          headers=first, json={"emoji": "👍"})
    assert reaction.status_code == 200
    # Neither write should alter the second owner's model, profile or history.
    reopen()
    assert _read(client, "/v1/auth/avatar", first) == changed.json()
    assert _read(client, "/v1/auth/avatar", second) == profiles[uid2]
    restored = _read(client, "/v1/sessions/fixture-a", first)["messages"][0]
    assert restored["message_ref"] == ref and restored["reaction"] == "👍"
    assert restored["message_id"] == "legacy-first-feedback"
    assert _read(client, "/v1/sessions/fixture-b", second)["messages"][0] == messages[uid2]
    assert _read(client, "/v1/me/providers", first)["default"] == "legacy-model-0"
    assert _read(client, "/v1/me/providers", second)["default"] == "legacy-model-1"

    assert client.post("/v1/auth/logout", headers=first).status_code == 200
    assert client.get("/v1/auth/me", headers=first).status_code == 401
    assert _read(client, "/v1/auth/me", second)["user_id"] == uid2
    # A new valid login can still retrieve the first owner's persisted state;
    # revocation is not deletion of account, history, avatar or settings.
    login = client.post("/v1/auth/login",
                        json={"username": "Legacy profile owner",
                              "password": "correct-horse-battery"})
    assert login.status_code == 200
    new_first = {"Authorization": "Bearer " + login.json()["token"]}
    assert new_first != first
    assert _read(client, "/v1/auth/avatar", new_first) == changed.json()
    assert _read(client, "/v1/sessions/fixture-a", new_first)["messages"][0] == restored
    assert _read(client, "/v1/me/providers", new_first)["default"] == "legacy-model-0"
    assert _read(client, "/v1/sessions/fixture-b", second)["messages"][0] == messages[uid2]
