"""Synthetic only: no application server, model dispatch or live account."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.core.cost_evidence_store import CostEvidenceStore, ReceiptConflict
from app.core.membership_policy import Entitlement
from app.core.membership_store import EntitlementStore
from app.core.membership_sandbox_run import SandboxRequest, SandboxRunCoordinator, RunConflict
from app.core.quota_journal import QuotaJournal, ReservationConflict


class SandboxRunTest(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"isolated.sqlite"
        self.memberships=EntitlementStore(self.path)
        self.quota=QuotaJournal(self.path)
        self.cost=CostEvidenceStore(self.path)
        self.runs=SandboxRunCoordinator(self.path)
        self.now=datetime(2026,12,31,tzinfo=timezone.utc)
        self.entitlement=Entitlement("a","synthetic","r1","active",self.now,
            self.now+timedelta(days=1),{"p"},{"chat"})
        self.memberships.replace(entitlement=self.entitlement,expected_revision=None)
        self.request=SandboxRequest("a","ref","period","p","chat",10,4,"operator","price1",
            {"mode":"token","currency":"CNY","input_per_m":1,"output_per_m":4})
        self.usage=dict(prompt_tokens=3,completion_tokens=2,total_tokens=5)

    def reserve(self,request=None,acl=True):
        return self.runs.reserve(request or self.request,existing_access=acl,now=self.now)

    def claim(self,acl=True):
        return self.runs.claim(owner="a",receipt="ref",existing_access=acl,now=self.now)

    def observe(self,usage=True,actual=5,provider="p"):
        return self.runs.observe(owner="a",receipt="ref",provider=provider,
            usage=self.usage if usage else None,actual_units=actual)

    def test_flow_and_terminal_replay(self):
        self.assertEqual(self.reserve(),"reserved")
        self.assertEqual(self.claim(),"claimed")
        self.assertEqual(self.observe(),"settled")
        self.assertEqual(self.reserve(),"duplicate_settled")
        self.assertEqual(self.claim(),"duplicate_settled")
        self.assertEqual(self.observe(),"duplicate_settled")
        self.assertEqual(self.quota.snapshot(owner="a",period="period").used,5)
        self.assertEqual(self.cost.read_for_owner(owner_id="a",receipt_id="ref").status,"priced")

    def test_before_admission_denied_no_quota(self):
        self.assertEqual(self.reserve(acl=False),"existing_access_denied")
        self.assertIsNone(self.quota.snapshot(owner="a",period="period"))
        self.assertEqual(self.reserve(replace(self.request,owner="b")),"entitlement_unavailable")
        self.assertIsNone(self.runs.read_for_owner(owner="b",receipt="ref"))

    def test_revocation_or_revision_change_before_claim_releases(self):
        self.reserve()
        self.memberships.replace(entitlement=replace(self.entitlement,state="revoked",revision="r2"),
            expected_revision="r1")
        self.assertEqual(self.claim(),"released")
        self.assertEqual(self.quota.snapshot(owner="a",period="period").remaining,10)
        self.assertEqual(self.claim(),"duplicate_released")

    def test_concurrent_claim_once(self):
        self.reserve()
        with ThreadPoolExecutor(max_workers=8) as pool:
            values=list(pool.map(lambda _:self.claim(),range(16)))
        self.assertEqual(values.count("claimed"),1)
        self.assertEqual(values.count("duplicate_claimed"),15)

    def test_unknown_survives_reopen_and_recovers_without_redispatch(self):
        self.reserve()
        self.claim()
        self.runs=SandboxRunCoordinator(self.path)
        self.assertEqual(self.claim(),"duplicate_claimed")
        self.assertEqual(self.observe(usage=False,actual=None),"held")
        self.assertEqual(self.runs.read_for_owner(owner="a",receipt="ref"),"unknown")
        self.assertEqual(self.quota.snapshot(owner="a",period="period").held,4)
        self.assertIsNone(self.cost.read_for_owner(owner_id="a",receipt_id="ref"))
        self.runs=SandboxRunCoordinator(self.path)
        self.assertEqual(self.claim(),"duplicate_unknown")
        self.assertEqual(self.observe(),"settled")

    def test_cancel_before_vs_after_claim(self):
        self.reserve()
        self.assertEqual(self.runs.cancel(owner="a",receipt="ref"),"released")
        self.assertEqual(self.claim(),"duplicate_released")
        with self.assertRaises(RunConflict):
            self.observe()
        distinct=replace(self.request,receipt="ref2")
        self.reserve(distinct)
        self.runs.claim(owner="a",receipt="ref2",existing_access=True,now=self.now)
        with self.assertRaises(RunConflict):
            self.runs.cancel(owner="a",receipt="ref2")

    def test_atomic_rollback_on_invalid_quota_settlement(self):
        self.reserve()
        self.claim()
        with self.assertRaises(ValueError):
            self.observe(actual=-1)
        self.assertIsNone(self.cost.read_for_owner(owner_id="a",receipt_id="ref"))
        self.assertEqual(self.runs.read_for_owner(owner="a",receipt="ref"),"claimed")
        self.assertEqual(self.quota.snapshot(owner="a",period="period").held,4)
        self.assertEqual(self.observe(),"settled")

    def test_wrong_provider_and_conflicting_outcome(self):
        self.reserve()
        self.claim()
        with self.assertRaises(RunConflict):
            self.observe(provider="other")
        self.observe()
        with self.assertRaises(ReservationConflict):
            self.observe(actual=6)
        with self.assertRaises(RunConflict):
            self.observe(usage=False)
        self.usage=dict(prompt_tokens=4,completion_tokens=2,total_tokens=6)
        with self.assertRaises(ReceiptConflict):
            self.observe()
        self.assertEqual(self.quota.snapshot(owner="a",period="period").used,5)

    def test_immutable_request_and_no_foreign_receipt_reuse(self):
        self.reserve()
        with self.assertRaises(RunConflict):
            self.reserve(replace(self.request,period="other"))
        with self.assertRaises(RunConflict):
            self.runs.claim(owner="b",receipt="ref",existing_access=True,now=self.now)
        self.assertIsNone(self.cost.read_for_owner(owner_id="b",receipt_id="ref"))

    def test_concurrent_settle_once(self):
        self.reserve()
        self.claim()
        with ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(lambda _:self.observe(),range(16)))
        self.assertEqual(results.count("settled"),1)
        self.assertEqual(results.count("duplicate_settled"),15)

    def test_price_snapshot_is_not_rewritten(self):
        self.reserve()
        self.request.pricing["input_per_m"]=999
        with self.assertRaises(RunConflict):
            self.reserve()
        self.claim()
        self.observe()
        self.assertEqual(str(self.cost.read_for_owner(owner_id="a",receipt_id="ref").input_per_m),"1")

    def test_parallel_reservations_are_bounded_by_shared_limit(self):
        requests=[replace(self.request,receipt=f"r{i}") for i in range(8)]
        with ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(self.reserve,requests))
        self.assertEqual(results.count("reserved"),2)
        self.assertEqual(results.count("exhausted"),6)
        self.assertEqual(self.quota.snapshot(owner="a",period="period").held,8)

    def test_unknown_price_is_not_zero_cost(self):
        request=replace(self.request,pricing=None,price_revision=None)
        self.assertEqual(self.reserve(request),"reserved")
        self.claim()
        self.assertEqual(self.observe(),"settled")
        basis=self.cost.read_for_owner(owner_id="a",receipt_id="ref")
        self.assertEqual((basis.status,basis.amount),("unknown_price",None))

    def test_invalid_pricing_rejected_before_reservation(self):
        request=replace(self.request,pricing={"mode":"token","currency":"CNY","input_per_m":-1})
        with self.assertRaises(ValueError):
            self.reserve(request)
        self.assertIsNone(self.quota.snapshot(owner="a",period="period"))

    def test_acl_changed_releases_before_claim(self):
        self.reserve()
        self.assertEqual(self.claim(acl=False),"released")
        self.assertEqual(self.quota.snapshot(owner="a",period="period").remaining,10)

    def test_atomic_rollback_when_legacy_quota_has_conflicting_terminal_evidence(self):
        self.reserve()
        self.claim()
        # Isolated fault injection: a separate legacy path settled a different value.
        self.quota.finish(owner="a",period="period",receipt="ref",actual=2)
        with self.assertRaises(ReservationConflict):
            self.observe()
        self.assertIsNone(self.cost.read_for_owner(owner_id="a",receipt_id="ref"))
        self.assertEqual(self.runs.read_for_owner(owner="a",receipt="ref"),"claimed")
        self.assertEqual(self.quota.snapshot(owner="a",period="period").used,2)
