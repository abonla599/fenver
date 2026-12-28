"""Offline-only bridge between reviewed model evidence and opt-in routing.

Never wire directly to ProviderStore.resolve, a usage receipt, or the live
model admission path. All bindings, the approval digest set, current config
constraints, and comparison cohort must come from a separate trusted caller.
They are not chat input. The result neither verifies a provider nor grants
permission to call, change models, charge tokens, or modify a running task.
"""

from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import re

from app.core.auto_model_routing_policy import (
    AutoRouteRequest,
    CandidateEvidence,
    RouteIdentity,
    RouteOutcome,
    choose_automatic_route,
)
from app.core.model_evidence_matrix import MAX_ROWS, evaluate_matrix


@dataclass(frozen=True)
class EvidenceComparison:
    """Explicit comparison cohort; no implicit 'cheapest' across snapshots."""

    evidence_kind: str
    region: str
    observed_on: str
    fixture_sha256: str
    conditions_sha256: str


@dataclass(frozen=True)
class RouteEvidenceBinding:
    """Credential-free current route constraints, reviewed for this digest.

    Use an opaque configuration revision, never a credential or its hash.
    `usable` is caller-attested configuration eligibility, not proof of an
    online endpoint. `max_context_tokens` is the configured effective cap
    (already converted to tokens). Capability permission is separate from
    measured support; prices are current standard config rates, not rebates.
    """

    route: RouteIdentity
    region: str
    endpoint: str = field(repr=False)
    evidence_sha256: str = field(repr=False)
    usable: bool = False
    max_context_tokens: int | None = None
    vision_permitted: bool | None = None
    tools_permitted: bool | None = None
    pricing_mode: str | None = None
    currency: str | None = None
    input_per_m: int | float | Decimal | None = None
    output_per_m: int | float | Decimal | None = None


@dataclass(frozen=True)
class OfflineRouteAssessment:
    outcome: RouteOutcome
    runtime_admission_authorized: bool = field(default=False, init=False)
    real_model_verified: bool = field(default=False, init=False)


def _blocked(reason):
    return OfflineRouteAssessment(RouteOutcome("blocked", reason=reason))


def _valid_comparison(comparison):
    if type(comparison) is not EvidenceComparison:
        return False
    return (
        type(comparison.evidence_kind) is str
        and comparison.evidence_kind in ("synthetic", "operator-attested")
        and type(comparison.region) is str
        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,199}", comparison.region) is not None
        and type(comparison.observed_on) is str
        and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", comparison.observed_on) is not None
        and all(type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value)
                for value in (comparison.fixture_sha256, comparison.conditions_sha256))
    )


def _visible_binding(binding, owner):
    return (
        type(binding) is RouteEvidenceBinding
        and type(binding.route) is RouteIdentity
        and type(binding.route.provider_id) is str
        and bool(binding.route.provider_id)
        and type(binding.route.owner) is str
        and binding.route.owner in ("", owner)
    )


def _matches_rate(configured, reviewed):
    # Matrix rates are validated decimal strings. Provider config rates are
    # numeric (or unknown), never implicitly cast arbitrary strings or bools.
    if type(configured) not in (int, float, Decimal):
        return False
    try:
        value = Decimal(str(configured))
        return value.is_finite() and value >= 0 and value == Decimal(reviewed)
    except (InvalidOperation, ValueError):
        return False


def _effective_capability(measured, permitted):
    if measured is False or permitted is False:
        return False
    if measured is True and permitted is True:
        return True
    return None


def _candidate(binding, row, comparison, currency):
    if (
        binding.usable is not True
        or type(binding.endpoint) is not str
        or type(binding.region) is not str
        or type(binding.evidence_sha256) is not str
        or row["identity"] != (binding.region, binding.endpoint, binding.route.model)
        or not row.get("evidence_sha256")
        or row["evidence_sha256"] != binding.evidence_sha256
        or row["evidence_kind"] != comparison.evidence_kind
        or row["identity"][0] != comparison.region
        or row["observed_on"] != comparison.observed_on
    ):
        return None

    capabilities, pricing, performance = (
        row["capabilities"], row["pricing"], row["performance"]
    )
    measured_context = capabilities.get("max_context_tokens")
    if (
        type(measured_context) is not int
        or type(binding.max_context_tokens) is not int
        or binding.max_context_tokens <= 0
        or pricing["status"] != "available"
        or binding.pricing_mode != "token"
        or binding.currency != currency
        or pricing["currency"] != currency
        or not _matches_rate(binding.input_per_m, pricing["input_per_m"])
        or not _matches_rate(binding.output_per_m, pricing["output_per_m"])
        or performance["status"] != "available"
        or performance["fixture_sha256"] != comparison.fixture_sha256
        or performance["conditions_sha256"] != comparison.conditions_sha256
    ):
        return None

    # Every accepted entry now shares the matrix's exact price and latency
    # comparison keys: kind, region, date, currency, metric, fixture, conditions.
    # Matrix only supports the TTFT P50 metric. A single comparable entry may
    # qualify, but no unapproved/expired/non-comparable alternative is ranked.
    return CandidateEvidence(
        route=binding.route,
        usable=True,
        supports_vision=_effective_capability(capabilities.get("vision"), binding.vision_permitted),
        supports_tools=_effective_capability(capabilities.get("tools"), binding.tools_permitted),
        max_context_tokens=min(measured_context, binding.max_context_tokens),
        pricing_mode="token",
        currency=currency,
        input_per_m=Decimal(pricing["input_per_m"]),
        output_per_m=Decimal(pricing["output_per_m"]),
        latency_ms=Decimal(performance["value"]),
    )


def simulate_evidence_routing(
    req: AutoRouteRequest,
    bindings,
    rows,
    *,
    comparison: EvidenceComparison,
    approved_digests,
    as_of,
    max_age_days=30,
) -> OfflineRouteAssessment:
    """Assess a fresh offline ranking from exact, reviewed snapshots only.

    Preserve the router's manual and bound-task semantics without evaluating
    any evidence in those cases. The returned estimate concerns one bounded
    synthetic call; no fallback, upstream request, credits or authorization.
    """
    if type(req) is not AutoRouteRequest:
        return _blocked("invalid_or_unknown_requirements")

    initial = choose_automatic_route(req, ())
    if initial.reason != "no_eligible_route":
        return OfflineRouteAssessment(initial)
    if (
        not _valid_comparison(comparison)
        or type(bindings) not in (tuple, list)
        or len(bindings) > MAX_ROWS
    ):
        return _blocked("invalid_offline_evidence_policy")

    try:
        report = evaluate_matrix(
            rows, approved_digests=approved_digests, as_of=as_of, max_age_days=max_age_days
        )
    except ValueError:
        return _blocked("invalid_offline_evidence_policy")

    by_identity = {
        row["identity"]: row
        for row in report["rows"]
        if row.get("evidence_sha256")
    }
    visible = [binding for binding in bindings if _visible_binding(binding, req.owner)]
    counts = Counter(binding.route.provider_id for binding in visible)
    candidates = []
    for binding in visible:
        if counts[binding.route.provider_id] != 1:
            continue  # ambiguous even when one duplicate has missing evidence
        if not all(type(value) is str for value in (
            binding.region, binding.endpoint, binding.route.model
        )):
            continue
        row = by_identity.get((binding.region, binding.endpoint, binding.route.model))
        if row is None:
            continue
        entry = _candidate(binding, row, comparison, req.currency)
        if entry is not None:
            candidates.append(entry)

    # Existing policy remains authoritative for owner, exact route/config
    # revision, payer, explicit opt-in, requirements, cost and tie breaking.
    return OfflineRouteAssessment(choose_automatic_route(req, candidates))
