"""Join the durable plain-text receipt to the actual stream producer seam.

Unregistered until real admission and client migration are proven. The caller
must perform current auth, throttle, shadow quota and provider checks and pass
their server-prepared context/binding. This owns no usage or external calls:
the existing streaming engine continues to settle usage.
"""
from copy import deepcopy

from .regeneration import RegenerationConflict
from .regeneration_claim import begin_regeneration, settle_regeneration
from .regeneration_ingress import _digest


def stream_callbacks(store, *, body, context, binding, prepared):
    """Return one exact claim/settle pair for launch_reserved_regeneration."""
    digest = _digest(context, binding)
    if (body.base_revision != context.revision or body.user_message_ref != context.user_ref
            or not isinstance(prepared, tuple) or len(prepared) != 4):
        raise RegenerationConflict
    provider, messages, user_text, thinking_index = prepared
    # Plain text, original provider, no injected memory, tools, quotes or
    # unsupported thinking options. No silent loss of any admitted input.
    if (not isinstance(provider, dict) or provider.get("id") != binding.provider_id
            or provider.get("model") != binding.model or thinking_index is not None
            or not isinstance(messages, list)
            or messages != [{"role": role, "content": text} for role, text in context.messages]
            or user_text != context.messages[-1][1]):
        raise RegenerationConflict
    snapshot = deepcopy(prepared)
    bound = None
    identity = dict(principal_id=context.owner, session_id=context.session_id,
                    operation_id=body.operation_id, base_revision=context.revision,
                    user_message_ref=context.user_ref, context_digest=digest)

    def claim(run, principal, user_ref, actual):
        nonlocal bound
        if (principal.user_id != context.owner or run.user_id != context.owner
                or run.session_id != context.session_id or user_ref != context.user_ref
                or actual != snapshot or run.cancel_event.is_set()):
            return False
        try:
            receipt = begin_regeneration(store, **identity, run_id=run.run_id,
                                         message_id=run.message_id)
        except RegenerationConflict:
            return False
        if not receipt.acquired:
            return False
        bound = (run.run_id, run.message_id)
        return True

    def settle(*, run, user_message_ref, status, full_text, trace, memory_ids, reply_to, usage):
        # Usage is already accounted by the existing engine. This callback must
        # not charge again. Only exact dispatched run identities may settle.
        if (bound != (run.run_id, run.message_id) or run.user_id != context.owner
                or run.session_id != context.session_id or user_message_ref != context.user_ref):
            return False
        request = dict(principal_id=context.owner, session_id=context.session_id,
                       operation_id=body.operation_id, context_digest=digest, run_id=run.run_id)
        try:
            if (status not in ("completed", "cancelled") or trace or memory_ids
                    or reply_to is not None):
                # A provider failure may be indeterminate, and the plain-text
                # store cannot yet preserve tool/quote/memory metadata.
                settle_regeneration(store, **request, status="unknown")
                return False
            receipt = settle_regeneration(store, **request, status=status,
                                          content=full_text or None)
            return receipt.acquired and receipt.status == status
        except Exception:
            # If a commit was durable but its ACK was lost, this transition
            # conflicts and cannot overwrite the terminal receipt. Never retry
            # the model. If storage is unavailable the dispatch remains locked.
            try:
                settle_regeneration(store, **request, status="unknown")
            except Exception:
                pass
            return False

    return claim, settle
