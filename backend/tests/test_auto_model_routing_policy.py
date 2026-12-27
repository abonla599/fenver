"""Offline policy candidate tests: no providers store, network, or paid calls."""
import unittest
from dataclasses import replace
from fractions import Fraction
from itertools import permutations

from app.core.auto_model_routing_policy import (
    AutoRouteRequest,
    CandidateEvidence,
    RouteIdentity,
    choose_automatic_route,
    validate_bound_route,
)

A = RouteIdentity("p-a", "model-A", "rev-a", "", "operator")
B = RouteIdentity("p-b", "model-B", "rev-b", "alice", "operator")
C = RouteIdentity("p-c", "model-C", "rev-c", "bob", "operator")


def candidate(route=A, **changes):
    return replace(CandidateEvidence(
        route=route, usable=True, supports_vision=True, supports_tools=True,
        max_context_tokens=4096, pricing_mode="token", currency="CNY",
        input_per_m=1, output_per_m=4, latency_ms=200,
    ), **changes)


def request(**changes):
    return replace(AutoRouteRequest(
        owner="alice", automatic=True, approved_routes=(A, B),
        paid_by="operator", currency="CNY", max_cost="0.01",
        input_tokens_bound=1000, output_tokens_bound=500,
        require_vision=True, require_tools=True,
    ), **changes)


class AutoRoutingTests(unittest.TestCase):
    def assert_blocked(self, req, candidates):
        result = choose_automatic_route(req, candidates)
        self.assertEqual(result.status, "blocked")
        self.assertIsNone(result.decision)

    def test_default_manual_and_explicit_selection_do_not_read_candidates(self):
        def forbidden():
            raise AssertionError("manual selection must not rank evidence")
            yield
        for req in (AutoRouteRequest(owner="alice"),
                    request(automatic=False),
                    request(automatic="true"),
                    request(explicit_provider_id="p-b"),
                    request(explicit_legacy_model="model-B"),
                    request(explicit_provider_id=0)):
            with self.subTest(req=req):
                result = choose_automatic_route(req, forbidden())
                self.assertEqual(result.status, "manual")
                self.assertIsNone(result.decision)

    def test_cost_first_then_latency_and_exact_id_tie_break_deterministic(self):
        slower_cheap = candidate(A, latency_ms=900)
        faster_expensive = candidate(B, output_per_m=5, latency_ms=100)
        for order in permutations((slower_cheap, faster_expensive)):
            result = choose_automatic_route(request(), order)
            self.assertEqual(result.status, "selected")
            self.assertEqual(result.decision.route, A)
            self.assertEqual(result.decision.estimated_cost, Fraction(3, 1000))
        result = choose_automatic_route(request(), (candidate(A), candidate(B, latency_ms=100)))
        self.assertEqual(result.decision.route, B)
        result = choose_automatic_route(request(), (candidate(B), candidate(A)))
        self.assertEqual(result.decision.route, A)

    def test_no_cross_owner_unknown_config_or_payer_change(self):
        other_payer = replace(B, paid_by="user")
        stale = replace(B, config_revision="different")
        for invalid in (C, other_payer, stale, replace(B, model="model-b")):
            self.assert_blocked(request(approved_routes=(A, B)), (candidate(invalid),))
        # A wrong-owner identity in the supplied allow-list is still rejected.
        self.assert_blocked(request(approved_routes=(C,)), (candidate(C),))
        self.assert_blocked(request(approved_routes=(other_payer,)), (candidate(other_payer),))
        self.assert_blocked(request(owner=""), (candidate(A),))
        self.assert_blocked(request(approved_routes=()), (candidate(A),))
        self.assertEqual(
            choose_automatic_route(request(), (candidate(C, input_per_m=0), candidate(B))).decision.route,
            B,
        )

    def test_required_capabilities_fail_closed(self):
        for changes in (
            {"supports_vision": None}, {"supports_vision": False},
            {"supports_vision": "yes"}, {"supports_tools": None},
            {"supports_tools": False}, {"usable": None}, {"usable": 1},
            {"max_context_tokens": None}, {"max_context_tokens": 1499},
            {"max_context_tokens": True},
        ):
            with self.subTest(changes=changes):
                self.assert_blocked(request(), (candidate(A, **changes),))
        # Unknown optional capability is not invented; task does not require it.
        self.assertEqual(choose_automatic_route(
            request(require_vision=False, require_tools=False),
            (candidate(supports_vision=None, supports_tools=None, max_context_tokens=1500),),
        ).decision.route, A)

    def test_cost_currency_price_latency_evidence_fail_closed(self):
        for changes in (
            {"input_per_m": None}, {"output_per_m": None}, {"input_per_m": True},
            {"input_per_m": float("nan")}, {"input_per_m": float("inf")},
            {"output_per_m": -1}, {"input_per_m": "1"}, {"currency": "USD"},
            {"pricing_mode": "per_call"}, {"pricing_mode": None},
            {"latency_ms": None}, {"latency_ms": float("inf")},
            {"latency_ms": -1}, {"latency_ms": True},
        ):
            with self.subTest(changes=changes):
                self.assert_blocked(request(), (candidate(A, **changes),))
        for changes in (
            {"max_cost": None}, {"max_cost": "-1"}, {"max_cost": "nan"},
            {"max_cost": True}, {"max_cost": "1e-1000000000"}, {"currency": ""}, {"paid_by": None},
            {"input_tokens_bound": True}, {"output_tokens_bound": 0},
            {"input_tokens_bound": -1}, {"require_tools": "true"},
        ):
            with self.subTest(changes=changes):
                self.assert_blocked(request(**changes), (candidate(),))
        self.assert_blocked(request(max_cost="0.0029999999"), (candidate(),))
        self.assertEqual(
            choose_automatic_route(request(max_cost="0.003"), (candidate(),)).status,
            "selected",
        )
        # Explicit zero prices are known zero; unknown rates are not free.
        result = choose_automatic_route(request(max_cost="0"), (candidate(input_per_m=0, output_per_m=0),))
        self.assertEqual(result.decision.estimated_cost, Fraction(0))

    def test_no_expensive_fallback_or_ambiguous_duplicate(self):
        cheap = candidate(A, usable=False)
        pricey = candidate(B, input_per_m=100)
        self.assert_blocked(request(), (cheap, pricey))
        self.assert_blocked(request(), (candidate(A), candidate(A, input_per_m=0)))
        conflict = replace(A, config_revision="rev2")
        self.assert_blocked(request(approved_routes=(A, conflict)), (candidate(A), candidate(conflict)))
        self.assert_blocked(request(), (candidate(A), candidate(conflict)))
        payer_change = replace(A, paid_by="user")
        self.assert_blocked(request(approved_routes=(A, payer_change)), (candidate(A),))
        self.assert_blocked(request(), (candidate(A), candidate(payer_change)))

    def test_continuation_only_confirms_bound_route_never_reselects(self):
        initial = choose_automatic_route(request(), (candidate(A), candidate(B))).decision
        self.assertIsNotNone(initial)
        for phase in ("running", "resume", "replay", "retry", "unexpected"):
            self.assert_blocked(request(phase=phase), (candidate(B, input_per_m=0),))
        self.assertTrue(validate_bound_route(initial, owner="alice", current=A, approved_routes=(A,B)))
        for owner, current, allowed in (
            ("bob", A, (A,)), ("alice", B, (A,B)), ("alice", None, (A,B)),
            ("alice", A, (B,)), ("alice", replace(A, model="model-a"), (A,)),
            ("alice", replace(A, config_revision="new"), (A,)),
        ):
            self.assertFalse(validate_bound_route(initial, owner=owner, current=current, approved_routes=allowed))
        self.assertEqual(initial.route, A)

    def test_pure_selection_repeatedly_has_no_side_effects_or_input_mutation(self):
        req = request()
        originals = (candidate(), candidate(B))
        self.assertEqual(
            choose_automatic_route(req, originals),
            choose_automatic_route(req, list(reversed(originals))),
        )
        self.assertEqual(req, request())
        self.assertEqual(originals, (candidate(), candidate(B)))
        self.assert_blocked(request(), ())


if __name__ == "__main__":
    unittest.main()
