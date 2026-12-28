"""v0.43.0 (8ba0305) Android wire contract against the assembled FastAPI app."""
import json

from app import main
from app.core import stream_events, streaming
from app.session.session_store import SessionStore
from tests.conftest import peer_client

REVISION = "X-Fenver-History-Revision"


def _login(client):
    # Api.kt login / me. Android only sends the bearer on subsequent calls.
    response = client.post("/v1/auth/login", json={
        "username": "synthetic43", "password": "correct-horse-battery"})
    assert response.status_code == 200
    data = response.json()
    assert data["token"] and data["device_secret"] and data["user_id"]
    client.cookies.clear()
    bearer = {"Authorization": "Bearer " + data["token"]}
    me = client.get("/v1/auth/me", headers=bearer).json()
    assert me["username"] == "synthetic43" and me["role"] == "user"
    assert me["user_id"] == data["user_id"]
    return bearer, me["user_id"]


def test_android_stream_save_and_reaction_invalidate_web_snapshot(
        client, enforced, monkeypatch, tmp_path, request):
    store = SessionStore(str(tmp_path / "sessions.json"))
    monkeypatch.setattr(main, "sessions_store", store)
    calls = []

    def model(model, messages, *, user_id=None, **kwargs):
        calls.append((user_id, messages[-1]["content"]))
        yield stream_events.content_frame("synthetic answer")

    monkeypatch.setattr(streaming, "stream_chat_events", model)
    enforced("synthetic43")
    other = enforced("synthetic44")
    android, uid = _login(client)
    web = peer_client(("127.0.0.1", 54322))
    request.addfinalizer(web.close)
    web_token, web_uid = _login(web)
    assert uid == web_uid and android != web_token
    assert web.post("/v1/auth/adopt", headers=web_token).status_code == 200
    web.headers["X-CSRF"] = "1"
    expected = {"X-Fenver-Expected-Owner": uid}

    sid = client.post("/v1/sessions?model=fake-model", headers=android).json()["session_id"]
    path = f"/v1/sessions/{sid}"
    save = path + "/messages"
    question = {"role": "user", "content": "synthetic question"}
    response = client.post("/v1/chat/stream", headers=android, json={
        "model": "fake-model", "provider": "fake-model", "attachments": [],
        "messages": [question], "session_id": sid})
    assert response.status_code == 200
    frames = [json.loads(line[6:]) for line in response.text.splitlines()
              if line.startswith("data: ")]
    done = frames[-1]
    assert done["type"] == "done" and done["full_text"] == "synthetic answer"
    assert done["message_id"] and done["message_id"] == frames[0]["message_id"]

    # ChatUi.persist runs BEFORE refreshMessageMetadata. The fresh turn
    # therefore has no refs; SessionApi.replaceMessages sends no revision.
    before = web.get(path, headers=expected)
    rows = before.json()["messages"]
    assert rows[1]["message_id"] == done["message_id"]
    payload = {"messages": [question, {
        "role": "assistant", "content": done["full_text"],
        "message_id": done["message_id"], "model": done["model"]}]}
    assert client.put(save, headers=android, json=payload).json() == {
        "status": "updated", "count": 2}
    reopened = client.get(path, headers=android).json()
    assert reopened["session_id"] == sid and reopened["messages"] == rows
    snapshot = web.get(path, headers=expected)
    ref = rows[1]["message_ref"]
    reaction = f"{save}/{ref}/reaction"
    assert client.put(reaction, headers=android, json={"emoji": "👍"}).json() == {
        "message_ref": ref, "reaction": "👍"}

    # A reopened 0.43 session echoes refs but omits reaction and server metadata.
    for item, row in zip(payload["messages"], rows):
        item["message_ref"] = row["message_ref"]
    reacted = web.get(path, headers=expected)
    assert client.put(save, headers=android, json=payload).status_code == 200
    fresh = web.get(path, headers=expected)
    assert fresh.headers[REVISION] == reacted.headers[REVISION] != snapshot.headers[REVISION]
    assert fresh.json()["messages"] == [rows[0], dict(rows[1], reaction="👍")]

    # A legacy save must preserve the private answer receipt across restart.
    disk = SessionStore(store.path)
    receipt = disk.get_ordinary_answer_provenance(
        sid, uid, ref, base_revision=fresh.headers[REVISION])
    assert receipt and receipt["user_message_ref"] == rows[0]["message_ref"]
    assert disk.get_ordinary_answer_provenance(
        sid, uid, ref, base_revision=snapshot.headers[REVISION]) is None
    assert "_ordinary_answer_binding" not in fresh.text

    # Neither a missing precondition nor knowledge of the path grants ownership.
    denied = client.get(path, headers=other)
    assert denied.status_code == 404 and REVISION not in denied.headers
    assert client.put(save, headers=other, json={"messages": []}).status_code == 404
    assert client.put(reaction, headers=other, json={"emoji": None}).status_code == 404
    assert client.put(save, json=payload).status_code == 401
    assert web.get(path, headers={"X-Fenver-Expected-Owner": "wrong"}).status_code == 409

    edit = {"messages": rows[:1], "base_revision": snapshot.headers[REVISION]}
    assert web.put(save, json=edit).status_code == 409
    unchanged = web.get(path, headers=expected)
    assert unchanged.headers[REVISION] == fresh.headers[REVISION]
    assert unchanged.json() == fresh.json()
    edit["base_revision"] = fresh.headers[REVISION]
    assert web.put(save, json=edit).status_code == 200
    assert client.get(path, headers=android).json()["messages"] == rows[:1]
    assert calls == [(uid, question["content"])]

    # A legacy clear cannot invalidate a current Web edit or resurrect old rows.
    current = web.get(path, headers=expected)
    assert client.put(save, headers=android, json={"messages": []}).status_code == 409
    assert client.put(save, headers=android, json=payload).status_code == 409
    unchanged = web.get(path, headers=expected)
    assert unchanged.headers[REVISION] == current.headers[REVISION]
    assert unchanged.json() == current.json()
    clear = {"base_revision": current.headers[REVISION], "messages": []}
    assert web.put(save, headers=expected, json=clear).status_code == 200
    assert web.put(save, headers=expected, json=clear).status_code == 409
    assert client.get(path, headers=android).json()["messages"] == []
