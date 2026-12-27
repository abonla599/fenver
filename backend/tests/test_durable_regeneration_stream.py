"""Actual app/main producer + real SessionStore reservation and settlement.

Uses the same synthetic provider fixtures as ordinary stream tests.
"""
import pytest

from app import main
from app.core import stream_runs
from app.core.authz import Principal
from app.session.regeneration_claim import observe_regeneration
from app.session.regeneration_ingress import RegenerateRequest, TextBinding, _context
from app.session.regeneration_stream_binding import stream_callbacks
from app.session.session_store import SessionStore
from .test_v025_stream_cancel_contract import (
    GatedStream, _chunk, _frames, _session_rows, _usage_chunk,
    _usage_row, _wait_until, clean_usage, real_stream,
)
from uuid import uuid4


@pytest.mark.parametrize("mode", ["completed", "cancelled", "failed", "stale"])
def test_real_producer_with_durable_receipt(client, real_stream, clean_usage, mode):
    uid = "default_user"
    principal = Principal(uid, "synthetic", "admin")
    sid = client.post("/v1/sessions").json()["session_id"]
    ref = main.sessions_store.add_chat_user_message(sid,uid,"question",source_provider_id="fake-model")
    revision = client.get(f"/v1/sessions/{sid}").headers["X-Fenver-History-Revision"]
    body = RegenerateRequest(operation_id=str(uuid4()),user_message_ref=ref,base_revision=revision)
    context = _context(main.sessions_store,uid,sid,body)
    prepared = main._prepare_chat(main.ChatRequest(provider="fake-model",session_id=sid,
        messages=[{"role": role, "content": text} for role,text in context.messages]),principal)
    binding=TextBinding(prepared[0]["id"],prepared[0]["model"],"synthetic-policy-revision")
    claim,settle=stream_callbacks(main.sessions_store,body=body,context=context,
                                  binding=binding,prepared=prepared)
    chunks=[_chunk("part"),_usage_chunk()]
    if mode == "cancelled":
        chunks=GatedStream(chunks)
    if mode == "failed":
        def broken():
            raise RuntimeError("synthetic provider failure")
            yield
        chunks=broken()
    if mode == "stale":
        def drift():
            yield _chunk("part")
            main.sessions_store.add_chat_user_message(sid,uid,"new question",source_provider_id="fake-model")
            yield _usage_chunk()
        chunks=drift()
    upstream=real_stream([chunks])
    def launch(run):
        return main.launch_reserved_regeneration(run,principal,prepared,None,[],
                    user_message_ref=ref,claim=claim,settle=settle)
    run=stream_runs.create_run(uid,sid)
    worker=launch(run)
    if mode=="cancelled":
        assert _wait_until(lambda: chunks._pulled==2)
        assert client.post(f"/v1/chat/stream/{run.run_id}/cancel").status_code==200
    worker.join(5)
    assert not worker.is_alive()
    refreshed=SessionStore(main.sessions_store.path)
    receipt=observe_regeneration(refreshed,principal_id=uid,session_id=sid,operation_id=body.operation_id,
                                 base_revision=revision,user_message_ref=ref)
    assert receipt.run_id==run.run_id
    if mode in ("completed","cancelled"):
        assert receipt.status==mode and receipt.answer_ref
        assert [r["role"] for r in _session_rows(client,sid)]==["user","assistant"]
        assert refreshed.get(sid,uid)["messages"][-1]["message_ref"]==receipt.answer_ref
    else:
        assert receipt.status=="unknown" and receipt.answer_ref is None
        assert all(r["role"]=="user" for r in _session_rows(client,sid))
    with pytest.raises(ValueError):
        launch(stream_runs.create_run(uid,sid))
    for _ in range(2):
        response=client.post("/v1/chat/stream",json={"messages":[]},
                             headers={"Last-Event-ID":f"{run.run_id}:1"})
        frames=[data for _,data in _frames(response.text)]
        if mode in ("completed","cancelled"):
            assert frames[-1]["type"]=="done" and frames[-1]["status"]==mode
        else:
            assert frames[-1]["type"]=="error" and frames[-1]["status"]=="unknown"
            assert frames[-1]["retryable"] is False
            assert all(f["type"]!="done" for f in frames)
    assert len(upstream.calls)==1 and _usage_row(uid)["calls"]==1
