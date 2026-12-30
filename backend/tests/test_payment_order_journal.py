from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.core.payment_order_policy import SandboxOrder,SandboxReceipt
from app.core.payment_order_journal import SandboxOrderJournal,OrderEvidenceConflict


class SandboxOrderJournalTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"sandbox.sqlite"
        self.journal=SandboxOrderJournal(self.path)
        self.order=SandboxOrder("o1","a","synthetic","CNY",1250)
        self.event=SandboxReceipt("e1","o1","synthetic","capture","CNY",1250,"tx1")
        self.journal.create(self.order)

    def read(self,owner="a",order="o1"):
        return self.journal.read_for_owner(owner_id=owner,order_id=order)

    def test_concurrent_capture_exact_replay_is_one_event(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(lambda _:self.journal.record(self.event).reason,range(16)))
        self.assertEqual(results.count("capture_recorded"),1)
        self.assertEqual(results.count("duplicate_event"),15)
        self.assertEqual(self.read().state,"captured")

    def test_refund_then_old_capture_replay_does_not_restore_paid_state(self):
        self.journal.record(self.event)
        self.journal.record(replace(self.event,event_id="e2",kind="refund"))
        self.journal=SandboxOrderJournal(self.path)
        self.assertEqual(self.read().state,"refunded")
        result=self.journal.record(self.event)
        self.assertEqual((result.snapshot.state,result.reason),("refunded","duplicate_event"))

    def test_idempotent_order_creation_and_conflicting_receipt(self):
        self.assertEqual(self.journal.create(self.order),"duplicate")
        self.journal.record(self.event)
        self.assertEqual(self.journal.create(self.order),"duplicate")
        with self.assertRaises(OrderEvidenceConflict):
            self.journal.create(replace(self.order,owner_id="b"))
        with self.assertRaises(OrderEvidenceConflict):
            self.journal.record(replace(self.event,amount_minor=999))
        self.assertEqual(self.read().state,"captured")

    def test_same_transaction_cannot_claim_different_order(self):
        self.journal.record(self.event)
        self.journal.create(replace(self.order,order_id="o2",owner_id="b"))
        result=self.journal.record(replace(self.event,event_id="e2",order_id="o2"))
        self.assertEqual((result.snapshot.state,result.reason),
                         ("review_required","transaction_already_bound"))
        self.assertEqual(self.read().state,"captured")
        self.assertIsNone(self.read("a","o2"))
        self.assertEqual(self.read("b","o2").state,"review_required")

    def test_mismatched_or_out_of_order_event_is_review_not_paid(self):
        result=self.journal.record(replace(self.event,kind="refund"))
        self.assertEqual(result.snapshot.state,"review_required")
        result=self.journal.record(replace(self.event,event_id="e2"))
        self.assertEqual(result.snapshot.state,"review_required")
        self.assertEqual(self.journal.record(self.event.__class__(
            "e1","o1","synthetic","refund","CNY",1250,"tx1")).reason,"duplicate_event")

    def test_ambiguous_transaction_cannot_be_reused_for_another_order(self):
        self.assertEqual(self.journal.record(replace(self.event,amount_minor=999)).snapshot.state,
                         "review_required")
        self.journal.create(replace(self.order,order_id="o2",owner_id="b"))
        self.assertEqual(self.journal.record(replace(self.event,event_id="e2",order_id="o2")).reason,
                         "transaction_already_bound")
        self.assertEqual(self.read("b","o2").state,"review_required")

    def test_unknown_order_and_wrong_provider_do_not_mutate(self):
        for event in (replace(self.event,order_id="missing"),replace(self.event,provider="other")):
            with self.subTest(event=event),self.assertRaises(OrderEvidenceConflict):
                self.journal.record(event)
        self.assertEqual(self.read().state,"pending")
        self.assertIsNone(self.read("b"))
