"""Real entrypoint capability only if startup registered the actual route.

Run the same tests once with the opt-in absent and once set to 1 in an
isolated test environment. No public server or provider connection.
"""
import os

from app import main

FLAG="FENVER_EXPERIMENTAL_REGENERATION_STREAM"
HEADER="X-Fenver-Regeneration-Stream"


def test_registered_capability_is_owner_only_and_startup_bound(client,enforced,monkeypatch):
    enabled=os.getenv(FLAG)=="1"
    owner=enforced("能力甲")
    other=enforced("能力乙")
    uid=client.get("/v1/auth/me",headers=owner).json()["user_id"]
    created=client.post("/v1/sessions",headers=owner)
    sid=created.json()["session_id"]
    assert HEADER not in created.headers
    assert HEADER not in client.get("/v1/sessions",headers=owner).headers
    assert HEADER not in client.get(f"/v1/sessions/{sid}",headers=other).headers
    assert HEADER not in client.get(f"/v1/sessions/{sid}").headers
    expected="plain-text-v1" if enabled else None
    snapshot=client.get(f"/v1/sessions/{sid}",headers=owner)
    assert snapshot.headers.get(HEADER)==expected
    assert snapshot.headers.get("X-Fenver-History-Revision")
    assert "regeneration_stream" not in snapshot.json()
    # Env mutation after startup cannot falsely advertise a different route.
    monkeypatch.setenv(FLAG,"0" if enabled else "1")
    assert client.get(f"/v1/sessions/{sid}",headers=owner).headers.get(HEADER)==expected
    path=f"/v1/sessions/{sid}/regeneration/plain-text-v1/stream"
    invalid=client.post(path,json={},headers={**owner,"X-Fenver-Expected-Owner":uid})
    assert invalid.status_code==(422 if enabled else 404)
