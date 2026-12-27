"""Private exact plain SSE input evidence, not inferred history context.

Only the ordinary actual producer may capture this admission. The store checks
its immutable model-input projection against the durable canonical prefix
before persisting a digest. Provider policy is process-HMAC bound; after a
restart or config change the old context is deliberately ineligible. No raw
prompt, tool data or credentials are added to the private receipt.
"""
from dataclasses import dataclass
from hashlib import sha256
import hmac
import json
import secrets

from app.core.limits import MAX_CHAT_MESSAGES, MAX_MESSAGE_CHARS, MAX_SESSION_MESSAGES
from .regeneration import RegenerationConflict, _server_event
from .session_store import ORDINARY_ANSWER_BINDING, ORDINARY_REPLAY_CONTEXT

VERSION = "plain-text-sse-v2"
CURRENT_CHAT_VERSION = "current-chat-text-sse-v1"
_PROOF_VERSIONS = (VERSION, CURRENT_CHAT_VERSION)
_SECRET = secrets.token_bytes(32)


@dataclass(frozen=True)
class ReplayAdmission:
    messages: tuple[tuple[str, str], ...]
    policy_revision: str
    version: str = VERSION


def policy_revision(provider, version=VERSION):
    encoded = json.dumps(provider, sort_keys=True, ensure_ascii=True,
                         separators=(",", ":")).encode("utf-8")
    if version == CURRENT_CHAT_VERSION:
        encoded = b"current-chat-text-sse-v1:" + encoded
    elif version != VERSION:
        raise ValueError("unknown replay policy")
    return hmac.digest(_SECRET, encoded, "sha256").hex()


def plain(text):
    return (isinstance(text, str) and bool(text.strip()) and len(text) <= MAX_MESSAGE_CHARS
            and "[附件]" not in text and not any("\ud800" <= c <= "\udfff" for c in text))


def project_model_input(messages):
    """Exact SDK message dictionaries; no stripped unknown keys or role guessing."""
    if not isinstance(messages, list) or not 1 <= len(messages) <= MAX_CHAT_MESSAGES:
        return None
    result = []
    for row in messages:
        if (not isinstance(row, dict) or set(row) != {"role", "content"}
                or row["role"] not in ("user", "assistant") or not plain(row["content"])):
            return None
        result.append((row["role"], row["content"]))
    return tuple(result) if result[-1][0] == "user" else None


def capture_stream_admission(provider, messages, *, pipe, used_memory_ids, thinking_index, quote, current_chat=False):
    # Exact replay always excludes pipeline input. A separate opt-in mode
    # captures only the actual text transcript from a pipeline-on turn,
    # *not* the hidden system prefix. It is permission to request a fresh
    # text-only answer with no tools/memory, never a claim of exact replay.
    if used_memory_ids or thinking_index is not None or quote is not None:
        return None
    version = VERSION
    if pipe is not None:
        if (not current_chat or not isinstance(messages, list) or len(messages) < 2
                or not isinstance(messages[0], dict)
                or set(messages[0]) != {"role", "content"}
                or messages[0]["role"] != "system"
                or not isinstance(messages[0]["content"], str)):
            return None
        # No raw system context is copied or hashed into persistent proof.
        # The durable prefix must still equal the actual rest of SDK input.
        messages = messages[1:]
        version = CURRENT_CHAT_VERSION
    projection = project_model_input(messages)
    if projection is None:
        return None
    try:
        return ReplayAdmission(projection, policy_revision(provider, version), version)
    except (TypeError, ValueError):
        return None


def _hex(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _shape(value):
    return (isinstance(value, dict) and set(value) == {"version", "policy_revision", "ordinary_revision", "input_digest", "answer_binding_digest"}
            and value.get("version") in _PROOF_VERSIONS
            and all(_hex(value[k]) for k in ("policy_revision", "ordinary_revision", "input_digest", "answer_binding_digest")))


def ordinary_rows(store, sid, session):
    rows = session.get("messages")
    if (not isinstance(rows, list) or len(rows) > MAX_SESSION_MESSAGES
            or not all(isinstance(r, dict) for r in rows)):
        raise RegenerationConflict
    owner = session.get("owner")
    ordinary, seen = [], set()
    for i, row in enumerate(rows):
        ref = row.get("message_ref")
        if not isinstance(ref, str) or not ref or ref in seen:
            raise RegenerationConflict
        seen.add(ref)
        if _server_event(session, row):
            continue
        role = row.get("role")
        allowed = {"role", "content", "message_ref", "created_at"}
        if role == "user":
            allowed.update(("source_provider_id", "source_epoch", "source_tick"))
        elif role == "assistant":
            allowed.update(("message_id", ORDINARY_ANSWER_BINDING, ORDINARY_REPLAY_CONTEXT))
            if (ORDINARY_ANSWER_BINDING in row and
                    store._verified_ordinary_answer_binding(sid, owner, rows, row) is None):
                raise RegenerationConflict
            if ORDINARY_REPLAY_CONTEXT in row and (ORDINARY_ANSWER_BINDING not in row
                    or not _shape(row[ORDINARY_REPLAY_CONTEXT])):
                raise RegenerationConflict
        else:
            raise RegenerationConflict
        if set(row) - allowed or not plain(row.get("content")):
            raise RegenerationConflict
        ordinary.append((i, row))
        if len(ordinary) > MAX_CHAT_MESSAGES + 1:
            raise RegenerationConflict
    return ordinary


def _projection(rows):
    return tuple((row["role"], row["content"]) for row in rows)


def _digest(messages, version=VERSION):
    encoded = json.dumps([version, messages], ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    return sha256(encoded).hexdigest()


def _proof_from_prefix(store, sid, session, answer, prefix, admission):
    """Caller has already validated all ordinary row identities and bindings."""
    if (type(admission) is not ReplayAdmission or admission.version not in _PROOF_VERSIONS
            or not _hex(admission.policy_revision)
            or not prefix or prefix[-1]["role"] != "user" or len(prefix) > MAX_CHAT_MESSAGES):
        return None
    binding = answer.get(ORDINARY_ANSWER_BINDING)
    if (not isinstance(binding, dict) or binding["status"] != "completed"
            or binding["user_message_ref"] != prefix[-1]["message_ref"]
            or admission.messages != _projection(prefix)):
        return None
    return {"version": admission.version, "policy_revision": admission.policy_revision,
            "ordinary_revision": store.history_revision(sid, {**session, "messages": prefix}),
            "input_digest": _digest(admission.messages, admission.version), "answer_binding_digest": binding["binding_digest"]}


def make_proof(store, sid, session, answer, admission):
    """Under owner lock, check exact canonical prefix; no best-effort backfill."""
    try:
        ordinary = ordinary_rows(store, sid, session)
        at = next(j for j, (_, row) in enumerate(ordinary) if row is answer)
        return _proof_from_prefix(store, sid, session, answer, [row for _, row in ordinary[:at]], admission)
    except (RegenerationConflict, StopIteration):
        return None


def _verify_from_prefix(store, sid, session, answer, prefix, expected_policy=None, expected_version=None):
    saved = answer.get(ORDINARY_REPLAY_CONTEXT)
    if (not _shape(saved) or (expected_policy is not None and saved["policy_revision"] != expected_policy)
            or (expected_version is not None and saved["version"] != expected_version)):
        return None
    admission = ReplayAdmission(_projection(prefix), saved["policy_revision"], saved["version"])
    return admission if _proof_from_prefix(store, sid, session, answer, prefix, admission) == saved else None


def verify_proof(store, sid, session, answer, *, expected_policy=None, expected_version=VERSION):
    try:
        ordinary = ordinary_rows(store, sid, session)
        at = next(j for j, (_, row) in enumerate(ordinary) if row is answer)
        return _verify_from_prefix(store, sid, session, answer, [row for _, row in ordinary[:at]], expected_policy, expected_version)
    except (RegenerationConflict, StopIteration):
        return None


def prune_proofs(store, sid, session):
    """One identity validation pass for a whole-history write, then check prefixes.

    A removed earlier proof changes later exact prefixes, so prune in order.
    Do not repeatedly scan all row bindings for every saved context. Any
    malformed/unsupported row invalidates this narrow replay capability only.
    """
    try:
        ordinary = ordinary_rows(store, sid, session)
    except RegenerationConflict:
        for row in session["messages"]:
            if isinstance(row, dict):
                row.pop(ORDINARY_REPLAY_CONTEXT, None)
        return
    prefix = []
    for _, row in ordinary:
        if ORDINARY_REPLAY_CONTEXT in row and _verify_from_prefix(store, sid, session, row, prefix) is None:
            row.pop(ORDINARY_REPLAY_CONTEXT, None)
        prefix.append(row)
