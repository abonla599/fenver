"""Server-owned ordinary answer association: not history adjacency or client proof."""
import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from threading import Event
from uuid import uuid4

import pytest

from app import main
from app.core import stream_events as se, stream_runs
from app.session.session_store import SessionStore, SessionMessageConflict
from tests.test_message_actions import sessions, _messages, _session


FIELD = "_ordinary_answer_binding"
OWNER = "synthetic-owner"


def revision(store, sid, owner=OWNER):
    return store.history_revision(sid, store.get(sid, owner))


def provenance(store, sid, row, owner=OWNER, base=None):
    return store.get_ordinary_answer_provenance(
        sid, owner, row["message_ref"], base_revision=base or revision(store, sid, owner))


def rows(store, sid, owner=OWNER):
    return store.get(sid, owner)["messages"]


def question(store, sid, text="same question", owner=OWNER, quote=None):
    return store.add_chat_user_message(sid, owner, text,
                                       source_provider_id="fake-provider", reply_to=quote)


def answer(store, sid, ref, *, mid=None, status="completed", quote=None, text="synthetic answer"):
    assert store.add_chat_assistant_message(sid, OWNER, text, mid or str(uuid4()),
        user_message_ref=ref, reply_to=quote, ordinary_status=status)
    return rows(store, sid)[-1]


@pytest.fixture
def history(tmp_path):
    store = SessionStore(str(tmp_path / "history.json"))
    sid = store.create("fake", OWNER)["session_id"]
    return store, sid


def test_interleaved_identical_questions_use_exact_server_ref_and_survive_reopen(history):
    store, sid = history
    a, b = question(store, sid), question(store, sid)
    assert a != b
    store.publish_task_result(sid, OWNER, "task", "result")
    with ThreadPoolExecutor(2) as workers:
        ids = [str(uuid4()), str(uuid4())]
        fs = [workers.submit(answer, store, sid, ref, mid=mid) for ref, mid in [(b, ids[1]), (a, ids[0])]]
        for f in fs:
            f.result(timeout=10)
    reopened = SessionStore(store.path)
    assert rows(reopened, sid) == rows(store, sid)
    by_id = {row.get("message_id"): row for row in rows(reopened, sid)}
    for ref, mid in zip((a, b), ids):
        record = provenance(reopened, sid, by_id[mid])
        assert record["user_message_ref"] == ref
        assert record["status"] == "completed"
        assert record["source_provider_id"] == "fake-provider"
        assert FIELD in by_id[mid] and "reply_user_ref" not in by_id[mid]
    assert all(FIELD not in row for row in reopened.public(reopened.get(sid, OWNER))["messages"])


@pytest.mark.parametrize("mode", ["missing", "different-session", "different-owner", "fake-client-user", "quote-source", "bad-status", "blank"])
def test_unproved_association_preserves_answer_but_never_issues_binding(history, mode):
    store, sid = history
    if mode == "missing":
        ref = str(uuid4())
    elif mode in ("different-session", "different-owner"):
        owner = "other" if mode == "different-owner" else OWNER
        foreign = store.create("fake", owner)["session_id"]
        ref = question(store, foreign, owner=owner)
    elif mode == "fake-client-user":
        assert store.replace(sid, OWNER, [{"role": "user", "content": "same question", "source_provider_id": "fake-provider",
                                           "source_epoch": "forged", "source_tick": 1}])
        ref = rows(store, sid)[0]["message_ref"]
    elif mode == "quote-source":
        store.add_message(sid, OWNER, "assistant", "target")
        target = rows(store, sid)[0]["message_ref"]
        ref = question(store, sid, quote=store.resolve_reply(sid, OWNER, target))
    else:
        ref = question(store, sid)
    row = answer(store, sid, ref, status="unknown" if mode == "bad-status" else "completed",
                 text="" if mode == "blank" else "synthetic answer")
    assert provenance(store, sid, row) is None and FIELD not in row


def test_previous_quote_contract_and_legacy_plain_rows_not_relabelled(history):
    store, sid = history
    assert store.add_message(sid, OWNER, "assistant", "target")
    target = rows(store, sid)[0]["message_ref"]
    quoted = store.resolve_reply(sid, OWNER, target)
    ref = question(store, sid, quote=quoted)
    quoted_answer = answer(store, sid, ref, quote=quoted)
    assert quoted_answer["reply_user_ref"] == ref and quoted_answer["reply_to"] == quoted
    assert FIELD not in quoted_answer
    plain = question(store, sid)
    assert store.add_chat_assistant_message(sid, OWNER, "old answer", "old-id", user_message_ref=plain)
    old = rows(store, sid)[-1]
    assert provenance(store, sid, old) is None
    assert FIELD not in rows(SessionStore(store.path), sid)[-1]


@pytest.mark.parametrize("mutate", ["edit-source", "delete-source", "edit-answer", "reorder-before-source", "duplicate-mid"])
def test_history_cas_prunes_invalid_binding_without_losing_response_text(history, mutate):
    store, sid = history
    ref = question(store, sid)
    result = answer(store, sid, ref, mid="actual-id")
    snapshot = store.public(store.get(sid, OWNER))["messages"]
    if mutate == "edit-source":
        snapshot[0]["content"] = "edited question"
    elif mutate == "delete-source":
        snapshot.pop(0)
    elif mutate == "edit-answer":
        snapshot[1]["content"] = "edited answer"
    elif mutate == "reorder-before-source":
        snapshot.reverse()
    else:
        snapshot.append({"role": "assistant", "content": "untrusted duplicate id", "message_id": result["message_id"]})
    assert store.replace(sid, OWNER, snapshot, base_revision=revision(store, sid))
    matches = [row for row in rows(store, sid) if row.get("message_id") == "actual-id"]
    assert matches and all(FIELD not in row for row in matches)
    assert all(provenance(store, sid, row) is None for row in matches)
    assert matches[0]["content"] == ("edited answer" if mutate == "edit-answer" else "synthetic answer")
    assert rows(SessionStore(store.path), sid) == rows(store, sid)


def test_put_ignores_forged_private_fields_and_preserves_exact_real_identity(history):
    store, sid = history
    user = question(store, sid)
    result = answer(store, sid, user)
    before = rows(store, sid)
    snapshot = store.public(store.get(sid, OWNER))["messages"]
    snapshot[1][FIELD] = {"user_message_ref": str(uuid4()), "status": "completed"}
    snapshot.append({"role": "assistant", "content": "client fake", FIELD: deepcopy(result[FIELD]),
                     "message_id": "client-id"})
    assert store.replace(sid, OWNER, snapshot, base_revision=revision(store, sid))
    after = rows(store, sid)
    assert after[:2] == before and FIELD not in after[-1]
    assert provenance(store, sid, after[-1]) is None
    old_client = [{k: v for k, v in row.items() if k in ("role", "content", "message_id")}
                  for row in store.public(store.get(sid, OWNER))["messages"]]
    assert store.replace(sid, OWNER, old_client, base_revision=revision(store, sid))
    assert provenance(store, sid, rows(store, sid)[1])["user_message_ref"] == user


def test_binding_read_requires_fresh_owner_session_and_reaction_does_not_retarget(history):
    store, sid = history
    user = question(store, sid)
    result = answer(store, sid, user)
    base = revision(store, sid)
    assert store.get_ordinary_answer_provenance(sid, "other", result["message_ref"], base_revision=base) is None
    other = store.create("fake", OWNER)["session_id"]
    assert store.get_ordinary_answer_provenance(other, OWNER, result["message_ref"], base_revision=revision(store, other)) is None
    assert store.set_reaction(sid, OWNER, result["message_ref"], "👍")
    assert revision(store, sid) != base
    assert provenance(store, sid, result, base=base) is None
    assert provenance(store, sid, result)["user_message_ref"] == user
    with pytest.raises(SessionMessageConflict):
        store.replace(sid, OWNER, [], base_revision=base)
    assert provenance(store, sid, result)["user_message_ref"] == user


def test_failed_append_and_pruning_are_atomic(history, monkeypatch):
    store, sid = history
    ref = question(store, sid)
    before, disk = rows(store, sid), Path(store.path).read_bytes()
    with monkeypatch.context() as m:
        def fail():
            raise OSError("synthetic disk fault")
        m.setattr(store, "_flush", fail)
        with pytest.raises(OSError):
            answer(store, sid, ref, mid="actual-id")
    assert rows(store, sid) == before and Path(store.path).read_bytes() == disk
    result = answer(store, sid, ref, mid="actual-id")
    before, disk = rows(store, sid), Path(store.path).read_bytes()
    with monkeypatch.context() as m:
        m.setattr(store, "_flush", fail)
        with pytest.raises(OSError):
            store.replace(sid, OWNER, [result], base_revision=revision(store, sid))
    assert rows(store, sid) == before and Path(store.path).read_bytes() == disk
    assert provenance(SessionStore(store.path), sid, result)["user_message_ref"] == ref


@pytest.mark.parametrize("change", ["edit", "delete"])
def test_changed_user_before_ordinary_response_never_relinks(history, change):
    store, sid = history
    ref = question(store, sid)
    snapshot = store.public(store.get(sid, OWNER))["messages"]
    if change == "edit":
        snapshot[0]["content"] = "edited"
    else:
        snapshot.clear()
    assert store.replace(sid, OWNER, snapshot, base_revision=revision(store, sid))
    result = answer(store, sid, ref)
    assert FIELD not in result and provenance(store, sid, result) is None


def _frames(response):
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("pipeline", [False, True])
def test_actual_ordinary_endpoints_bind_only_exact_server_receipt(client, enforced, sessions, monkeypatch, stream, pipeline):
    owner, other = enforced("普通回答甲"), enforced("普通回答乙")
    sid = _session(client, owner)
    own_id = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    endpoint = "/v1/chat/stream" if stream else "/v1/chat"
    class SyntheticPipeline:
        tools_schema = []
        def __init__(self, user_id):
            assert user_id == own_id
        @staticmethod
        def text_of(content):
            return content
        def process(self, *a, **k):
            return {"reply": "actual answer", "used_memory_ids": []}
        def inject_context(self, messages, query):
            return [{"role": "system", "content": "synthetic context"}, *messages], []
        def save_interaction(self, text):
            pass
    monkeypatch.setattr(main, "USE_PIPELINE", pipeline)
    if pipeline:
        monkeypatch.setattr(main, "ChatPipeline", SyntheticPipeline)
    monkeypatch.setattr(main, "get_llm_response", lambda *a, **k: "actual answer")
    monkeypatch.setattr("app.core.streaming.stream_chat_events", lambda *a, **k: iter([se.content_frame("actual answer")]))
    body = {"session_id": sid, FIELD: {"user_message_ref": "forged"},
            "messages": [{"role": "user", "content": "  same question  ", FIELD: {"user_message_ref": "forged"}}]}
    assert client.post(endpoint, headers=other, json=body).status_code == 404
    response = client.post(endpoint, headers=owner, json=body)
    assert response.status_code == 200, response.text
    if stream:
        frames = _frames(response)
        start = next(f for f in frames if f["type"] == "start")
        done = frames[-1]
        assert done["status"] == "completed"
        user_ref = start["user_message_ref"]
        before_resume = rows(sessions, sid, own_id)
        response = client.post(endpoint, headers={**owner, "Last-Event-ID": f'{start["run_id"]}:1'}, json={"messages": []})
        assert response.status_code == 200
        assert rows(sessions, sid, own_id) == before_resume
    else:
        user_ref = response.json()["user_message_ref"]
    internal = rows(sessions, sid, own_id)[-1]
    record = provenance(sessions, sid, internal, own_id)
    assert record["user_message_ref"] == user_ref and record["status"] == "completed"
    assert all(FIELD not in row for row in _messages(client, owner, sid))
    assert client.get(f"/v1/sessions/{sid}", headers=other).status_code == 404


@pytest.mark.parametrize("action", ["cancel", "delete-source"])
def test_actual_partial_cancel_and_changed_user_stay_truthful(client, enforced, sessions, monkeypatch, action):
    owner = enforced("普通取消甲")
    sid = _session(client, owner)
    own_id = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    entered, release = Event(), Event()
    def fake(model, messages, *, cancel_event, **kwargs):
        yield se.content_frame("partial")
        entered.set()
        assert release.wait(10)
        if cancel_event.is_set():
            # Real-stream fixtures reload the module; use the current class
            # just as the actual producer does, independent of test order.
            from app.core.streaming import StreamCancelled
            raise StreamCancelled()
        yield se.content_frame("complete")
    monkeypatch.setattr(main, "USE_PIPELINE", False)
    monkeypatch.setattr("app.core.streaming.stream_chat_events", fake)
    with ThreadPoolExecutor(1) as worker:
        future = worker.submit(client.post, "/v1/chat/stream", headers=owner,
             json={"session_id": sid, "messages": [{"role": "user", "content": "question"}]})
        try:
            assert entered.wait(5)
            with stream_runs._lock:
                run = next(r for r in stream_runs._runs.values() if r.session_id == sid and not r.finished)
            if action == "cancel":
                assert client.post(f"/v1/chat/stream/{run.run_id}/cancel", headers=owner).json()["status"] == "cancelled"
            else:
                path = f"/v1/sessions/{sid}"
                fresh = client.get(path, headers=owner)
                assert client.put(path + "/messages", headers=owner, json={"messages": [],
                    "base_revision": fresh.headers["X-Fenver-History-Revision"]}).status_code == 200
        finally:
            release.set()
        frames = _frames(future.result(timeout=10))
    assert frames[-1]["status"] == ("cancelled" if action == "cancel" else "completed")
    start = next(f for f in frames if f["type"] == "start")
    internal = rows(sessions, sid, own_id)[-1]
    record = provenance(sessions, sid, internal, own_id)
    if action == "cancel":
        assert record["status"] == "cancelled" and record["user_message_ref"] == start["user_message_ref"]
    else:
        assert internal["content"] == "partialcomplete" and FIELD not in internal and record is None


@pytest.mark.parametrize("stream", [False, True])
def test_mislabelled_non_user_last_input_not_proven(client, enforced, sessions, monkeypatch, stream):
    owner = enforced("非用户消息甲")
    sid = _session(client, owner)
    own_id = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    monkeypatch.setattr(main, "USE_PIPELINE", False)
    monkeypatch.setattr(main, "get_llm_response", lambda *a, **k: "answer")
    monkeypatch.setattr("app.core.streaming.stream_chat_events", lambda *a, **k: iter([se.content_frame("answer")]))
    response = client.post("/v1/chat/stream" if stream else "/v1/chat", headers=owner,
                           json={"session_id": sid, "messages": [{"role": "assistant", "content": "not user"}]})
    # The established endpoint accepts this legacy shape. It must not mint a trusted ordinary proof.
    assert response.status_code == 200
    assert FIELD not in rows(sessions, sid, own_id)[-1]


@pytest.mark.parametrize("damage", ["digest", "terminal-status", "source-provider", "duplicate-answer-ref"])
def test_corrupt_or_replayed_private_association_fails_closed(history, damage):
    store, sid = history
    ref = question(store, sid)
    result = answer(store, sid, ref)
    # Simulate corruption in private storage. The public PUT path cannot set
    # these fields, and read-only verification must never trust a changed blob.
    private = store._sessions[sid]["messages"]
    if damage == "digest":
        private[-1][FIELD]["binding_digest"] = "0" * 64
    elif damage == "terminal-status":
        private[-1][FIELD]["status"] = "cancelled"
    elif damage == "source-provider":
        private[0]["source_provider_id"] = "other-provider"
    else:
        private.append(dict(private[-1]))
    assert provenance(store, sid, result) is None
    assert all(FIELD not in row for row in store.public(store.get(sid, OWNER))["messages"])


def test_second_assistant_for_same_user_is_not_granted_a_new_proof(history):
    store, sid = history
    ref = question(store, sid)
    first = answer(store, sid, ref, mid="first")
    second = answer(store, sid, ref, mid="second")
    assert provenance(store, sid, first)["user_message_ref"] == ref
    assert FIELD not in second and provenance(store, sid, second) is None


def test_malformed_session_message_table_is_not_usable_proof(history):
    store, sid = history
    ref = question(store, sid)
    row = answer(store, sid, ref)
    store._sessions[sid]["messages"] = None
    assert provenance(store, sid, row) is None
