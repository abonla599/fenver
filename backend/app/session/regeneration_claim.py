"""Isolated single-store regeneration lifecycle; NOT registered as an endpoint.

No function invokes a model. The caller must establish the authenticated owner,
derive a digest of validated server-side provider/options/grant/attachment
context, and hold the application's one-data-root writer guarantee. An
unsettled dispatch or unknown outcome must never automatically start a producer.
"""
from dataclasses import dataclass
import hashlib
import re
from uuid import UUID

from app.core.limits import MAX_MESSAGE_CHARS, MAX_SESSION_MESSAGES
from .message_time import message_created_now
from .regeneration import RegenerationConflict, _resolve_snapshot, _server_event, _validate_request
from .session_store import SessionStore

FIELD = "regeneration_claims"
MAX_CLAIMS = 2000
_REVISION = re.compile(r"[0-9a-f]{64}")
_TERMINAL = frozenset({"completed", "failed", "cancelled", "unknown"})
_BLOCKING = frozenset({"reserved", "dispatched", "unknown"})
_BASE_KEYS = {"status", "user_message_ref", "base_revision", "context_digest"}
_RUN_KEYS = {"run_id", "message_id", "ordinary_revision"}
_SETTLED_KEYS = {"answer_ref", "answer_digest"}


def _uuid4(value):
    if not isinstance(value, str):
        return False
    try:
        parsed = UUID(value)
    except ValueError:
        return False
    return parsed.version == 4 and str(parsed) == value


def _digest(value):
    return isinstance(value, str) and _REVISION.fullmatch(value) is not None


def _well_formed(key, value):
    # Additive, single-ledger migration. Upgrade all readers before enabling
    # replacement writes. Old readers reject the extended shape (fail closed).
    # Both kinds share operation IDs, capacity, run IDs and the blocking slot.
    if isinstance(value, dict) and ("edit_digest" in value or "edited_user_ref" in value):
        plain = value.copy()
        edit_digest = plain.pop("edit_digest", None)
        new_user = plain.pop("edited_user_ref", None)
        terminal = plain.get("status") != "dispatched"
        if (not _digest(edit_digest) or "assistant_message_ref" not in plain
                or terminal != ("edited_user_ref" in value)):
            return False
        if plain.get("status") == "completed":
            if not _uuid4(new_user) or new_user in (plain.get("user_message_ref"),
                    plain.get("assistant_message_ref"), plain.get("answer_ref"), plain.get("message_id")):
                return False
        elif new_user is not None:
            return False
        return _well_formed(key, plain)
    if isinstance(value, dict) and "assistant_message_ref" in value:
        plain = value.copy()
        ref = plain.pop("assistant_message_ref")
        return (_uuid4(ref) and _valid_claim(key, plain)
                and plain["status"] != "reserved"
                and ref not in (plain["user_message_ref"], plain.get("answer_ref"))
                and (plain["status"] in ("completed", "dispatched")
                     or plain["answer_ref"] is None))
    return _valid_claim(key, value)


def _v1_row(table, operation_id):
    row = table.get(operation_id)
    if row is not None and "assistant_message_ref" in row:
        raise RegenerationConflict
    return row


def _valid_claim(key, value):
    if (not _uuid4(key) or not isinstance(value, dict) or
            not _BASE_KEYS.issubset(value) or not _uuid4(value["user_message_ref"]) or
            not _digest(value["base_revision"]) or not _digest(value["context_digest"])):
        return False
    status = value["status"]
    if status == "reserved":
        return set(value) == _BASE_KEYS
    if (not isinstance(status, str) or status not in _TERMINAL | {"dispatched"}
            or not _RUN_KEYS.issubset(value) or not _uuid4(value["run_id"])
            or not _uuid4(value["message_id"]) or not _digest(value["ordinary_revision"])):
        return False
    if status == "dispatched":
        return set(value) == _BASE_KEYS | _RUN_KEYS
    if set(value) != _BASE_KEYS | _RUN_KEYS | _SETTLED_KEYS:
        return False
    ref, digest = value["answer_ref"], value["answer_digest"]
    if status == "completed":
        return _uuid4(ref) and _digest(digest)
    if status == "unknown":
        return ref is None and digest is None
    return (ref is None and digest is None) or (_uuid4(ref) and _digest(digest))


@dataclass(frozen=True)
class RegenerationReservation:
    operation_id: str
    session_id: str
    owner: str
    user_message_ref: str
    base_revision: str
    status: str
    acquired: bool
    context_digest: str
    run_id: str | None = None
    message_id: str | None = None
    answer_ref: str | None = None


def _scope(store, session_id, principal_id):
    if not all(isinstance(v, str) and v.strip() for v in (session_id, principal_id)):
        raise RegenerationConflict
    session = store._sessions.get(session_id)
    if (not isinstance(session, dict) or session.get("owner") != principal_id
            or session.get("session_id") not in (None, session_id)):
        raise RegenerationConflict
    table = session.get(FIELD, {})
    if (not isinstance(table, dict) or len(table) > MAX_CLAIMS
            or not all(_well_formed(k, v) for k, v in table.items())
            or sum(v["status"] in _BLOCKING for v in table.values()) > 1):
        raise RegenerationConflict
    for key in ("run_id", "message_id"):
        values = [v[key] for v in table.values() if key in v]
        if len(set(values)) != len(values):
            raise RegenerationConflict
    return session, table


def _result(operation_id, session_id, principal_id, row, acquired=False):
    return RegenerationReservation(operation_id, session_id, principal_id,
                                   row["user_message_ref"], row["base_revision"],
                                   row["status"], acquired, row["context_digest"],
                                   row.get("run_id"), row.get("message_id"), row.get("answer_ref"))


def _record(store, session, table, key, value, *, answer=None, replace_index=None, replacement_rows=None):
    """Caller holds store lock; answer and receipt are one atomic write."""
    had_field = FIELD in session
    old_messages = session["messages"]
    try:
        session[FIELD] = {**table, key: value}
        if replacement_rows is not None:
            if answer is not None or replace_index is not None:
                raise RegenerationConflict
            session["messages"] = replacement_rows
        elif answer is not None:
            messages = old_messages.copy()
            if replace_index is None:
                messages.append(answer)
            else:
                messages[replace_index] = answer
            session["messages"] = messages
        store._flush()
    except BaseException:
        session["messages"] = old_messages
        if had_field:
            session[FIELD] = table
        else:
            session.pop(FIELD, None)
        raise


def _ordinary_revision(store, sid, session):
    # Permit interleaved authenticated server notices, not other user/assistant
    # changes or unproved event lookalikes. Keep row identity and metadata.
    rows = session.get("messages")
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise RegenerationConflict
    return store.history_revision(sid, {**session, "messages":
        [row for row in rows if not _server_event(session, row)]})


def claim_regeneration(store: SessionStore, *, principal_id: str, session_id: str,
                       operation_id: str, operation: str, base_revision: str,
                       user_message_ref: str, context_digest: str) -> RegenerationReservation:
    """Reserve once. An identical request can only observe its existing state."""
    _validate_request(principal_id, session_id, operation, base_revision, user_message_ref)
    if not _uuid4(operation_id) or not _digest(base_revision) or not _digest(context_digest):
        raise RegenerationConflict
    proposed = {"status": "reserved", "user_message_ref": user_message_ref,
                "base_revision": base_revision, "context_digest": context_digest}
    with store._lock:
        session, table = _scope(store, session_id, principal_id)
        if operation_id in table:
            row = _v1_row(table, operation_id)
            if any(row[k] != proposed[k] for k in ("user_message_ref", "base_revision", "context_digest")):
                raise RegenerationConflict
            return _result(operation_id, session_id, principal_id, row)
        if len(table) >= MAX_CLAIMS or any(v["status"] in _BLOCKING for v in table.values()):
            raise RegenerationConflict
        _resolve_snapshot(store, session, principal_id=principal_id,
                          session_id=session_id, base_revision=base_revision,
                          user_message_ref=user_message_ref)
        _record(store, session, table, operation_id, proposed)
        return _result(operation_id, session_id, principal_id, proposed, True)


def dispatch_regeneration(store: SessionStore, *, principal_id: str, session_id: str,
                          operation_id: str, context_digest: str, run_id: str,
                          message_id: str) -> RegenerationReservation:
    """Record one internal dispatch transition, not actual producer authorization."""
    if not all(_uuid4(x) for x in (operation_id, run_id, message_id)) or not _digest(context_digest):
        raise RegenerationConflict
    with store._lock:
        session, table = _scope(store, session_id, principal_id)
        row = _v1_row(table, operation_id)
        if row is None or row["context_digest"] != context_digest:
            raise RegenerationConflict
        if row["status"] != "reserved":
            if row.get("run_id") != run_id or row.get("message_id") != message_id:
                raise RegenerationConflict
            return _result(operation_id, session_id, principal_id, row)
        user = _resolve_snapshot(store, session, principal_id=principal_id,
                                 session_id=session_id, base_revision=row["base_revision"],
                                 user_message_ref=row["user_message_ref"])
        original = store._find_ref(session, user.user_message_ref)
        # Prototype only: no quote/attachment metadata or context reconstruction.
        if original is None or any(k in original for k in ("reply_to", "attachments", "upload_ids")):
            raise RegenerationConflict
        if (any(m.get("message_id") == message_id for m in session["messages"])
                or any(v.get("run_id") == run_id or v.get("message_id") == message_id
                       for k, v in table.items() if k != operation_id)):
            raise RegenerationConflict
        dispatched = {**row, "status": "dispatched", "run_id": run_id,
                      "message_id": message_id,
                      "ordinary_revision": _ordinary_revision(store, session_id, session)}
        _record(store, session, table, operation_id, dispatched)
        return _result(operation_id, session_id, principal_id, dispatched, True)


def settle_regeneration(store: SessionStore, *, principal_id: str, session_id: str,
                        operation_id: str, context_digest: str, run_id: str,
                        status: str, content: str | None = None) -> RegenerationReservation:
    """Persist plain text assistant + terminal receipt atomically, never a new user."""
    if (not all(_uuid4(x) for x in (operation_id, run_id)) or not _digest(context_digest)
            or not isinstance(status, str) or status not in _TERMINAL
            or (content is not None and (not isinstance(content, str) or not content.strip() or len(content) > MAX_MESSAGE_CHARS))
            or (status == "completed" and content is None)
            or (status == "unknown" and content is not None)):
        raise RegenerationConflict
    answer_digest = hashlib.sha256(content.encode("utf-8")).hexdigest() if content is not None else None
    with store._lock:
        session, table = _scope(store, session_id, principal_id)
        row = _v1_row(table, operation_id)
        if (row is None or row["context_digest"] != context_digest
                or row.get("run_id") != run_id):
            raise RegenerationConflict
        if row["status"] in _TERMINAL:
            if row["status"] != status or row["answer_digest"] != answer_digest:
                raise RegenerationConflict
            return _result(operation_id, session_id, principal_id, row)
        if row["status"] != "dispatched":
            raise RegenerationConflict
        answer = None
        if content is not None:
            # Fail closed if another ordinary message/edit changed the source.
            if _ordinary_revision(store, session_id, session) != row["ordinary_revision"]:
                raise RegenerationConflict
            _resolve_snapshot(store, session, principal_id=principal_id,
                              session_id=session_id,
                              base_revision=store.history_revision(session_id, session),
                              user_message_ref=row["user_message_ref"])
            if (len(session["messages"]) >= MAX_SESSION_MESSAGES or
                    any(m.get("message_id") == row["message_id"] for m in session["messages"])):
                raise RegenerationConflict
            answer = store._entry("assistant", content, row["message_id"])
            answer["message_ref"] = store._new_ref()
            answer["created_at"] = message_created_now()
        settled = {**row, "status": status, "answer_ref": answer["message_ref"] if answer else None,
                   "answer_digest": answer_digest}
        _record(store, session, table, operation_id, settled, answer=answer)
        return _result(operation_id, session_id, principal_id, settled, True)


def observe_regeneration(store: SessionStore, *, principal_id: str, session_id: str,
                         operation_id: str, base_revision: str, user_message_ref: str):
    """Owner-scoped receipt lookup; no context admission or producer on replay."""
    _validate_request(principal_id, session_id, "regenerate", base_revision, user_message_ref)
    if not _uuid4(operation_id) or not _digest(base_revision):
        raise RegenerationConflict
    with store._lock:
        _, table = _scope(store, session_id, principal_id)
        row = _v1_row(table, operation_id)
        if row is None:
            return None
        if row["user_message_ref"] != user_message_ref or row["base_revision"] != base_revision:
            raise RegenerationConflict
        return _result(operation_id, session_id, principal_id, row)


def begin_regeneration(store: SessionStore, *, principal_id: str, session_id: str,
                       operation_id: str, base_revision: str, user_message_ref: str,
                       context_digest: str, run_id: str, message_id: str):
    """Single atomic admission+dispatch, eliminating a stranded reserved window.

    Only a trusted caller with an already validated context can invoke this.
    Replay observes, even when a competing request already prepared new IDs.
    No producer may start before this write succeeds.
    """
    _validate_request(principal_id, session_id, "regenerate", base_revision, user_message_ref)
    if (not all(_uuid4(v) for v in (operation_id, run_id, message_id))
            or not _digest(base_revision) or not _digest(context_digest)):
        raise RegenerationConflict
    with store._lock:
        session, table = _scope(store, session_id, principal_id)
        row = _v1_row(table, operation_id)
        if row is not None:
            if (row["user_message_ref"] != user_message_ref or row["base_revision"] != base_revision
                    or row["context_digest"] != context_digest):
                raise RegenerationConflict
            return _result(operation_id, session_id, principal_id, row)
        if len(table) >= MAX_CLAIMS or any(v["status"] in _BLOCKING for v in table.values()):
            raise RegenerationConflict
        user = _resolve_snapshot(store, session, principal_id=principal_id, session_id=session_id,
                                 base_revision=base_revision, user_message_ref=user_message_ref)
        original = store._find_ref(session, user.user_message_ref)
        if (original is None or any(k in original for k in ("reply_to", "attachments", "upload_ids"))
                or any(m.get("message_id") == message_id for m in session["messages"])
                or any(v.get("run_id") == run_id or v.get("message_id") == message_id for v in table.values())):
            raise RegenerationConflict
        row = {"status": "dispatched", "user_message_ref": user_message_ref,
               "base_revision": base_revision, "context_digest": context_digest,
               "run_id": run_id, "message_id": message_id,
               "ordinary_revision": _ordinary_revision(store, session_id, session)}
        _record(store, session, table, operation_id, row)
        return _result(operation_id, session_id, principal_id, row, True)
