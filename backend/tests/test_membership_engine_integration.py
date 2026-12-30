"""Isolated contract tests across membership, allowance and cost evidence.

This is a synthetic caller, not an installed dispatch gate or real payment.
No actual model request, account, fee, production store or entitlement grant.
"""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.core.cost_basis import from_receipt
from app.core.cost_evidence_store import CostEvidenceStore
from app.core.membership_policy import Entitlement, evaluate
from app.core.membership_store import EntitlementStore
from app.core.quota_journal import QuotaJournal, ReservationConflict


class MembershipEngineIntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "synthetic.sqlite"
        self.memberships = EntitlementStore(self.path)
        self.quota = QuotaJournal(self.path)
        self.costs = CostEvidenceStore(self.path)
        self.now = datetime(2026,12,31,tzinfo=timezone.utc)
        plan = Entitlement("a","synthetic-plan","r1","active",self.now,
            self.now+timedelta(days=30), {"p1"}, {"chat"})
        self.memberships.replace(entitlement=plan,expected_revision=None)

    def eligible(self, owner="a", acl=True):
        return evaluate(owner_id=owner, provider_id="p1", capability="chat",
            now=self.now, existing_access=acl, entitlement=self.memberships.current(owner_id=owner))

    def reserve(self, owner="a", receipt="call1", period="p1"):
        return self.quota.reserve(owner=owner,period=period,receipt=receipt,limit=10,estimate=4)

    def cost(self, receipt, owner="a", identifier="call1"):
        return from_receipt(receipt_id=identifier, owner_id=owner, provider_id="p1",
            paid_by="operator",price_revision="synthetic-tariff",
            pricing=dict(mode="token",currency="CNY",input_per_m=1,output_per_m=4),receipt=receipt)

    def test_successful_synthetic_flow_persists_once_and_replays_do_not_redispatch(self):
        self.assertTrue(self.eligible().allowed)
        self.assertEqual(self.reserve(),"reserved")
        basis=self.cost(dict(prompt_tokens=3,completion_tokens=2,total_tokens=5))
        self.assertEqual(self.costs.record(basis),"recorded")
        self.assertEqual(self.quota.finish(owner="a",period="p1",receipt="call1",actual=5),"settled")
        self.assertEqual(self.reserve(),"duplicate_settled")
        self.assertEqual(self.costs.record(basis),"duplicate")
        self.assertEqual(self.quota.finish(owner="a",period="p1",receipt="call1",actual=5),"duplicate_settled")
        self.assertEqual(self.quota.snapshot(owner="a",period="p1").used,5)
        self.assertEqual(self.costs.read_for_owner(owner_id="a",receipt_id="call1"),basis)

    def test_denied_before_reservation_and_no_cross_owner_effect(self):
        self.assertFalse(self.eligible(acl=False).allowed)
        self.assertFalse(self.eligible(owner="b").allowed)
        self.assertIsNone(self.quota.snapshot(owner="a",period="p1"))
        self.assertIsNone(self.quota.snapshot(owner="b",period="p1"))
        self.assertIsNone(self.costs.read_for_owner(owner_id="b",receipt_id="call1"))

    def test_revoked_after_reserve_before_synthetic_dispatch_release_only(self):
        self.assertTrue(self.eligible().allowed)
        self.reserve()
        current=self.memberships.current(owner_id="a")
        self.memberships.replace(entitlement=replace(current,revision="r2",state="revoked"),
                                 expected_revision="r1")
        self.assertFalse(self.eligible().allowed)
        self.assertEqual(self.quota.finish(owner="a",period="p1",receipt="call1",
                                          cancelled_before_dispatch=True),"released")
        self.assertEqual(self.quota.snapshot(owner="a",period="p1").remaining,10)
        self.assertIsNone(self.costs.read_for_owner(owner_id="a",receipt_id="call1"))
        self.assertEqual(self.reserve(),"duplicate_released")

    def test_unknown_receipt_never_creates_zero_cost_or_releases_hold(self):
        self.reserve()
        basis=self.cost(None)
        self.assertEqual((basis.status,basis.amount),("unknown_usage",None))
        self.costs.record(basis)
        self.assertEqual(self.quota.finish(owner="a",period="p1",receipt="call1"),"held")
        self.assertEqual(self.quota.snapshot(owner="a",period="p1").held,4)
        with self.assertRaises(ReservationConflict):
            self.reserve(period="p2")
        self.assertIsNone(self.costs.read_for_owner(owner_id="a",receipt_id="call1").amount)
