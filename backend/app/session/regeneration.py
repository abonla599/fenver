"""Read-only preflight for an explicit post-PUT regeneration.

No wire registration. A snapshot is neither a run reservation nor proof that
a model was called. The isolated claim experiment reuses this exact predicate.
"""
from dataclasses import dataclass
from uuid import UUID

from .session_store import SessionStore


class RegenerationConflict(ValueError):
    """Reconcile with an owner-scoped GET. Never fall back to normal send."""


@dataclass(frozen=True)
class ExistingUser:
    owner: str
    session_id: str
    revision: str
    user_message_ref: str
    content: str


def _server_event(session, row):
    if row.get("role") != "assistant":
        return False
    ref = row.get("message_ref")
    if not isinstance(ref, str) or not ref or row.get("message_id") != ref:
        return False
    if "task_result_id" in row:
        if "automation_id" in row or "automation_event_id" in row:
            return False
        key, table = row["task_result_id"], "task_result_receipts"
    else:
        if not isinstance(row.get("automation_id"), str) or not row["automation_id"]:
            return False
        key, table = row.get("automation_event_id"), "automation_receipts"
    receipts = session.get(table)
    return (isinstance(key, str) and bool(key) and isinstance(receipts, dict)
            and receipts.get(key) == ref)


def resolve_existing_user(store: SessionStore, *, principal_id: str, session_id: str,
                          operation: str, base_revision: str,
                          user_message_ref: str) -> ExistingUser:
    """principal_id comes from auth. Accept no client text, context or quote."""
    _validate_request(principal_id, session_id, operation, base_revision, user_message_ref)
    # get returns an isolated deep copy under the store lock.
    session = store.get(session_id, principal_id)
    return _resolve_snapshot(store, session, principal_id=principal_id, session_id=session_id,
                             base_revision=base_revision, user_message_ref=user_message_ref)


def _validate_request(principal_id, session_id, operation, base_revision, user_message_ref):
    if operation != "regenerate" or not all(
        isinstance(s, str) and s.strip()
        for s in (principal_id, session_id, base_revision, user_message_ref)
    ):
        raise RegenerationConflict
    try:
        uid = UUID(user_message_ref)
    except ValueError:
        raise RegenerationConflict from None
    if uid.version != 4 or str(uid) != user_message_ref:
        raise RegenerationConflict

def _resolve_snapshot(store, session, *, principal_id, session_id, base_revision, user_message_ref):
    """Internal only: the caller provides an isolated or lock-protected record."""
    if not isinstance(session, dict) or session.get("owner") != principal_id or session.get("session_id") not in (None, session_id):
        raise RegenerationConflict
    rows = session.get("messages")
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise RegenerationConflict
    if store.history_revision(session_id, session) != base_revision:
        raise RegenerationConflict
    matches = [i for i, r in enumerate(rows) if r.get("message_ref") == user_message_ref]
    if len(matches) != 1:
        raise RegenerationConflict
    index = matches[0]
    row = rows[index]
    content = row.get("content")
    if (row.get("role") != "user" or not isinstance(content, str) or not content.strip()
            or any(k in row for k in ("task_result_id", "automation_id", "automation_event_id"))
            or any(not _server_event(session, r) for r in rows[index + 1:])):
        raise RegenerationConflict
    return ExistingUser(principal_id, session_id, base_revision, user_message_ref, content)
