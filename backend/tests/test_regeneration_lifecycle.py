"""Synthetic lifecycle: no model, no live endpoint, real store persistence."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest

from app.session.regeneration import RegenerationConflict
from app.session.regeneration_claim import (
    FIELD, claim_regeneration, dispatch_regeneration, settle_regeneration,
)
from app.session.session_store import SessionStore


def uuid():
    return str(uuid4())


@pytest.fixture
def state(tmp_path):
    store = SessionStore(str(tmp_path / "sessions.json"))
    sid = store.create("fake", "alice")["session_id"]
    ref = store.add_chat_user_message(sid, "alice", "synthetic", source_provider_id="fake")
    return store, sid, ref


def prepare(store, sid, ref):
    identity = dict(principal_id="alice", session_id=sid, operation_id=uuid(), context_digest="a"*64)
    claim = dict(identity, user_message_ref=ref, operation="regenerate",
                 base_revision=store.history_revision(sid, store.get(sid, "alice")))
    dispatch = dict(identity, run_id=uuid(), message_id=uuid())
    settle = dict(identity, run_id=dispatch["run_id"])
    assert claim_regeneration(store, **claim).acquired
    return claim, dispatch, settle


def test_same_dispatch_concurrent_only_one_winner_and_context_bound(state):
    store, sid, ref = state
    claim, dispatch, settle = prepare(store,sid,ref)
    with pytest.raises(RegenerationConflict):
        dispatch_regeneration(store, **dict(dispatch, context_digest="b"*64))
    with pytest.raises(RegenerationConflict):
        claim_regeneration(store, **dict(claim, context_digest="b"*64))
    barrier = Barrier(6)
    def go(_):
        barrier.wait(timeout=5)
        return dispatch_regeneration(store, **dispatch)
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(go, range(6)))
    assert sum(r.acquired for r in results) == 1
    assert all(r.status=="dispatched" for r in results)
    restarted = SessionStore(store.path)
    assert not dispatch_regeneration(restarted, **dispatch).acquired
    with pytest.raises(RegenerationConflict):
        dispatch_regeneration(restarted, **dict(dispatch, run_id=uuid()))
    assert not claim_regeneration(restarted, **claim).acquired


def test_terminal_answer_and_receipt_are_atomic_replay_does_not_add_row(state):
    store, sid, ref = state
    claim, dispatch, settle = prepare(store,sid,ref)
    assert dispatch_regeneration(store, **dispatch).acquired
    assert store.publish_task_result(sid,"alice","task","notice")[0]=="published"
    assert store.publish_automation_notice(sid,"alice","plan","event","event notice")[0]=="published"
    terminal = settle_regeneration(store, **settle,status="completed",content="synthetic response")
    assert terminal.acquired and terminal.answer_ref
    restarted=SessionStore(store.path)
    rows=restarted.get(sid,"alice")["messages"]
    assert [m["content"] for m in rows]==["synthetic","notice","event notice","synthetic response"]
    assert [m["role"] for m in rows].count("user")==1
    assert rows[-1]["message_ref"]==terminal.answer_ref
    assert rows[-1]["message_id"]==dispatch["message_id"]
    retry=settle_regeneration(restarted,**settle,status="completed",content="synthetic response")
    assert not retry.acquired and retry.answer_ref==terminal.answer_ref
    assert not dispatch_regeneration(restarted,**dispatch).acquired
    assert not claim_regeneration(restarted,**claim).acquired
    with pytest.raises(RegenerationConflict):
        settle_regeneration(restarted,**settle,status="completed",content="different")
    assert restarted.get(sid,"alice")["messages"]==rows


def test_many_settlements_exactly_one_appends(state):
    store,sid,ref=state
    _,dispatch,settle=prepare(store,sid,ref)
    dispatch_regeneration(store,**dispatch)
    barrier=Barrier(8)
    def go(_):
        barrier.wait(timeout=5)
        return settle_regeneration(store,**settle,status="completed",content="synthetic")
    with ThreadPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(go,range(8)))
    assert sum(r.acquired for r in results)==1
    assert len({r.answer_ref for r in results})==1
    assert len(SessionStore(store.path).get(sid,"alice")["messages"])==2


def test_failed_atomic_flush_rolls_back_both_answer_and_receipt(state,monkeypatch):
    store,sid,ref=state
    _,dispatch,settle=prepare(store,sid,ref)
    dispatch_regeneration(store,**dispatch)
    before=store.get(sid,"alice")
    original=store._flush
    def fail():
        raise OSError("synthetic before replace")
    monkeypatch.setattr(store,"_flush",fail)
    with pytest.raises(OSError):
        settle_regeneration(store,**settle,status="completed",content="answer")
    assert store.get(sid,"alice")==before
    assert SessionStore(store.path).get(sid,"alice")==before
    monkeypatch.setattr(store,"_flush",original)
    assert store.publish_task_result(sid,"alice","task","notice")[0]=="published"
    saved=SessionStore(store.path).get(sid,"alice")
    assert saved[FIELD]==before[FIELD]
    assert [r["content"] for r in saved["messages"]]==["synthetic","notice"]
    assert settle_regeneration(store,**settle,status="completed",content="answer").acquired


def test_mutation_stale_answer_rejected_unknown_blocks_new_op(state):
    store,sid,ref=state
    _,dispatch,settle=prepare(store,sid,ref)
    dispatch_regeneration(store,**dispatch)
    second=store.add_chat_user_message(sid,"alice","synthetic",source_provider_id="fake")
    with pytest.raises(RegenerationConflict):
        settle_regeneration(store,**settle,status="completed",content="stale")
    assert settle_regeneration(store,**settle,status="unknown").acquired
    restarted=SessionStore(store.path)
    assert not dispatch_regeneration(restarted,**dispatch).acquired
    current=restarted.get(sid,"alice")
    with pytest.raises(RegenerationConflict):
        claim_regeneration(restarted,principal_id="alice",session_id=sid,context_digest="a"*64,
                           operation_id=uuid(),operation="regenerate",user_message_ref=second,
                           base_revision=restarted.history_revision(sid,current))
    assert [r["content"] for r in current["messages"]]==["synthetic","synthetic"]


@pytest.mark.parametrize("status,content", [("failed",None),("cancelled","partial")])
def test_terminal_releases_but_persists_old_receipt(state,status,content):
    store,sid,ref=state
    claim,dispatch,settle=prepare(store,sid,ref)
    dispatch_regeneration(store,**dispatch)
    terminal=settle_regeneration(store,**settle,status=status,content=content)
    assert terminal.acquired
    assert bool(terminal.answer_ref)==bool(content)
    assert not claim_regeneration(store,**claim).acquired
    second=store.add_chat_user_message(sid,"alice","synthetic",source_provider_id="fake")
    newclaim,newdispatch,_=prepare(store,sid,second)
    with pytest.raises(RegenerationConflict):
        dispatch_regeneration(store,**dict(newdispatch,run_id=dispatch["run_id"]))
    with pytest.raises(RegenerationConflict):
        dispatch_regeneration(store,**dict(newdispatch,message_id=dispatch["message_id"]))
    assert dispatch_regeneration(store,**newdispatch).acquired
    assert not claim_regeneration(store,**claim).acquired


def test_cancel_before_dispatch_and_cross_owner_cannot_forge_completion(state):
    store,sid,ref=state
    _,dispatch,settle=prepare(store,sid,ref)
    with pytest.raises(RegenerationConflict):
        settle_regeneration(store,**settle,status="cancelled")
    with pytest.raises(RegenerationConflict):
        dispatch_regeneration(store,**dict(dispatch,principal_id="bob"))
    dispatch_regeneration(store,**dispatch)
    with pytest.raises(RegenerationConflict):
        settle_regeneration(store,**dict(settle,principal_id="bob"),status="completed",content="forged")
    with pytest.raises(RegenerationConflict):
        settle_regeneration(store,**dict(settle,run_id=uuid()),status="completed",content="forged")
    assert len(store.get(sid,"alice")["messages"])==1


def test_stale_before_dispatch_blocks_model_start(state):
    store,sid,ref=state
    _,dispatch,_=prepare(store,sid,ref)
    assert store.publish_task_result(sid,"alice","task","notice")[0]=="published"
    with pytest.raises(RegenerationConflict):
        dispatch_regeneration(store,**dispatch)
    assert list(store.get(sid,"alice")[FIELD].values())[0]["status"]=="reserved"
