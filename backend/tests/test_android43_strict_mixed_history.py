"""Strict-mode rollout boundary for actual Android 0.43 history wire projections."""
import json

import pytest

from app.session.session_router import HISTORY_POLICY_ENV
from app.session.session_store import SessionStore
from tests.test_legacy_history_policy import OWNER, POLICY, REVISION, build_client, check_no_write
from tests.test_message_actions import sessions  # noqa: F401 (pytest fixture)


def android43_messages(rows, *, include_refs=True):
    # v0.43.0 tag 8ba0305, SessionApi.replaceMessages: only these fields,
    # omitting null IDs/refs/model and empty trace. No base_revision.
    fields = ("role", "content", "message_id", "model")
    if include_refs:
        fields += ("message_ref",)
    return [
        {
            **{key: row[key] for key in fields if row.get(key) is not None},
            **({"trace": row["trace"]} if row.get("trace") else {}),
        }
        for row in rows
    ]


@pytest.mark.parametrize("include_refs", [False, True], ids=["post-stream", "reopened"])
def test_strict_gate_accepts_identified_reopen_but_rejects_unproved_post_stream(
    tmp_path, monkeypatch, include_refs
):
    monkeypatch.setenv(HISTORY_POLICY_ENV, "1")
    store = SessionStore(str(tmp_path / "sessions.json"))
    sid = store.create("fake", OWNER)["session_id"]
    ref = store.add_chat_user_message(sid, OWNER, "synthetic question", source_provider_id="fake")
    assert store.add_chat_assistant_message(
        sid, OWNER, "synthetic answer", "answer-id", user_message_ref=ref
    )
    with build_client(store) as old:
        snapshot = old.get(f"/v1/sessions/{sid}")
        assert snapshot.headers[POLICY] == "revision-required"
        rows = snapshot.json()["messages"]
        assert "created_at" in rows[0]
        assert android43_messages(rows, include_refs=include_refs) != rows
        # Reopened rows supply all stable refs; a ref-less first save without
        # a genuine ordinary binding and completed stream remains unproved.
        check_no_write(
            store, sid, old, {"messages": android43_messages(rows, include_refs=include_refs)},
            200 if include_refs else 409, monkeypatch,
        )
        check_no_write(store, sid, old, {"messages": rows}, 200, monkeypatch)


def test_one_old_android_delete_and_stale_prefix_are_indistinguishable(
    tmp_path, monkeypatch
):
    monkeypatch.setenv(HISTORY_POLICY_ENV, "1")
    store = SessionStore(str(tmp_path / "sessions.json"))
    sid = store.create("fake", OWNER)["session_id"]
    ref = store.add_chat_user_message(sid, OWNER, "synthetic question A", source_provider_id="fake")
    assert store.add_chat_assistant_message(
        sid, OWNER, "synthetic answer A", "answer-a", user_message_ref=ref
    )
    path = f"/v1/sessions/{sid}"
    with build_client(store) as old, build_client(store) as web:
        stale = old.get(path)
        authoritative = web.get(path)
        assert stale.headers[REVISION] == authoritative.headers[REVISION]
        stale_body = {"messages": android43_messages(stale.json()["messages"])}
        # Simulate a later canonical user message, e.g. the beginning of
        # another client's turn. The actual 0.43 onDelete user-row action
        # would remove just this one row via the same SessionApi PUT.
        assert store.add_chat_user_message(sid, OWNER, "synthetic question B", source_provider_id="fake")
        current = web.get(path)
        assert len(current.json()["messages"]) == 3
        assert stale.headers[REVISION] != current.headers[REVISION]
        delete_body = {"messages": android43_messages(current.json()["messages"][:-1])}
        assert json.dumps(stale_body, separators=(",", ":")) == json.dumps(
            delete_body, separators=(",", ":")
        )
        # Never declare these unversioned writes safe on the strict route.
        # A server cannot infer whether omission means intentional deletion
        # or ignorance of the newly created row from those bytes alone.
        for body in (stale_body, delete_body):
            check_no_write(store, sid, old, body, 409, monkeypatch)
        assert web.put(
            path + "/messages",
            json={"messages": current.json()["messages"][:-1], "base_revision": current.headers[REVISION]},
        ).status_code == 200
        assert web.get(path).json()["messages"] == stale.json()["messages"]


def test_actual_completed_stream_legacy_ack_preserves_provenance_and_history(
    client, enforced, sessions, monkeypatch,
):
    from copy import deepcopy
    from pathlib import Path
    from app import main
    from app.core import stream_events as se, stream_runs

    owner, other = enforced("synthetic43-ack"), enforced("synthetic-other-ack")
    own_id = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    monkeypatch.setattr(main._session_routes, "_revision_required", True)
    monkeypatch.setattr(main, "USE_PIPELINE", False)
    monkeypatch.setattr(
        "app.core.streaming.stream_chat_events",
        lambda *a, **k: iter([se.content_frame("actual synthetic answer")]),
    )
    sid = client.post("/v1/sessions", headers=owner).json()["session_id"]
    base = f"/v1/sessions/{sid}"
    save = base + "/messages"
    question = {"role": "user", "content": "actual synthetic question"}
    response = client.post("/v1/chat/stream", headers=owner, json={
        "session_id": sid, "model": "fake-model", "messages": [question],
    })
    assert response.status_code == 200
    done = [json.loads(line[6:]) for line in response.text.splitlines()
            if line.startswith("data: ")][-1]
    assert done["status"] == "completed" and done["model"]
    run = stream_runs.get_run(done["run_id"])
    assert run.finished and run.status == "completed"
    initial = client.get(base, headers=owner)
    before = sessions.get(sid, own_id)
    raw = Path(sessions.path).read_bytes()
    revision = initial.headers[REVISION]
    rows = initial.json()["messages"]
    ref = rows[1]["message_ref"]
    evidence = sessions.get_ordinary_answer_provenance(sid, own_id, ref, base_revision=revision)
    assert evidence and evidence["status"] == "completed"
    assert "model" not in rows[1]  # exact model proof is the retained DONE.
    fresh = {"messages": [question, {"role": "assistant", "content": done["full_text"],
                                    "message_id": done["message_id"], "model": done["model"]}]}

    def check(body, status, auth=owner, path=save):
        prior = sessions.get(sid, own_id)
        disk = Path(sessions.path).read_bytes()
        prior_revision = sessions.history_revision(sid, prior)
        with monkeypatch.context() as scope:
            scope.setattr(sessions, "_flush", lambda: pytest.fail("pure ACK or conflict wrote history"))
            result = client.put(path, headers=auth, json=body)
        assert result.status_code == status, result.text
        assert sessions.get(sid, own_id) == prior
        assert Path(sessions.path).read_bytes() == disk
        assert client.get(base, headers=owner).headers[REVISION] == prior_revision
        return result

    assert check(deepcopy(fresh), 200).json() == {"status": "updated", "count": 2}
    assert check(deepcopy(fresh), 200).json() == {"status": "updated", "count": 2}
    reopened = {"messages": android43_messages(rows)}
    check(reopened, 200)
    assert sessions.get(sid, own_id) == before and Path(sessions.path).read_bytes() == raw
    assert sessions.get_ordinary_answer_provenance(sid, own_id, ref, base_revision=revision) == evidence
    retained_model = deepcopy(reopened)
    retained_model["messages"][1]["model"] = done["model"]
    check(retained_model, 200)
    check(fresh, 404, auth=other)
    check(fresh, 409, auth={**owner, "X-Fenver-Expected-Owner": "wrong"})
    check({**fresh, "owner": own_id}, 409)
    check(fresh, 409, path=save + "?compat=1")
    for key, value in (
        ("model", "wrong-model"), ("message_id", "wrong-id"), ("message_ref", "wrong-ref"),
        ("content", "different answer"), ("role", "user"), ("trace", [{"kind": "thinking", "text": "forged"}]),
        ("attachments", []), ("memory_ids", []), ("reaction", "👍"),
    ):
        modified = deepcopy(fresh)
        modified["messages"][1][key] = value
        check(modified, 409)
    missing_model = deepcopy(fresh)
    missing_model["messages"][1].pop("model")
    check(missing_model, 409)
    missing_id = deepcopy(fresh)
    missing_id["messages"][1].pop("message_id")
    check(missing_id, 409)
    check({"messages": fresh["messages"][::-1]}, 409)
    check({"messages": fresh["messages"][:1]}, 409)
    for field, value in (("user_id", "foreign-owner"), ("session_id", "foreign-session"),
                         ("finished", False), ("_message_saved", False), ("status", "cancelled")):
        with monkeypatch.context() as scope:
            scope.setattr(run, field, value)
            check(fresh, 409)
            check(retained_model, 409)
    with monkeypatch.context() as scope:
        # Full owner/session match still requires a unique run, not first match.
        duplicate = stream_runs.StreamRun("synthetic-duplicate", own_id, sid, run.message_id)
        scope.setitem(stream_runs._runs, duplicate.run_id, duplicate)
        check(fresh, 409)
        check(retained_model, 409)
    with monkeypatch.context() as scope:
        scope.delitem(stream_runs._runs, run.run_id)
        check(fresh, 409)
        check(retained_model, 409)
        check(reopened, 200)
    # Completed actual run expires; a model not persisted in the session cannot
    # be verified anymore. Actual reopened (full refs, no unproved model) works.
    with monkeypatch.context() as scope:
        scope.setattr(run, "finished_at", 0.0)
        check(fresh, 409)
        check(retained_model, 409)
        check(reopened, 200)
    # No nested locks and no check/use race. Mutate a server-owned reaction
    # between successful process-local model evidence and final revision check.
    verify = stream_runs.verify_recent_history_models
    disk_write_count = []
    flush = sessions._flush

    def counted_flush():
        disk_write_count.append(True)
        flush()

    def verify_then_update(*args):
        assert sessions._lock.acquire(blocking=False), "SessionStore lock nested with registry proof"
        sessions._lock.release()
        assert verify(*args)
        sessions.set_reaction(sid, own_id, ref, "👍")
        return True

    with monkeypatch.context() as scope:
        scope.setattr(sessions, "_flush", counted_flush)
        scope.setattr(stream_runs, "verify_recent_history_models", verify_then_update)
        result = client.put(save, headers=owner, json=fresh)
    assert result.status_code == 409
    assert len(disk_write_count) == 1  # only deliberate reaction, no PUT write
    after_reaction = client.get(base, headers=owner)
    assert after_reaction.headers[REVISION] != revision
    assert after_reaction.json()["messages"][1]["reaction"] == "👍"
    rows = after_reaction.json()["messages"]
    check(reopened, 200)  # old projections omit reactions, preserve new server state
    # Genuine newer B user then full B turn: the old A projection must never
    # overwrite either, even if its own terminal evidence is still available.
    b = sessions.add_chat_user_message(sid, own_id, "new canonical user", source_provider_id="fake")
    check(fresh, 409)
    check(reopened, 409)
    assert sessions.add_chat_assistant_message(sid, own_id, "new answer", "new-id", user_message_ref=b)
    check(fresh, 409)
    check(reopened, 409)
    current = client.get(base, headers=owner)
    assert len(current.json()["messages"]) == 4
    assert client.put(save, headers=owner, json={
        "messages": current.json()["messages"][:2], "base_revision": current.headers[REVISION],
    }).status_code == 200
    assert client.get(base, headers=owner).json()["messages"] == rows


def test_identified_projection_preserves_trace_and_requires_exact_wire_fields(tmp_path, monkeypatch):
    from copy import deepcopy
    monkeypatch.setenv(HISTORY_POLICY_ENV, "1")
    store = SessionStore(str(tmp_path / "sessions.json"))
    sid = store.create("fake", OWNER)["session_id"]
    assert store.add_message(sid, OWNER, "assistant", "synthetic body", "assistant-id",
                             trace=[{"kind": "thinking", "text": "synthetic trace"}])
    row = store.get(sid, OWNER)["messages"][0]
    assert store.set_reaction(sid, OWNER, row["message_ref"], "👍")
    path = f"/v1/sessions/{sid}"
    with build_client(store) as old:
        snapshot = old.get(path)
        projected = {"messages": android43_messages(snapshot.json()["messages"])}
        check_no_write(store, sid, old, projected, 200, monkeypatch)
        for field in ("message_id", "message_ref", "trace"):
            bad = deepcopy(projected)
            bad["messages"][0].pop(field)
            check_no_write(store, sid, old, bad, 409, monkeypatch)
        bad = deepcopy(projected)
        bad["messages"][0]["trace"] = [{"kind": "thinking", "text": "different"}]
        check_no_write(store, sid, old, bad, 409, monkeypatch)
        # Only existing source-authoritative metadata may validate a model.
        # Simulate an imported historical row with a model (the current
        # ordinary producer intentionally doesn't persist model).
        with store._lock:
            store._sessions[sid]["messages"][0]["model"] = "synthetic model"
            store._flush()
        actual = android43_messages(old.get(path).json()["messages"])
        check_no_write(store, sid, old, {"messages": actual}, 200, monkeypatch)
        missing = deepcopy(actual)
        missing[0].pop("model")
        check_no_write(store, sid, old, {"messages": missing}, 409, monkeypatch)
        with store._lock:
            # The historical writer does not serialize attachments, so their
            # missing/changed projection must not be taken as equivalent.
            store._sessions[sid]["messages"][0]["attachments"] = [{"name": "synthetic.txt"}]
            store._flush()
        check_no_write(store, sid, old, {"messages": actual}, 409, monkeypatch)
        exact = old.get(path).json()["messages"]
        check_no_write(store, sid, old, {"messages": exact}, 200, monkeypatch)


def test_strict_identical_content_never_retargets_message_refs(tmp_path, monkeypatch):
    from copy import deepcopy
    monkeypatch.setenv(HISTORY_POLICY_ENV, "1")
    store = SessionStore(str(tmp_path / "sessions.json"))
    sid = store.create("fake", OWNER)["session_id"]
    for _ in range(2):
        assert store.add_message(sid, OWNER, "user", "identical synthetic text")
    with build_client(store) as old:
        public = old.get(f"/v1/sessions/{sid}").json()["messages"]
        rows = android43_messages(public)
        assert rows[0]["message_ref"] != rows[1]["message_ref"]
        check_no_write(store, sid, old, {"messages": rows}, 200, monkeypatch)
        swapped = deepcopy(rows)
        swapped[0]["message_ref"], swapped[1]["message_ref"] = (
            swapped[1]["message_ref"], swapped[0]["message_ref"]
        )
        check_no_write(store, sid, old, {"messages": swapped}, 409, monkeypatch)
        duplicate = deepcopy(rows)
        duplicate[1]["message_ref"] = duplicate[0]["message_ref"]
        check_no_write(store, sid, old, {"messages": duplicate}, 409, monkeypatch)
        check_no_write(store, sid, old, {"messages": android43_messages(public, include_refs=False)},
                       409, monkeypatch)


def test_default_legacy_writer_contract_and_extra_field_tolerance_unchanged(tmp_path, monkeypatch):
    monkeypatch.delenv(HISTORY_POLICY_ENV, raising=False)
    store = SessionStore(str(tmp_path / "sessions.json"))
    sid = store.create("fake", OWNER)["session_id"]
    with build_client(store) as old:
        path = f"/v1/sessions/{sid}"
        result = old.put(path + "/messages?legacy=1", json={
            "messages": [{"role": "user", "content": "synthetic legitimate first write"}],
            "unused_legacy_field": "not stored",
        })
        assert result.status_code == 200
        assert POLICY not in old.get(path).headers
        assert store.get(sid, OWNER)["messages"][0]["content"] == "synthetic legitimate first write"
        assert "unused_legacy_field" not in store.get(sid, OWNER)
    # A strict empty-session acknowledgement must still be an explicit
    # messages array; missing or unknown request fields cannot become ACKs.
    monkeypatch.setenv(HISTORY_POLICY_ENV, "1")
    empty_sid = store.create("fake", OWNER)["session_id"]
    with build_client(store) as strict:
        for body in ({}, {"unexpected": True}, {"messages": [], "unexpected": True}):
            check_no_write(store, empty_sid, strict, body, 409, monkeypatch)
        check_no_write(store, empty_sid, strict, {"messages": []}, 200, monkeypatch)
