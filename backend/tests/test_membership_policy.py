"""Synthetic plan-policy tests without real subscriptions or provider calls."""
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone
import unittest

from app.core.membership_policy import Entitlement, EntitlementDecision, evaluate


class MembershipPolicyTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 31, tzinfo=timezone.utc)
        self.plan = Entitlement("owner-a", "synthetic-plan", "revision-1", "active",
            self.now, self.now + timedelta(days=30), {"p1", "p2"}, {"chat", "tools"})

    def check(self, **kw):
        return evaluate(**dict(dict(owner_id="owner-a", provider_id="p1",
            capability="chat", existing_access=True, entitlement=self.plan, now=self.now), **kw))

    def test_active_and_trial_eligible(self):
        self.assertEqual(self.check(), EntitlementDecision(True, "eligible", "revision-1"))
        self.assertTrue(self.check(entitlement=replace(self.plan, state="trial")).allowed)

    def test_existing_access_denial_cannot_be_overridden(self):
        self.assertEqual(self.check(existing_access=False),
                         EntitlementDecision(False, "existing_access_denied"))
        with self.assertRaises(ValueError):
            self.check(existing_access=1)

    def test_not_granted_by_default_and_owner_mismatch_not_disclosed(self):
        expected = EntitlementDecision(False, "entitlement_unavailable")
        self.assertEqual(self.check(entitlement=None), expected)
        self.assertEqual(self.check(owner_id="owner-b"), expected)

    def test_revoked_expired_pending_denied_even_with_later_end(self):
        for state in ("revoked", "expired", "pending"):
            with self.subTest(state=state):
                self.assertEqual(self.check(entitlement=replace(self.plan, state=state)).reason,
                                 "entitlement_inactive")

    def test_start_inclusive_end_exclusive_across_timezone(self):
        self.assertTrue(self.check(now=self.now).allowed)
        self.assertFalse(self.check(now=self.now-timedelta(microseconds=1)).allowed)
        self.assertFalse(self.check(now=self.plan.valid_until).allowed)
        t = self.plan.valid_until.astimezone(timezone(timedelta(hours=8))) - timedelta(microseconds=1)
        self.assertTrue(self.check(now=t).allowed)

    def test_exact_requested_provider_and_capability_no_fallback(self):
        self.assertTrue(self.check(provider_id="p2", capability="tools").allowed)
        self.assertEqual(self.check(provider_id="p3").reason, "provider_not_in_plan")
        self.assertEqual(self.check(capability="memory_export").reason, "capability_not_in_plan")

    def test_mutating_input_does_not_change_snapshot(self):
        providers = {"p1"}
        p = replace(self.plan, providers=providers)
        providers.add("p3")
        self.assertFalse(self.check(entitlement=p, provider_id="p3").allowed)
        with self.assertRaises(FrozenInstanceError):
            p.plan_id = "other"

    def test_explicit_clock_keys_and_validity(self):
        for update in ({"state":"unknown"}, {"owner_id":""}, {"revision":""},
                       {"valid_until":self.now}, {"valid_from":self.now.replace(tzinfo=None)},
                       {"providers":"p1"}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                replace(self.plan, **update)
        with self.assertRaises(ValueError):
            self.check(now=self.now.replace(tzinfo=None))
        with self.assertRaises(ValueError):
            self.check(provider_id="")

    def test_empty_entitlement_denies_exact_provider(self):
        self.assertFalse(self.check(entitlement=replace(self.plan, providers=set())).allowed)
        self.assertFalse(self.check(entitlement=replace(self.plan, capabilities=set())).allowed)
