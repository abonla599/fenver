"""Mounted session API contracts after the HTTP boundary extraction."""
import inspect
from collections import Counter

from app import main
from app.core.authz import current_principal
from app.session import session_router
from app.session.session_store import SessionStore


def test_session_router_endpoints_are_unique_and_keep_legacy_imports():
    # Export-ticket routes retain their separate capability policy in main.
    names = {
        ("POST", "/v1/sessions"): "create_session",
        ("GET", "/v1/sessions"): "list_sessions",
        ("GET", "/v1/sessions/{session_id}"): "get_session",
        ("DELETE", "/v1/sessions/{session_id}"): "delete_session",
        ("PUT", "/v1/sessions/{session_id}/messages"): "replace_session_messages",
        ("PUT", "/v1/sessions/{session_id}/messages/{message_ref}/reaction"):
            "set_message_reaction",
    }
    routes = [(method, route.path, route) for route in main.app.routes
              if (route.path == "/v1/sessions" or route.path.startswith("/v1/sessions/"))
              and route.path != "/v1/sessions/{session_id}/export-ticket"
              for method in route.methods]
    assert Counter((method, path) for method, path, _ in routes) == dict.fromkeys(names, 1)
    for method, path, route in routes:
        name = names[(method, path)]
        assert route.endpoint == getattr(main, name)
        assert route.name == name
        assert route.status_code is None
        assert route.endpoint.__module__ == session_router.__name__
        assert not inspect.iscoroutinefunction(route.endpoint)
        assert any(dep.call is current_principal for dep in route.dependant.dependencies)
    assert main.SessionMessagesRequest is session_router.SessionMessagesRequest
    assert main.MessageReactionRequest is session_router.MessageReactionRequest


def test_live_store_binding_is_shared_by_session_routes_and_export(
        client, enforced, monkeypatch, tmp_path):
    owner = enforced("模块属主")
    other = enforced("模块旁人")
    admin = {"Authorization": "Bearer boot-token"}
    first = SessionStore(str(tmp_path / "first.json"))
    second = SessionStore(str(tmp_path / "second.json"))

    # Router registration already completed; replacing the app-owned store
    # must affect all six routes and the unchanged export permission boundary.
    monkeypatch.setattr(main, "sessions_store", first)
    create = client.post("/v1/sessions", headers=owner)
    assert create.status_code == 200
    sid = create.json()["session_id"]
    path = f"/v1/sessions/{sid}"
    body = {"messages": [{"role": "assistant", "content": "第一份会话资料"}]}
    body["base_revision"] = client.get(path, headers=owner).headers["X-Fenver-History-Revision"]
    assert client.put(path + "/messages", headers=owner, json=body).status_code == 200
    detail = client.get(path, headers=owner).json()
    ref = detail["messages"][0]["message_ref"]
    assert client.put(path + f"/messages/{ref}/reaction", headers=owner,
                      json={"emoji": "👍"}).json()["reaction"] == "👍"

    for visitor in (other, admin):
        assert client.get(path, headers=visitor).status_code == 404
        assert client.put(path + "/messages", headers=visitor, json=body).status_code == 404
        assert client.put(path + f"/messages/{ref}/reaction", headers=visitor,
                          json={"emoji": "👍"}).status_code == 404
        assert client.delete(path, headers=visitor).status_code == 404
        assert client.post(path + "/export-ticket", headers=visitor).status_code == 404

    monkeypatch.setattr(main, "sessions_store", second)
    assert client.get("/v1/sessions", headers=owner).json() == {"sessions": []}
    missing = client.get(path, headers=owner)
    assert missing.status_code == 404
    assert client.post(path + "/export-ticket", headers=owner).json() == missing.json()

    monkeypatch.setattr(main, "sessions_store", first)
    ticket = client.post(path + "/export-ticket", headers=owner)
    assert ticket.status_code == 200
    exported = client.get(ticket.json()["path"])
    assert exported.status_code == 200
    assert "第一份会话资料" in exported.text
    assert client.get(ticket.json()["path"]).status_code == 404
    assert client.delete(path, headers=owner).status_code == 200
    assert client.get("/v1/sessions", headers=owner).json() == {"sessions": []}
