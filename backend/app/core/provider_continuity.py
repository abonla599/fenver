"""Keep a model admission bound to its owner for this execution only.

Initial aliases/default fallback remain ProviderStore's policy. After admission,
an execution must not silently transfer context to a different model route.
The binding is process memory only, never serialized or logged.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Optional

from app.core.providers import ProviderError


class ProviderContinuityError(ProviderError):
    def __init__(self):
        super().__init__("模型服务配置已变更，请重新选择模型后重试。")


def _route(provider):
    return (provider["id"], provider.get("owner") or "",
            provider.get("base_url"), provider.get("api_key") or "",
            provider.get("model"), provider.get("paid_by") or "operator",
            bool(provider.get("supports_vision")))


@dataclass
class _Binding:
    owner: Optional[str]
    provider_id: str
    route: Optional[tuple] = field(default=None, repr=False)


_current = ContextVar("admitted_model_provider", default=None)


@contextmanager
def bind_provider(owner, provider_id, *, admitted=None, prior=None):
    """Bind a resolved admission, or a persisted exact ID on task entry.

    With no exact ID, preserve legacy direct-call selection. Nested task scopes
    reuse their attempt's authority, never replace it.
    """
    existing = _current.get()
    if existing is not None:
        if existing.owner != owner or existing.provider_id != provider_id:
            raise ProviderContinuityError()
        if admitted is not None and existing.route != _route(admitted):
            raise ProviderContinuityError()
        yield existing
        return
    if not provider_id:
        yield None
        return
    if prior is not None:
        if prior.owner != owner or prior.provider_id != provider_id:
            raise ProviderContinuityError()
        binding = prior
    else:
        binding = _Binding(owner, provider_id, _route(admitted) if admitted is not None else None)
    token = _current.set(binding)
    try:
        yield binding
    finally:
        _current.reset(token)


def capture_saved_provider(store, owner, provider_id, admitted):
    """Snapshot an owned task's exact persisted ID before its next claim.

    Reuse the request admission if it is for this ID; otherwise do an exact
    lookup, not default/alias resolution. An absent/inaccessible record gets
    an impossible routing tuple so a later appearance cannot reopen the scope.
    This pure capture never alters claim/refusal/approval ordering.
    """
    record = admitted if admitted.get("id") == provider_id else store.get(provider_id)
    visible = record is not None and (record.get("owner") or "") in ("", owner)
    route = _route(record) if visible else ()
    return _Binding(owner, provider_id, route)


def _check(binding, provider):
    if provider is None or provider["id"] != binding.provider_id:
        raise ProviderContinuityError()
    owner = provider.get("owner") or ""
    if owner and owner != binding.owner:
        raise ProviderContinuityError()
    route = _route(provider)
    if binding.route is None:
        binding.route = route
    elif binding.route != route:
        raise ProviderContinuityError()
    return provider


def resolve_call_provider(store, provider_id=None, legacy_model=None, user_id=None):
    """Preserve initial selection without a binding; require continuity with one."""
    binding = _current.get()
    if binding is None:
        return store.resolve(provider_id, legacy_model=legacy_model, user_id=user_id)
    if binding.owner != user_id or binding.provider_id != provider_id:
        raise ProviderContinuityError()
    try:
        provider = store.resolve(provider_id, legacy_model=legacy_model, user_id=user_id)
    except ProviderError:
        raise ProviderContinuityError() from None
    return _check(binding, provider)


def require_current_route(store):
    """Before a later model round reject a revoked/changed bound route.

    In-flight calls and their receipts are not undone.
    """
    binding = _current.get()
    if binding is not None:
        _check(binding, store.get(binding.provider_id))
