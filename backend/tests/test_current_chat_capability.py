"""Startup capability is explicitly opt-in and owner-only."""
import os
FLAG="FENVER_EXPERIMENTAL_CURRENT_CHAT_TEXT_STREAM"
HEADER="X-Fenver-Current-Chat-Text-Stream"

def test_current_capability(client,enforced,monkeypatch):
    on=os.getenv(FLAG)=="1"
    owner,other=enforced("current owner"),enforced("current other")
    uid=client.get("/v1/auth/me",headers=owner).json()["user_id"]
    created=client.post("/v1/sessions",headers=owner)
    path=f'/v1/sessions/{created.json()["session_id"]}'
    for result in (created,client.get("/v1/sessions",headers=owner),client.get(path,headers=other),client.get(path)):
        assert HEADER not in result.headers
    snapshot=client.get(path,headers=owner)
    assert snapshot.headers.get(HEADER)==("current-chat-text-sse-v1" if on else None)
    revision=snapshot.headers["X-Fenver-History-Revision"]
    headers={**owner,"X-Fenver-Expected-Owner":uid}
    for version in ("current-chat-text-sse-v1","current-chat-edit-text-sse-v1"):
        route=path+"/regeneration/"+version+"/eligibility"
        response=client.get(route,headers=headers,params={"base_revision":revision})
        assert response.status_code==(200 if on else 404)
        if on:
            assert response.json()=={"version":version,"eligible":False,"base_revision":revision,"context_policy":"current-transcript-no-tools-no-memory"}
    monkeypatch.setenv(FLAG,"0" if on else "1")
    assert client.get(path,headers=owner).headers.get(HEADER)==("current-chat-text-sse-v1" if on else None)
