import pytest
from fastapi.testclient import TestClient
from app import main
from app.core import streaming
from tests import conftest


@pytest.mark.parametrize("edit", [False, True])
def test_baseline(monkeypatch, edit):
    calls = []
    def fake(*args, **kwargs):
        calls.append(True)
        yield "synthetic"
    monkeypatch.setattr(main, "USE_PIPELINE", False)
    monkeypatch.setattr(streaming, "stream_chat_events", conftest.text_as_events(fake))
    client = TestClient(main.app)
    model = "deepseek-chat"
    sid = client.post("/v1/sessions", params={"model": model}).json()["session_id"]
    url = "/v1/sessions/" + sid
    def rows():
        return client.get(url).json()["messages"]
    payload = dict(model=model, session_id=sid, messages=[dict(role="user", content="first")])
    stream = "/v1/chat/stream"
    assert client.post(stream, json=payload).status_code == 200
    assert len(rows()) == 2
    if edit:
        payload["messages"][0]["content"] = "edited"
    assert client.put(url+"/messages", json={"messages": payload["messages"]}).status_code == 200
    kept = rows()
    assert len(kept) == 1
    response = client.post(stream, json=payload)
    cursor = next(s[4:] for s in response.text.splitlines() if s.startswith("id: "))
    after = rows()
    assert after[0] == kept[0]
    assert [r["role"] for r in after] == ["user", "user", "assistant"]
    assert after[0]["content"] == after[1]["content"]
    assert after[0]["message_ref"] != after[1]["message_ref"]
    assert client.post(stream, json=payload, headers={"Last-Event-ID": cursor}).status_code == 200
    assert rows() == after and len(calls) == 2
    print("edit", edit, "PUT U -> stream U/U/A distinct refs -> resume unchanged, calls", len(calls))
