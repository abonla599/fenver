"""One-shot edit of a proven latest plain user/answer pair.

Never delete the original pair before the replacement answer is durable.
The same ledger slot blocks both edits and regeneration; the edited text is
bound by a digest, not copied into the ledger.  Dependency admission remains
the caller's obligation (HTTP holds task/schedule locks before session lock).
"""
from dataclasses import dataclass
from hashlib import sha256
from uuid import uuid4

from app.core import task_link_clock
from .answer_replacement import TextRun, _target, _validate
from .message_time import message_created_now
from .ordinary_replay import VERSION, ReplayAdmission, make_proof, plain
from .regeneration import RegenerationConflict
from .regeneration_claim import MAX_CLAIMS, _BLOCKING, _digest, _record, _scope, _uuid4
from .session_store import ORDINARY_ANSWER_BINDING, ORDINARY_REPLAY_CONTEXT


@dataclass(frozen=True)
class EditReceipt:
    operation_id: str
    status: str
    run_id: str
    answer_ref: str | None
    user_ref: str | None


@dataclass(frozen=True)
class EditDispatch:
    owner: str
    sid: str
    operation_id: str
    provider_id: str
    replay_policy: str
    row: dict
    run: TextRun
    proof_version: str = VERSION


def _receipt(operation_id, row):
    return EditReceipt(operation_id, row["status"], row["run_id"],
                       row.get("answer_ref"), row.get("edited_user_ref"))


def _edit_digest(content):
    if not plain(content) or content != content.strip():
        raise RegenerationConflict
    return sha256(content.encode("utf-8")).hexdigest()


def _identity(operation_id, base_revision, user_ref, assistant_ref, content):
    _validate(operation_id, base_revision, user_ref, assistant_ref)
    return dict(user_message_ref=user_ref, assistant_message_ref=assistant_ref,
                base_revision=base_revision, edit_digest=_edit_digest(content))


def _target_edit(store, sid, session, ledger, user_ref, assistant_ref, provider_id, policy,
                 proof_version=VERSION):
    if not _digest(policy):
        raise RegenerationConflict
    ai, revision, messages = _target(store, sid, session, ledger, user_ref, assistant_ref, provider_id, policy, proof_version)
    # Version 1 refuses all event/receipt-bearing history (and any changed
    # snapshot at settlement). A future version may establish precise link
    # preservation. External task/plan dependencies are checked separately.
    rows = session["messages"]
    if (any(key in session and session[key] != {} for key in ("task_result_receipts", "automation_receipts"))
            or ai != len(rows) - 1 or ai < 1 or rows[ai-1]["role"] != "user"
            or rows[ai-1]["message_ref"] != user_ref
            or len(rows) != len(messages) + 1):
        raise RegenerationConflict
    return ai - 1, ai, revision, messages


def observe_user_edit(store, *, principal_id, session_id, operation_id,
                      base_revision, user_ref, assistant_ref, content):
    identity = _identity(operation_id, base_revision, user_ref, assistant_ref, content)
    with store._lock:
        _, table = _scope(store, session_id, principal_id)
        row = table.get(operation_id)
        if row is None:
            return None
        if any(row.get(k) != v for k, v in identity.items()):
            raise RegenerationConflict
        return _receipt(operation_id, row)


def preview_user_edit(store, *, principal_id, session_id, operation_id,
                      base_revision, user_ref, assistant_ref, provider_id, replay_policy, content=None,
                      proof_version=VERSION):
    """Read-only eligibility or validated edited model input, never a claim."""
    _validate(operation_id, base_revision, user_ref, assistant_ref)
    with store._lock:
        session, table = _scope(store, session_id, principal_id)
        if (operation_id in table or len(table) >= MAX_CLAIMS
                or any(v["status"] in _BLOCKING for v in table.values())
                or store.history_revision(session_id, session) != base_revision):
            raise RegenerationConflict
        _, _, _, messages = _target_edit(store, session_id, session, table, user_ref, assistant_ref,
                                         provider_id, replay_policy, proof_version)
        if content is None:
            return messages
        _edit_digest(content)
        if content == messages[-1][1]:
            raise RegenerationConflict
        return (*messages[:-1], ("user", content))


def begin_user_edit(store, *, principal_id, session_id, operation_id,
                    base_revision, user_ref, assistant_ref, provider_id,
                    replay_policy, content, context_digest, run_id, message_id, proof_version=VERSION):
    identity = _identity(operation_id, base_revision, user_ref, assistant_ref, content)
    if not all(_uuid4(x) for x in (run_id, message_id)) or not _digest(context_digest):
        raise RegenerationConflict
    identity["context_digest"] = sha256(f"user-edit-v1:{context_digest}:{provider_id}".encode()).hexdigest()
    with store._lock:
        session, table = _scope(store, session_id, principal_id)
        prior = table.get(operation_id)
        if prior is not None:
            if any(prior.get(k) != v for k, v in identity.items()):
                raise RegenerationConflict
            return _receipt(operation_id, prior)
        if (len(table) >= MAX_CLAIMS or any(v["status"] in _BLOCKING for v in table.values())
                or store.history_revision(session_id, session) != base_revision):
            raise RegenerationConflict
        _, _, revision, messages = _target_edit(store, session_id, session, table,
                                                user_ref, assistant_ref, provider_id, replay_policy, proof_version)
        if content == messages[-1][1]:
            raise RegenerationConflict
        if (any(v.get("run_id") == run_id or v.get("message_id") == message_id for v in table.values())
                or any(message_id in (m.get("message_id"), m.get("message_ref")) for m in session["messages"])):
            raise RegenerationConflict
        row = dict(identity, status="dispatched", run_id=run_id,
                   message_id=message_id, ordinary_revision=revision)
        _record(store, session, table, operation_id, row.copy())
        return EditDispatch(principal_id, session_id, operation_id, provider_id, replay_policy, row,
                            TextRun(run_id, message_id, (*messages[:-1], ("user", content))), proof_version)


def _unchanged(store, session, table, dispatch):
    row = dispatch.row
    if (table.get(dispatch.operation_id) != row
            or store.history_revision(dispatch.sid, session) != row["base_revision"]):
        raise RegenerationConflict
    ui, ai, revision, messages = _target_edit(store, dispatch.sid, session, table,
        row["user_message_ref"], row["assistant_message_ref"], dispatch.provider_id, dispatch.replay_policy, dispatch.proof_version)
    if (revision != row["ordinary_revision"] or messages[:-1] != dispatch.run.messages[:-1]
            or _edit_digest(dispatch.run.messages[-1][1]) != row["edit_digest"]):
        raise RegenerationConflict
    return ui, ai


def check_user_edit_dispatch(store, dispatch):
    with store._lock:
        session, table = _scope(store, dispatch.sid, dispatch.owner)
        _unchanged(store, session, table, dispatch)


def settle_user_edit(store, dispatch, *, status, content=None):
    if status not in ("completed", "failed", "cancelled", "unknown"):
        raise RegenerationConflict
    if status == "completed" and not plain(content):
        status = "unknown"
    with store._lock:
        session, table = _scope(store, dispatch.sid, dispatch.owner)
        row = dispatch.row
        if table.get(dispatch.operation_id) != row:
            raise RegenerationConflict
        proposed = user = answer = None
        if status == "completed":
            try:
                ui, ai = _unchanged(store, session, table, dispatch)
                user = dict(role="user", content=dispatch.run.messages[-1][1], message_ref=store._new_ref(),
                            created_at=message_created_now(), source_provider_id=dispatch.provider_id)
                user["source_epoch"], user["source_tick"] = task_link_clock.stamp()
                answer = dict(role="assistant", content=content, message_ref=store._new_ref(),
                              message_id=dispatch.run.message_id, created_at=message_created_now())
                proposed = session["messages"].copy()
                fresh = {user["message_ref"], answer["message_ref"], answer["message_id"]}
                if len(fresh) != 3 or any(fresh.intersection((m.get("message_ref"), m.get("message_id"))) for m in proposed):
                    raise RegenerationConflict
                proposed[ui], proposed[ai] = user, answer
                binding = store._make_ordinary_answer_binding(dispatch.sid, dispatch.owner, proposed, answer,
                                                               user["message_ref"], "completed")
                if binding is None:
                    raise RegenerationConflict
                answer[ORDINARY_ANSWER_BINDING] = binding
                proof = make_proof(store, dispatch.sid, {**session, "messages": proposed}, answer,
                                  ReplayAdmission(dispatch.run.messages, dispatch.replay_policy, dispatch.proof_version))
                if proof is None:
                    raise RegenerationConflict
                answer[ORDINARY_REPLAY_CONTEXT] = proof
            except RegenerationConflict:
                status = "failed"
                proposed = user = answer = None
        settled = dict(row, status=status, edited_user_ref=user["message_ref"] if user else None,
                       answer_ref=answer["message_ref"] if answer else None,
                       answer_digest=sha256(content.encode()).hexdigest() if answer else None)
        _record(store, session, table, dispatch.operation_id, settled, replacement_rows=proposed)
        return _receipt(dispatch.operation_id, settled)
