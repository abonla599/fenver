"""Pure membership entitlement decision; deliberately not a live access gate.

Trusted server code must supply the existing provider authorization, account
identity, clock and entitlement snapshot; no client can grant these facts.
Membership can narrow the existing access decision, never expand it.
No default paid plan, pricing, payment, model routing or production enforcement.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import FrozenSet


def _key(value):
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError("stable nonempty identifier required")
    return value


def _aware(moment):
    if not isinstance(moment, datetime) or moment.utcoffset() is None:
        raise ValueError("timezone-aware server clock required")
    return moment


@dataclass(frozen=True)
class Entitlement:
    owner_id: str
    plan_id: str
    revision: str
    state: str
    valid_from: datetime
    valid_until: datetime
    providers: FrozenSet[str]
    capabilities: FrozenSet[str]

    def __post_init__(self):
        for value in (self.owner_id, self.plan_id, self.revision):
            _key(value)
        if self.state not in ("active", "trial", "pending", "expired", "revoked"):
            raise ValueError("unknown entitlement state")
        if _aware(self.valid_until) <= _aware(self.valid_from):
            raise ValueError("invalid entitlement validity window")
        # Copy caller-provided sets into immutable values.
        if isinstance(self.providers, (str, bytes)) or isinstance(self.capabilities, (str, bytes)):
            raise ValueError("explicit entitlement sets required")
        object.__setattr__(self, "providers", frozenset(map(_key, self.providers)))
        object.__setattr__(self, "capabilities", frozenset(map(_key, self.capabilities)))


@dataclass(frozen=True)
class EntitlementDecision:
    allowed: bool
    reason: str
    revision: str | None = None


def evaluate(*, owner_id: str, provider_id: str, capability: str,
             existing_access: bool, entitlement: Entitlement | None,
             now: datetime) -> EntitlementDecision:
    """Evaluate only the exact requested provider/capability.

    The caller remains responsible for invoking the trusted current
    authorization and verifying the latest entitlement revision at dispatch.
    This function neither chooses a fallback model nor reserves any quota.
    """
    for value in (owner_id, provider_id, capability):
        _key(value)
    _aware(now)
    if type(existing_access) is not bool:
        raise ValueError("existing provider authorization must be explicit")
    if not existing_access:
        return EntitlementDecision(False, "existing_access_denied")
    if entitlement is None or entitlement.owner_id != owner_id:
        # No metadata about another owner's entitlement.
        return EntitlementDecision(False, "entitlement_unavailable")
    if entitlement.state not in ("active", "trial"):
        return EntitlementDecision(False, "entitlement_inactive", entitlement.revision)
    if not entitlement.valid_from <= now < entitlement.valid_until:
        return EntitlementDecision(False, "outside_validity", entitlement.revision)
    if provider_id not in entitlement.providers:
        return EntitlementDecision(False, "provider_not_in_plan", entitlement.revision)
    if capability not in entitlement.capabilities:
        return EntitlementDecision(False, "capability_not_in_plan", entitlement.revision)
    return EntitlementDecision(True, "eligible", entitlement.revision)
