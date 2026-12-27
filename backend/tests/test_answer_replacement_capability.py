"""Actual startup binding; run once with both preview switches off and on."""
import os

FLAG="FENVER_EXPERIMENTAL_ANSWER_REPLACEMENT_STREAM"
V1_FLAG="FENVER_EXPERIMENTAL_REGENERATION_STREAM"
HEADER="X-Fenver-Answer-Replacement-Stream"
V1_HEADER="X-Fenver-Regeneration-Stream"


def test_replacement_capability_header_only_for_startup_registered_owner_route(client,enforced,monkeypatch):
    enabled=os.getenv(FLAG)=="1"
    v1_enabled=os.getenv(V1_FLAG)=="1"
    owner=enforced("回答能力甲"); other=enforced("回答能力乙")
    uid=client.get("/v1/auth/me",headers=owner).json()["user_id"]
    created=client.post("/v1/sessions",headers=owner)
    sid=created.json()["session_id"]
    path=f"/v1/sessions/{sid}"
    for result in (created,client.get("/v1/sessions",headers=owner),client.get(path,headers=other),client.get(path)):
        assert HEADER not in result.headers and V1_HEADER not in result.headers
    snapshot=client.get(path,headers=owner)
    assert snapshot.headers.get(HEADER)==("plain-text-sse-v2" if enabled else None)
    assert snapshot.headers.get(V1_HEADER)==("plain-text-v1" if v1_enabled else None)
    revision=snapshot.headers["X-Fenver-History-Revision"]
    assert set(snapshot.json())=={"created_at","messages","model","session_id","title"}
    headers={**owner,"X-Fenver-Expected-Owner":uid}
    eligibility=path+"/regeneration/plain-text-sse-v2/eligibility"
    response=client.get(eligibility,headers=headers,params={"base_revision":revision})
    assert response.status_code==(200 if enabled else 404)
    if enabled:
        assert response.json()=={"version":"plain-text-sse-v2","eligible":False,"base_revision":revision}
    # Runtime env mutation cannot advertise/register a different startup route.
    monkeypatch.setenv(FLAG,"0" if enabled else "1")
    monkeypatch.setenv(V1_FLAG,"0" if v1_enabled else "1")
    assert client.get(path,headers=owner).headers.get(HEADER)==("plain-text-sse-v2" if enabled else None)
    assert client.get(path,headers=owner).headers.get(V1_HEADER)==("plain-text-v1" if v1_enabled else None)
    assert client.get(eligibility,headers=headers,params={"base_revision":revision}).status_code==(200 if enabled else 404)
