"""Real producer and reader, synthetic admission and receipt store."""
import pytest

from app import main
from app.core import stream_runs
from app.core.authz import Principal
from .test_v025_stream_cancel_contract import (
    GatedStream, _chunk, _clean_runs, _frames, _session_rows, _usage_chunk,
    _usage_row, _wait_until, clean_usage, real_stream,
)


@pytest.mark.parametrize("mode", ["completed", "cancelled", "failed", "lost_ack", "unconfirmed"])
def test_reserved_stream(client, real_stream, clean_usage, mode):
    uid = "default_user"
    principal = Principal(uid, "synthetic", "admin")
    sid = client.post("/v1/sessions").json()["session_id"]
    ref = main.sessions_store.add_chat_user_message(
        sid, uid, "question", source_provider_id="fake-model")
    prepared = main._prepare_chat(main.ChatRequest(
        provider="fake-model", session_id=sid,
        messages=[{"role": "user", "content": "question"}]), principal)
    chunks = [_chunk("part"), _usage_chunk()]
    if mode == "cancelled":
        chunks = GatedStream(chunks)
    elif mode == "failed":
        def broken():
            raise RuntimeError("synthetic")
            yield
        chunks = broken()
    upstream = real_stream([chunks])
    receipts = []
    pending = {ref}

    def claim(run, actor, key, inputs):
        if (actor != principal or run.session_id != sid or inputs != prepared
                or key not in pending):
            return False
        pending.remove(key)
        return True

    def settle(**data):
        receipts.append(data)
        if mode == "unconfirmed":
            return None
        if data["status"] != "failed":
            saved = main.sessions_store.add_chat_assistant_message(
                sid, uid, data["full_text"], data["run"].message_id,
                user_message_ref=data["user_message_ref"])
            if mode == "lost_ack":
                raise TimeoutError()
            return saved
        return True

    def launch(run, inputs=prepared):
        return main.launch_reserved_regeneration(
            run, principal, inputs, None, [], user_message_ref=ref,
            claim=claim, settle=settle)

    run = stream_runs.create_run(uid, sid)
    with pytest.raises(ValueError):
        launch(run, (*prepared[:3], 999))
    assert run.finished and run.status == "failed"
    run = stream_runs.create_run(uid, sid)
    with pytest.raises(ValueError):
        launch(stream_runs.create_run("other", sid))
    assert not upstream.calls
    worker = launch(run)
    with pytest.raises(ValueError):
        launch(run)
    if mode == "cancelled":
        assert _wait_until(lambda: chunks._pulled == 2)
        assert client.post(f"/v1/chat/stream/{run.run_id}/cancel").status_code == 200
    worker.join(5)
    assert not worker.is_alive()
    with pytest.raises(ValueError):
        launch(stream_runs.create_run(uid, sid))
    assert len(receipts) == 1
    assert receipts[0]["user_message_ref"] == ref
    assert receipts[0]["status"] == (mode if mode in ("failed", "cancelled") else "completed")
    assert run.events[0]["payload"]["user_message_ref"] == ref
    for _ in range(2):
        res = client.post("/v1/chat/stream", json={"messages": []},
                          headers={"Last-Event-ID": f"{run.run_id}:1"})
        assert res.status_code == 200
        frames = [data for _, data in _frames(res.text)]
        if mode in ("completed", "cancelled"):
            assert frames[-1]["type"] == "done"
            assert frames[-1]["status"] == run.status == mode
            assert frames[-1]["full_text"] == "part"
            assert any(f["type"] == "content" for f in frames)
        else:
            assert run.status == "failed"
            assert frames[-1]["type"] == "error"
            assert frames[-1]["retryable"] is False
            assert all(f["type"] != "done" for f in frames)
            if mode != "failed":
                assert frames[-1]["status"] == "unknown"
    assert len(upstream.calls) == 1
    assert _usage_row(uid)["calls"] == 1
    rows = _session_rows(client, sid)
    expected = [] if mode in ("failed", "unconfirmed") else ["assistant"]
    assert [row["role"] for row in rows] == ["user", *expected]
    if expected:
        assert rows[-1]["content"] == "part"
