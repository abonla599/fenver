"""Actual owner-only capability, independently bound at startup."""
import os

FLAG="FENVER_EXPERIMENTAL_USER_EDIT_STREAM"
HEADER="X-Fenver-User-Edit-Stream"


def test_user_edit_header_only_when_registered_and_owner(client,enforced,monkeypatch):
    on=os.getenv(FLAG)=="1"
    owner,other=enforced("编辑声明甲"),enforced("编辑声明乙")
    uid=client.get("/v1/auth/me",headers=owner).json()["user_id"]
    created=client.post("/v1/sessions",headers=owner)
    sid=created.json()["session_id"]; path=f"/v1/sessions/{sid}"
    for result in (created,client.get("/v1/sessions",headers=owner),client.get(path,headers=other),client.get(path)):
        assert HEADER not in result.headers
    snapshot=client.get(path,headers=owner)
    assert snapshot.headers.get(HEADER)==("plain-text-edit-sse-v1" if on else None)
    revision=snapshot.headers["X-Fenver-History-Revision"]
    headers={**owner,"X-Fenver-Expected-Owner":uid}
    eligibility=path+"/regeneration/plain-text-edit-sse-v1/eligibility"
    response=client.get(eligibility,headers=headers,params={"base_revision":revision})
    assert response.status_code==(200 if on else 404)
    if on:
        assert response.json()=={"version":"plain-text-edit-sse-v1","eligible":False,"base_revision":revision}
    monkeypatch.setenv(FLAG,"0" if on else "1")
    assert client.get(path,headers=owner).headers.get(HEADER)==("plain-text-edit-sse-v1" if on else None)
    assert client.get(eligibility,headers=headers,params={"base_revision":revision}).status_code==(200 if on else 404)
