"""Atomic answered replacement: one durable slot, no destructive pre-clear.

The former internal receipt-proven experiment keeps its trusted producer seam.
The opt-in ordinary SSE adapter additionally requires exact actual input
provenance and current provider policy. Neither adjacency nor a user ref alone
can authorize replacing an answer. All external model work is outside the lock.
"""
import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from hashlib import sha256
from uuid import uuid4

from app.core.limits import MAX_CHAT_MESSAGES
from .message_time import message_created_now
from .ordinary_replay import (VERSION, CURRENT_CHAT_VERSION, ReplayAdmission, make_proof,
                              ordinary_rows, plain, verify_proof)
from .regeneration import RegenerationConflict, _server_event
from .regeneration_claim import MAX_CLAIMS, _BLOCKING, _digest, _record, _scope, _uuid4
from .session_store import ORDINARY_ANSWER_BINDING, ORDINARY_REPLAY_CONTEXT, SessionStore


@dataclass(frozen=True)
class TextRun:
    run_id: str
    message_id: str
    messages: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class TextOutcome:
    status: str
    content: str | None = None


@dataclass(frozen=True)
class ReplacementReceipt:
    operation_id: str
    status: str
    run_id: str
    answer_ref: str | None


@dataclass(frozen=True)
class ReplacementDispatch:
    owner: str
    sid: str
    operation_id: str
    provider_id: str
    replay_policy: str | None
    row: dict
    size: int
    run: TextRun
    proof_version: str = VERSION


def _receipt(op, row):
    return ReplacementReceipt(op, row["status"], row["run_id"], row.get("answer_ref"))


def _target(store, sid, session, table, user_ref, assistant_ref, provider, replay_policy=None,
            proof_version=VERSION):
    indexed = ordinary_rows(store, sid, session)
    ordinary = [row for _, row in indexed]
    if not 2 <= len(ordinary) <= MAX_CHAT_MESSAGES + 1:
        raise RegenerationConflict
    user, answer = ordinary[-2:]
    rows = session["messages"]
    if (user["role"] != "user" or user["message_ref"] != user_ref
            or user.get("source_provider_id") != provider
            or answer["role"] != "assistant" or answer["message_ref"] != assistant_ref
            or not _uuid4(answer.get("message_id"))
            or sum(m.get("message_id") == answer["message_id"] for m in rows) != 1):
        raise RegenerationConflict
    if proof_version == CURRENT_CHAT_VERSION and (
            len(ordinary) != len(rows) or any(key in session and session[key] != {}
                for key in ("task_result_receipts", "automation_receipts"))):
        raise RegenerationConflict
    if proof_version not in (VERSION, CURRENT_CHAT_VERSION):
        raise RegenerationConflict
    prefix = ordinary[:-1]
    revision = store.history_revision(sid, {**session, "messages": prefix})
    messages = tuple((m["role"], m["content"]) for m in prefix)
    if replay_policy is not None:
        proof = verify_proof(store, sid, session, answer, expected_policy=replay_policy,
                             expected_version=proof_version)
        if proof is None or proof.messages != messages:
            raise RegenerationConflict
    else:
        if proof_version != VERSION:
            raise RegenerationConflict
        # Older internal experiment: only a completed receipt establishes
        # source identity and prefix, with the caller owning provider admission.
        # It is deliberately not callable from the ordinary replay HTTP route.
        proofs = [v for v in table.values() if v.get("answer_ref") == assistant_ref]
        if (len(proofs) != 1 or proofs[0]["status"] != "completed"
                or proofs[0]["user_message_ref"] != user_ref
                or proofs[0]["message_id"] != answer["message_id"]
                or proofs[0]["answer_digest"] != sha256(answer["content"].encode()).hexdigest()
                or proofs[0]["ordinary_revision"] != revision):
            raise RegenerationConflict
    return indexed[-1][0], revision, messages


def _validate(operation_id, base_revision, user_ref, assistant_ref):
    if (not all(_uuid4(x) for x in (operation_id, user_ref, assistant_ref))
            or user_ref == assistant_ref or not _digest(base_revision)):
        raise RegenerationConflict


def observe_answer_replacement(store, *, principal_id, session_id, operation_id,
                               base_revision, user_ref, assistant_ref):
    _validate(operation_id, base_revision, user_ref, assistant_ref)
    with store._lock:
        _, table = _scope(store, session_id, principal_id)
        row = table.get(operation_id)
        if row is None:
            return None
        if ("edit_digest" in row or row.get("assistant_message_ref") != assistant_ref
                or row["user_message_ref"] != user_ref or row["base_revision"] != base_revision):
            raise RegenerationConflict
        return _receipt(operation_id, row)


def preview_answer_replacement(store, *, principal_id, session_id, operation_id,
                               base_revision, user_ref, assistant_ref, provider_id, replay_policy,
                               proof_version=VERSION):
    """Read-only before admission. The later claim repeats every predicate."""
    _validate(operation_id, base_revision, user_ref, assistant_ref)
    if not _digest(replay_policy):
        raise RegenerationConflict
    with store._lock:
        session, table = _scope(store, session_id, principal_id)
        if (operation_id in table or any(v["status"] in _BLOCKING for v in table.values())
                or store.history_revision(session_id, session) != base_revision):
            raise RegenerationConflict
        return _target(store, session_id, session, table, user_ref, assistant_ref, provider_id, replay_policy,
                       proof_version)[2]


def begin_answer_replacement(store, *, principal_id, session_id, operation_id,
                             base_revision, user_ref, assistant_ref, provider_id,
                             context_digest, replay_policy=None, run_id=None, message_id=None, proof_version=VERSION):
    _validate(operation_id, base_revision, user_ref, assistant_ref)
    if (not _digest(context_digest) or not isinstance(provider_id, str)
            or not provider_id.strip() or len(provider_id) > 256
            or (replay_policy is not None and not _digest(replay_policy))):
        raise RegenerationConflict
    if (run_id is None) != (message_id is None):
        raise RegenerationConflict
    if run_id is not None and not all(_uuid4(x) for x in (run_id, message_id)):
        raise RegenerationConflict
    binding = sha256(f"replace-v2:{context_digest}:{provider_id}".encode()).hexdigest()
    identity = dict(user_message_ref=user_ref, assistant_message_ref=assistant_ref,
                    base_revision=base_revision, context_digest=binding)
    with store._lock:
        session, table = _scope(store, session_id, principal_id)
        prior = table.get(operation_id)
        if prior is not None:
            if "edit_digest" in prior or any(prior.get(k) != v for k, v in identity.items()):
                raise RegenerationConflict
            return _receipt(operation_id, prior)
        if (len(table) >= MAX_CLAIMS or any(v["status"] in _BLOCKING for v in table.values())
                or store.history_revision(session_id, session) != base_revision):
            raise RegenerationConflict
        _, revision, messages = _target(store, session_id, session, table,
                                       user_ref, assistant_ref, provider_id, replay_policy, proof_version)
        size = len(session["messages"])
        run = TextRun(run_id or str(uuid4()), message_id or str(uuid4()), messages)
        if (any(v.get("run_id") == run.run_id or v.get("message_id") == run.message_id
                for v in table.values())
                or any(m.get("message_id") == run.message_id for m in session["messages"])):
            raise RegenerationConflict
        dispatched = dict(identity, status="dispatched", run_id=run.run_id,
                          message_id=run.message_id, ordinary_revision=revision)
        _record(store, session, table, operation_id, dispatched.copy())
        return ReplacementDispatch(principal_id, session_id, operation_id, provider_id,
                                   replay_policy, dispatched, size, run, proof_version)


def _unchanged(store, session, ledger, dispatch):
    row = dispatch.row
    if ledger.get(dispatch.operation_id) != row:
        raise RegenerationConflict
    index, revision, messages = _target(store, dispatch.sid, session, ledger,
      row["user_message_ref"], row["assistant_message_ref"], dispatch.provider_id, dispatch.replay_policy,
      dispatch.proof_version)
    rows = session["messages"]
    before = {**session, "messages": rows[:dispatch.size]}
    if (store.history_revision(dispatch.sid, before) != row["base_revision"]
            or any(not _server_event(session, m) for m in rows[dispatch.size:])
            or any(m.get("message_id") == dispatch.run.message_id for m in rows)
            or revision != row["ordinary_revision"] or messages != dispatch.run.messages):
        raise RegenerationConflict
    return index


def check_answer_dispatch(store, dispatch):
    with store._lock:
        session, ledger = _scope(store, dispatch.sid, dispatch.owner)
        _unchanged(store, session, ledger, dispatch)


def settle_answer_replacement(store, dispatch, *, status, content=None):
    """Exactly one terminal write; only a proven complete result replaces old text."""
    if status not in ("completed", "failed", "cancelled", "unknown"):
        raise RegenerationConflict
    if status == "completed" and not plain(content):
        status = "unknown"
    with store._lock:
        current, ledger = _scope(store, dispatch.sid, dispatch.owner)
        row = dispatch.row
        if ledger.get(dispatch.operation_id) != row:
            raise RegenerationConflict
        answer = index = digest = None
        if status == "completed":
            try:
                index = _unchanged(store, current, ledger, dispatch)
                answer = dict(role="assistant", content=content, message_id=dispatch.run.message_id,
                              message_ref=store._new_ref(), created_at=message_created_now())
                rows = current["messages"]
                if any(m.get("message_ref") == answer["message_ref"] for m in rows):
                    raise RegenerationConflict
                if dispatch.replay_policy is not None:
                    # The replacement is itself a fresh ordinary pair proof.
                    # Compute on the proposed private snapshot, not stale old
                    # answer + new answer (two receipts for the same user).
                    candidate = rows.copy()
                    candidate[index] = answer
                    proof = store._make_ordinary_answer_binding(dispatch.sid, dispatch.owner,
                        candidate, answer, row["user_message_ref"], "completed")
                    if proof is None:
                        raise RegenerationConflict
                    answer[ORDINARY_ANSWER_BINDING] = proof
                    replay = make_proof(store, dispatch.sid, {**current, "messages": candidate}, answer,
                                       ReplayAdmission(dispatch.run.messages, dispatch.replay_policy, dispatch.proof_version))
                    if replay is None:
                        raise RegenerationConflict
                    answer[ORDINARY_REPLAY_CONTEXT] = replay
                digest = sha256(content.encode()).hexdigest()
            except RegenerationConflict:
                status = "failed"
                answer = index = digest = None
        settled = dict(row, status=status, answer_digest=digest,
                       answer_ref=answer["message_ref"] if answer else None)
        _record(store, current, ledger, dispatch.operation_id, settled,
                answer=answer, replace_index=index)
        return _receipt(dispatch.operation_id, settled)


async def regenerate_answer(
    store: SessionStore, *, principal_id: str, session_id: str, operation_id: str,
    base_revision: str, user_ref: str, assistant_ref: str, provider_id: str,
    context_digest: str, produce: Callable[[TextRun], Awaitable[TextOutcome]], replay_policy=None,
) -> ReplacementReceipt:
    """Internal trusted producer seam; replay only observes, never dispatches twice."""
    dispatch = begin_answer_replacement(store, principal_id=principal_id, session_id=session_id,
        operation_id=operation_id, base_revision=base_revision, user_ref=user_ref,
        assistant_ref=assistant_ref, provider_id=provider_id, context_digest=context_digest,
        replay_policy=replay_policy)
    if isinstance(dispatch, ReplacementReceipt):
        return dispatch
    def finish(status, content=None):
        return settle_answer_replacement(store, dispatch, status=status, content=content)
    try:
        result = await produce(dispatch.run)
    except asyncio.CancelledError:
        finish("cancelled")
        raise
    except Exception:
        finish("unknown")
        raise
    task = asyncio.current_task()
    if task is not None and task.cancelling():
        finish("cancelled")
        raise asyncio.CancelledError
    if type(result) is TextOutcome:
        if result.status in ("failed", "cancelled"):
            return finish(result.status)
        if result.status == "completed" and plain(result.content):
            return finish("completed", result.content)
    return finish("unknown")
