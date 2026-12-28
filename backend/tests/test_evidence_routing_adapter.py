"""Synthetic offline bridge contracts. No live provider, credentials, or usage."""

from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from decimal import Decimal
from fractions import Fraction
from itertools import permutations

import pytest

from app.core.auto_model_routing_policy import AutoRouteRequest, RouteIdentity
from app.core.evidence_routing_adapter import (
    EvidenceComparison,
    RouteEvidenceBinding,
    simulate_evidence_routing,
)
from app.core.model_evidence_matrix import evidence_digest, evaluate_matrix

A = RouteIdentity("p-a", "model-a", "rev-a", "", "operator")
B = RouteIdentity("p-b", "model-b", "rev-b", "alice", "operator")
COMPARISON = EvidenceComparison("synthetic", "cn-example", "2026-12-01", "a" * 64, "b" * 64)


def row(route=A, **changes):
    result = {
        "schema_version": 1,
        "region": COMPARISON.region,
        "endpoint": "https://models.example.invalid/v1",
        "model_id": route.model,
        "evidence_kind": COMPARISON.evidence_kind,
        "observed_on": COMPARISON.observed_on,
        "source": "synthetic-fixture",
        "capabilities": {
            "method": "measured", "vision": True, "tools": True, "max_context_tokens": 4096,
        },
        "pricing": {
            "mode": "token", "tier": "flat", "basis": "public-list", "currency": "CNY",
            "input_per_m": "1.25", "output_per_m": "5",
            "cache_policy": "standard-input-no-discount", "reasoning_policy": "included-in-output",
        },
        "performance": {
            "method": "measured", "metric": "ttft_p50_ms",
            "fixture_sha256": COMPARISON.fixture_sha256,
            "conditions_sha256": COMPARISON.conditions_sha256,
            "sample_count": 5, "value": "245",
        },
    }
    result.update(changes)
    return result


def binding(snapshot, route=A, **changes):
    # Synthetic fixtures explicitly pin their own deterministic test digests.
    # Real reviewed bindings never derive approval from a submitted row.
    price = snapshot["pricing"] or {}
    result = RouteEvidenceBinding(
        route=route, region=snapshot["region"], endpoint=snapshot["endpoint"],
        evidence_sha256=evidence_digest(snapshot), usable=True,
        max_context_tokens=4096, vision_permitted=True, tools_permitted=True,
        pricing_mode=price.get("mode"), currency=price.get("currency"),
        input_per_m=Decimal(price["input_per_m"]) if price.get("input_per_m") is not None else None,
        output_per_m=Decimal(price["output_per_m"]) if price.get("output_per_m") is not None else None,
    )
    return replace(result, **changes)


def request(**changes):
    return replace(AutoRouteRequest(
        owner="alice", automatic=True, approved_routes=(A, B),
        paid_by="operator", currency="CNY", max_cost="0.01",
        input_tokens_bound=1000, output_tokens_bound=500,
        require_vision=True, require_tools=True,
    ), **changes)


def assess(rows, bindings, *, req=None, **changes):
    kwargs = {
        "comparison": COMPARISON, "approved_digests": [evidence_digest(item) for item in rows],
        "as_of": "2026-12-10", "max_age_days": 30,
    }
    kwargs.update(changes)
    result = simulate_evidence_routing(req or request(), bindings, rows, **kwargs)
    assert result.runtime_admission_authorized is False
    assert result.real_model_verified is False
    return result.outcome


def assert_blocked(outcome):
    assert outcome.status == "blocked"
    assert outcome.decision is None


@pytest.mark.parametrize("req", [
    request(automatic=False), request(explicit_provider_id="p-a"),
    request(explicit_legacy_model="model-a"), request(automatic="true"),
    request(phase="retry"), request(phase="resume"), request(phase="replay"),
])
def test_manual_and_bound_routes_never_inspect_evidence(req):
    class Forbidden:
        def __iter__(self):
            raise AssertionError("evidence was touched")
        def __len__(self):
            raise AssertionError("evidence was touched")

    result = simulate_evidence_routing(
        req, Forbidden(), Forbidden(), comparison=Forbidden(),
        approved_digests=Forbidden(), as_of=Forbidden(),
    )
    assert result.outcome.status == ("manual" if req.phase == "fresh" else "blocked")
    assert result.outcome.decision is None
    assert result.runtime_admission_authorized is False
    assert result.real_model_verified is False


def test_exact_reviewed_standard_prices_select_within_one_cohort():
    a, b = row(A), row(B)
    a["performance"]["value"] = "300"
    b["performance"]["value"] = "100"
    before = deepcopy((a, b))
    for ordered in permutations((a, b)):
        outcome = assess(ordered, (binding(b, B), binding(a)))
        assert outcome.status == "selected"
        assert outcome.decision.route == B
        assert outcome.decision.estimated_cost == Fraction(3, 800)
        assert outcome.decision.latency_ms == 100
    assert (a, b) == before
    # Cost precedes latency; ties only compare the validated common cohort.
    a["pricing"]["input_per_m"] = "0.1"
    assert assess((a, b), (binding(a), binding(b, B))).decision.route == A


def test_offline_flags_are_immutable_and_disallow_runtime_admission():
    snapshot = row()
    assessment = simulate_evidence_routing(
        request(), [binding(snapshot)], [snapshot], comparison=COMPARISON,
        approved_digests=[evidence_digest(snapshot)], as_of="2026-12-10",
    )
    assert assessment.outcome.status == "selected"
    with pytest.raises(FrozenInstanceError):
        assessment.runtime_admission_authorized = True


@pytest.mark.parametrize("mismatch", ["kind", "region", "date", "fixture", "conditions", "currency"])
def test_cheaper_noncomparable_snapshot_never_competes(mismatch):
    a, b = row(A), row(B)
    b["pricing"]["input_per_m"] = "0"
    b["pricing"]["output_per_m"] = "0"
    if mismatch == "kind":
        b.update(evidence_kind="operator-attested", source="https://models.example.invalid/docs")
    elif mismatch == "region":
        b["region"] = "other-example"
    elif mismatch == "date":
        b["observed_on"] = "2026-12-02"
    elif mismatch == "fixture":
        b["performance"]["fixture_sha256"] = "c" * 64
    elif mismatch == "conditions":
        b["performance"]["conditions_sha256"] = "d" * 64
    else:
        b["pricing"]["currency"] = "USD"
    report = evaluate_matrix([a, b], approved_digests=[evidence_digest(a), evidence_digest(b)],
                             as_of="2026-12-10")
    assert report["rows"][1]["pricing"]["status"] == "available"
    assert report["performance_comparable_groups"] == [] or mismatch == "currency"
    assert assess((a, b), (binding(a), binding(b, B))).decision.route == A
    assert_blocked(assess((b,), (binding(b, B),)))


def test_operator_attested_cohort_still_not_real_verified():
    a = row(evidence_kind="operator-attested", source="https://models.example.invalid/docs")
    cohort = replace(COMPARISON, evidence_kind="operator-attested")
    assert assess((a,), (binding(a),), comparison=cohort).status == "selected"
    assert_blocked(assess((a,), (binding(a),)))  # no mixing into synthetic cohort


@pytest.mark.parametrize("bad", ["expired", "future", "digest", "duplicate", "binding_digest"])
def test_unverified_expired_or_ambiguous_snapshot_is_never_rankable(bad):
    a = row()
    rows = (a,)
    approved = [evidence_digest(a)]
    cfg = binding(a)
    if bad == "expired":
        assert_blocked(assess(rows, (cfg,), as_of="2027-01-01"))
        return
    if bad == "future":
        assert_blocked(assess(rows, (cfg,), as_of="2026-11-30"))
        return
    if bad == "digest":
        a["pricing"]["input_per_m"] = "0"
        cfg = binding(a)
    elif bad == "duplicate":
        rows = (a, deepcopy(a))
    else:
        cfg = replace(cfg, evidence_sha256="f" * 64)
    assert_blocked(assess(rows, (cfg,), approved_digests=approved))


@pytest.mark.parametrize("change", [
    {"usable": None}, {"usable": False}, {"usable": 1},
    {"max_context_tokens": None}, {"max_context_tokens": 1499},
    {"max_context_tokens": True}, {"vision_permitted": False},
    {"vision_permitted": None}, {"tools_permitted": False}, {"tools_permitted": None},
    {"pricing_mode": None}, {"pricing_mode": "per_call"}, {"currency": "USD"},
    {"input_per_m": None}, {"input_per_m": True}, {"input_per_m": "1.25"},
    {"input_per_m": Decimal("NaN")}, {"input_per_m": Decimal("Infinity")},
    {"input_per_m": Decimal("0")}, {"output_per_m": Decimal("4.999")},
    {"endpoint": "https://models.example.invalid/v1/"},
    {"region": "other-example"}, {"route": replace(A, model="MODEL-A")},
    {"route": replace(A, config_revision="rev-stale")},
    {"route": replace(A, paid_by="user")},
    {"route": replace(A, owner="bob")},
])
def test_configuration_intersection_and_exact_route_identity_never_invent_permission(change):
    a = row()
    assert_blocked(assess((a,), (binding(a, **change),)))


def test_measured_context_and_vision_cannot_be_exceeded_by_configuration():
    a = row()
    a["capabilities"]["max_context_tokens"] = 1499
    assert_blocked(assess((a,), (binding(a, max_context_tokens=99999),)))
    a["capabilities"]["max_context_tokens"] = 1500
    a["capabilities"]["vision"] = False
    assert_blocked(assess((a,), (binding(a, vision_permitted=True),)))
    assert assess((a,), (binding(a),), req=request(require_vision=False)).status == "selected"


def test_unknown_optional_capability_not_invented_but_not_required():
    a = row()
    a["capabilities"] = {"method": "measured", "max_context_tokens": 1500}
    assert_blocked(assess((a,), (binding(a),)))
    assert assess((a,), (binding(a),), req=request(require_vision=False, require_tools=False)).status == "selected"


@pytest.mark.parametrize("pricing", [None, {"mode": "per_call"}, {"mode": "token", "tier": "subscription"}])
def test_missing_or_complex_evidence_price_remains_unknown_even_if_configured(pricing):
    a = row(pricing=pricing)
    # Explicit configured rates cannot substitute for unknown reviewed rates.
    cfg = binding(a, pricing_mode="token", currency="CNY", input_per_m=0, output_per_m=0)
    assert_blocked(assess((a,), (cfg,)))


def test_zero_price_distinct_from_unknown_and_strict_budget():
    a = row()
    assert_blocked(assess((a,), (binding(a),), req=request(max_cost="0.003749999")))
    assert assess((a,), (binding(a),), req=request(max_cost="0.00375")).status == "selected"
    a["pricing"].update(input_per_m="0", output_per_m="0")
    assert assess((a,), (binding(a),), req=request(max_cost="0")).decision.estimated_cost == 0
    assert_blocked(assess((a,), (binding(a, input_per_m=None),), req=request(max_cost="0")))


def test_duplicate_binding_is_refused_even_if_other_binding_has_no_valid_snapshot():
    a = row()
    assert_blocked(assess((a,), (binding(a), binding(a, evidence_sha256="f" * 64))))
    assert_blocked(assess((a,), (binding(a), binding(a, route=replace(A, config_revision="rev-new")))))
    # An invisible route does not obtain eligibility or count as the owner's route.
    assert assess((a,), (binding(a), binding(a, route=replace(A, owner="bob")))).decision.route == A


def test_independent_approval_and_unknown_pool_do_not_trigger_default():
    a = row()
    assert_blocked(assess((a,), (binding(a),), approved_digests=[]))
    assert_blocked(assess((a,), (binding(a),), req=request(approved_routes=())))
    assert_blocked(assess((a,), (binding(a),), req=request(approved_routes=(B,))))


@pytest.mark.parametrize("changes", [
    {"comparison": None}, {"comparison": replace(COMPARISON, fixture_sha256="bad")},
    {"comparison": replace(COMPARISON, observed_on="unknown")},
    {"as_of": "invalid"}, {"max_age_days": -1}, {"approved_digests": "self"},
])
def test_malformed_offline_policy_fails_closed(changes):
    a = row()
    assert_blocked(assess((a,), (binding(a),), **changes))


def test_freshness_exact_day_boundary():
    a = row()
    cfg = binding(a)
    assert assess((a,), (cfg,), as_of="2026-12-31").status == "selected"
    assert_blocked(assess((a,), (cfg,), as_of="2027-01-01"))
    assert assess((a,), (cfg,), as_of="2026-12-01", max_age_days=0).status == "selected"
    assert_blocked(assess((a,), (cfg,), as_of="2026-12-02", max_age_days=0))


def test_malformed_binding_and_unreviewed_id_never_gain_route():
    a = row()
    assert_blocked(assess((a,), ({"route": A},)))
    assert_blocked(assess((a,), (binding(a, route=replace(A, provider_id="other")),)))
    assert_blocked(assess((a,), (binding(a, route=replace(A, model=[])),)))
    assert_blocked(assess((a,), (binding(a),) * 201))
