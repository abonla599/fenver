"""Opt-in automatic model routing: offline candidate, not wired to runtime.

A future admission adapter must derive owner from authenticated identity and
supply *server-authorized, currently usable* exact provider records, with a
credential-free opaque configuration revision (not a token/key/hash of one).
Never construct the pool or capability/cost/latency evidence from chat input.
The existing ProviderStore.resolve manual path and provider_continuity binding
remain authoritative; this module does not resolve aliases, send any request,
charge, alter settings, or migrate an active execution.

Provider pricing input uses the existing token price convention (currency,
input_per_m, output_per_m); this computes a preflight estimate for one bounded
model call, not actual token accounting/credits, a spending authorization, or a
guarantee over a multi-call task. Bounds must include all prompt/context and
output/reasoning tokens. Unknown prices, context/capabilities or non-comparable
latency measurements must not be supplied as known; do not infer confirmed
capabilities from catalog defaults. Discounts/credits/free periods, exchange
rates, per-call pricing and guessed quality are intentionally not evaluated.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from fractions import Fraction


@dataclass(frozen=True)
class RouteIdentity:
    provider_id: str
    model: str
    config_revision: str = field(repr=False)
    owner: str = field(repr=False)
    paid_by: str


@dataclass(frozen=True)
class CandidateEvidence:
    route: RouteIdentity
    usable: bool
    supports_vision: bool | None = None
    supports_tools: bool | None = None
    max_context_tokens: int | None = None
    pricing_mode: str | None = None
    currency: str | None = None
    input_per_m: int | float | Decimal | None = None
    output_per_m: int | float | Decimal | None = None
    # Comparable, measured admission metric (e.g. p50 TTFT from the same fixture).
    latency_ms: int | float | Decimal | None = None


@dataclass(frozen=True)
class AutoRouteRequest:
    owner: str = field(repr=False)
    automatic: bool = False
    explicit_provider_id: str | None = None
    explicit_legacy_model: str | None = None
    phase: str = "fresh"
    approved_routes: tuple[RouteIdentity, ...] = field(default=(), repr=False)
    paid_by: str | None = None
    currency: str | None = None
    max_cost: str | int | float | Decimal | None = None
    input_tokens_bound: int | None = None
    output_tokens_bound: int | None = None
    require_vision: bool = False
    require_tools: bool = False


@dataclass(frozen=True)
class RouteDecision:
    owner: str = field(repr=False)
    route: RouteIdentity
    currency: str
    estimated_cost: Fraction
    latency_ms: Fraction


@dataclass(frozen=True)
class RouteOutcome:
    # manual: invoke the unchanged explicit/default path, never auto-rank.
    # blocked: report a generic refusal; never silently fall back to default.
    status: str
    decision: RouteDecision | None = None
    reason: str = ""


def _valid_text(value, *, allow_empty=False):
    return (type(value) is str and (allow_empty or bool(value))
            and value.strip() == value and all(c.isprintable() for c in value))


def _valid_identity(route):
    return (isinstance(route, RouteIdentity)
            and _valid_text(route.provider_id) and _valid_text(route.model)
            and _valid_text(route.config_revision)
            and _valid_text(route.owner, allow_empty=True)
            and type(route.paid_by) is str and route.paid_by in ("operator", "user"))


def _authorized(owner, paid_by, approved_routes):
    """Double-check ownership/payer, reject an ambiguous provider revision."""
    if not isinstance(approved_routes, (list, tuple)):
        return {}
    result = {}
    ambiguous = set()
    for route in approved_routes:
        if not _valid_identity(route) or route.owner not in ("", owner):
            continue
        prior = result.get(route.provider_id)
        if prior is not None and prior != route:
            ambiguous.add(route.provider_id)
        result[route.provider_id] = route
    return {key: route for key, route in result.items()
            if key not in ambiguous and route.paid_by == paid_by}


def _quantity(value, *, allow_text=False):
    """Exact nonnegative decimal as a Fraction; unknown/nonfinite is not zero.

    Bound the exponent and significant digits before creating a rational, to
    avoid pathological allocations when an adapter is given bad evidence.
    """
    if type(value) not in (int, float, Decimal) and not (
        allow_text and type(value) is str and len(value) <= 128
    ):
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    if not number.is_finite() or number < 0:
        return None
    digits = number.as_tuple()
    if len(digits.digits) > 36 or not -36 <= digits.exponent <= 36:
        return None
    return Fraction(number)


def _positive_int(value):
    return type(value) is int and value > 0


def _currency(value):
    return type(value) is str and re.fullmatch(r"[A-Z]{3}", value) is not None


def _blocked(reason):
    return RouteOutcome("blocked", reason=reason)


def choose_automatic_route(req: AutoRouteRequest,
                           candidates: Iterable[CandidateEvidence]) -> RouteOutcome:
    """Rank only a fresh, explicitly opted-in call in its authorized payer pool.

    Lowest estimated cost first; then measured comparable latency; then exact
    provider ID as a deterministic tie-break. When no candidate qualifies, a
    future adapter must stop and request a manual choice, not call its fallback.
    """
    if req.phase != "fresh":
        return _blocked("bound_route_required")
    if (req.automatic is not True or req.explicit_provider_id not in (None, "")
            or req.explicit_legacy_model not in (None, "")):
        return RouteOutcome("manual")

    max_cost = _quantity(req.max_cost, allow_text=True)
    if (not _valid_text(req.owner) or req.paid_by not in ("operator", "user")
            or not _currency(req.currency) or max_cost is None
            or not _positive_int(req.input_tokens_bound)
            or not _positive_int(req.output_tokens_bound)
            or type(req.require_vision) is not bool
            or type(req.require_tools) is not bool):
        return _blocked("invalid_or_unknown_requirements")

    allowed = _authorized(req.owner, req.paid_by, req.approved_routes)
    if not allowed:
        return _blocked("no_eligible_route")

    # Reject duplicate evidence for the same exact provider rather than
    # accepting whichever snapshot happens to be first/cheapest.
    evidence = {}
    duplicates = set()
    for entry in candidates:
        if not isinstance(entry, CandidateEvidence) or not _valid_identity(entry.route):
            continue
        provider_id = entry.route.provider_id
        if provider_id not in allowed or entry.route.owner not in ("", req.owner):
            continue
        if provider_id in evidence:
            duplicates.add(provider_id)
        evidence[provider_id] = entry

    rankable = []
    context_bound = req.input_tokens_bound + req.output_tokens_bound
    for provider_id, entry in evidence.items():
        if (provider_id in duplicates or allowed[provider_id] != entry.route
                or entry.usable is not True
                or (req.require_vision and entry.supports_vision is not True)
                or (req.require_tools and entry.supports_tools is not True)
                or not _positive_int(entry.max_context_tokens)
                or entry.max_context_tokens < context_bound
                or entry.pricing_mode != "token" or not _currency(entry.currency)
                or entry.currency != req.currency):
            continue
        input_price = _quantity(entry.input_per_m)
        output_price = _quantity(entry.output_per_m)
        latency = _quantity(entry.latency_ms)
        if input_price is None or output_price is None or latency is None or latency <= 0:
            continue
        # Input/output bound only. No unverified cache/free period/credits
        # discount and no double-counting output reasoning token estimates.
        cost = (req.input_tokens_bound * input_price
                + req.output_tokens_bound * output_price) / 1_000_000
        if cost > max_cost:
            continue
        rankable.append(RouteDecision(req.owner, entry.route, req.currency, cost, latency))

    if not rankable:
        return _blocked("no_eligible_route")
    chosen = min(rankable, key=lambda item: (
        item.estimated_cost, item.latency_ms, item.route.provider_id))
    return RouteOutcome("selected", chosen)


def validate_bound_route(decision: RouteDecision, *, owner: str,
                         current: RouteIdentity | None,
                         approved_routes: tuple[RouteIdentity, ...]) -> bool:
    """Only verify the original identity; never produce a new selection.

    A false result means fail closed, not re-admit on another provider. The
    runtime still needs its existing provider_continuity binding, current
    config/credential validity and replay/idempotency guards. This predicate
    does not authorize another billable attempt.
    """
    if (not isinstance(decision, RouteDecision) or owner != decision.owner
            or not _valid_text(owner) or not _valid_identity(decision.route)
            or not _valid_identity(current) or current != decision.route):
        return False
    allowed = _authorized(owner, decision.route.paid_by, approved_routes)
    return allowed.get(decision.route.provider_id) == decision.route
