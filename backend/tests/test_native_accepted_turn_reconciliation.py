"""Fresh attachments and cancellations must not rewrite a server-owned turn."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
CHAT = (UI / "ChatUi.kt").read_text()
STREAM = CHAT.split("fun streamInto(", 1)[1].split("suspend fun applyHistoryMutation(", 1)[0]


def test_fresh_user_with_attachment_only_remains_last_real_user_dto():
    assert "appendAttachmentOnlyAcceptedUser" in STREAM
    assert "localUserRowId" in STREAM.split("appendAttachmentOnlyAcceptedUser", 1)[0]
    assert (UI / "AcceptedTurnReconciliation.kt").exists()


def test_modern_and_legacy_fresh_turns_never_reach_legacy_whole_history_put():
    modern = STREAM.split("} else if (localUserRowId != null && (acceptedReceipt.sawUserReceipt", 1)[1]
    assert "acceptedTurn = proof" in modern
    assert "acceptedReceipt.proof(" in modern
    fallback = STREAM.split("} else if (localUserRowId != null) {", 1)[1].split("} else if (persist(messages, settledScope)", 1)[0]
    assert "refreshMessageMetadata" in fallback and "persist(" not in fallback
    assert STREAM.index("if (!needHistory && mine())") < STREAM.index("acceptedTurn = proof")
    # Only intentionally edited/regenerated history keeps the old write path;
    # explicit mutation is distinct from a new fresh user submission.
    edit = CHAT.split("suspend fun applyHistoryMutation(", 1)[1].split("fun stopNow()", 1)[0]
    assert "persist(next, runScope)" in edit
    assert "localUserRowId" not in edit


def test_received_user_ref_not_bound_to_a_different_local_row():
    modern = STREAM.split("} else if (localUserRowId != null && (acceptedReceipt.sawUserReceipt", 1)[1].split("} else if (canonicalTextAppend", 1)[0]
    assert "acceptedReceipt.conflicted" in modern
    assert "metadataRefreshBlocked = true" in modern
    assert "mine() && settledScope.current() && !historyWritesBlocked()" in modern
    refresh = CHAT.split("suspend fun refreshMessageMetadata(", 1)[1].split("// Background task results", 1)[0]
    branch = refresh.split("if (acceptedTurn != null) {", 1)[1].split("when (val projection", 1)[0]
    assert "reconcileCanonicalAcceptedTurn(snapshot, messages, detail.messages" in branch
    assert "metadataRefreshBlocked = true" in branch
    assert "detail.session_id != sid" in refresh and "requestScope.current()" in refresh


import json
import pytest


@pytest.mark.parametrize("status,text", [("completed", "answer"), ("cancelled", "partial"), ("cancelled", "")])
def test_real_attachment_only_stream_admission_and_cancelled_canonical_history(
        client, monkeypatch, tmp_path, status, text):
    """Actual ASGI upload/SSE/GET, with only provider output synthetic."""
    from app import main
    from app.core import streaming, stream_events
    from app.session.session_store import SessionStore
    from app.core.streaming import StreamCancelled

    store = SessionStore(str(tmp_path / "sessions.json"))
    monkeypatch.setattr(main, "sessions_store", store)
    sid = client.post("/v1/sessions").json()["session_id"]
    owner = store._sessions[sid]["owner"]
    assert store.add_message(sid, owner, "assistant", "previous", "previous-id")
    upload = client.post("/v1/uploads", files={"file": ("fixture.txt", b"synthetic attachment bytes", "text/plain")})
    assert upload.status_code == 200
    record = upload.json()
    captured = []

    def fake_events(model, messages, **kw):
        captured.append(messages[-1])
        assert messages[-1]["role"] == "user"
        # These true rows arrive after the stream's user admission but before
        # the final assistant record (as if another device/task finished).
        assert store.add_chat_user_message(sid, owner, "other device", source_provider_id="model")
        assert store.publish_task_result(sid, owner, "async-task", "task result")[0] == "published"
        if text:
            yield stream_events.content_frame(text)
        if status == "cancelled":
            raise StreamCancelled()

    monkeypatch.setattr(streaming, "stream_chat_events", fake_events)
    response = client.post("/v1/chat/stream", json={
        "provider": "fake-model", "session_id": sid, "attachments": [record["id"]],
        "messages": [{"role": "assistant", "content": "previous"}, {"role": "user", "content": ""}],
    })
    assert response.status_code == 200, response.text
    frames = [json.loads(line[5:].strip()) for line in response.text.splitlines() if line.startswith("data:")]
    start, done = frames[0], frames[-1]
    assert start["type"] == "start" and done["type"] == "done" and done["status"] == status
    assert "fixture.txt" in json.dumps(captured[-1], ensure_ascii=False)
    assert "synthetic attachment bytes" in json.dumps(captured[-1], ensure_ascii=False)
    assert start["message_id"] == done["message_id"]
    history = client.get(f"/v1/sessions/{sid}").json()["messages"]
    assert history[1]["role"] == "user" and history[1]["content"] == "[附件] fixture.txt"
    assert history[1]["message_ref"] == start["user_message_ref"]
    assert history[2]["content"] == "other device" and history[3]["task_result_id"] == "async-task"
    same_turn = [m for m in history if m.get("message_id") == done["message_id"]]
    if text or status == "completed":
        assert len(same_turn) == 1 and same_turn[0]["role"] == "assistant" and same_turn[0]["content"] == text
    else:
        assert same_turn == []
