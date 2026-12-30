"""Synthetic payment order transition tests; never contact a merchant."""
from dataclasses import replace
import unittest

from app.core.payment_order_policy import SandboxOrder, SandboxReceipt, classify


class SandboxOrderPolicyTests(unittest.TestCase):
    def setUp(self):
        self.order=SandboxOrder("order1","owner-a","synthetic-provider","CNY",1250)
        self.receipt=SandboxReceipt("event1","order1","synthetic-provider","capture","CNY",1250,"tx1")

    def classify(self,order=None,**kwargs):
        return classify(order or self.order,replace(self.receipt,**kwargs))

    def test_capture_and_full_refund(self):
        paid=self.classify()
        self.assertEqual((paid.snapshot.state,paid.reason),("captured","capture_recorded"))
        refund=self.classify(paid.snapshot,kind="refund")
        self.assertEqual((refund.snapshot.state,refund.reason),("refunded","refund_recorded"))
        self.assertEqual(self.classify(refund.snapshot,kind="refund").reason,"already_refunded")
        self.assertEqual(self.order.state,"pending")

    def test_duplicate_capture_does_not_change_snapshot(self):
        paid=self.classify().snapshot
        self.assertEqual(self.classify(paid).snapshot,paid)
        self.assertEqual(self.classify(paid).reason,"already_captured")

    def test_cancel_before_capture_late_capture_goes_to_review(self):
        cancelled=self.classify(kind="cancel").snapshot
        self.assertEqual(cancelled.state,"cancelled")
        self.assertEqual(self.classify(cancelled,kind="cancel").reason,"already_cancelled")
        late=self.classify(cancelled)
        self.assertEqual((late.snapshot.state,late.reason),("review_required","unexpected_lifecycle"))
        self.assertEqual(self.classify(late.snapshot).reason,"reconciliation_required")

    def test_inconsistent_amount_currency_and_partial_refund_hold(self):
        for changes in ({"currency":"USD"},{"amount_minor":1249}):
            with self.subTest(changes=changes):
                result=self.classify(**changes)
                self.assertEqual((result.snapshot.state,result.reason),
                                 ("review_required","amount_or_currency_mismatch"))
        paid=self.classify().snapshot
        self.assertEqual(self.classify(paid,kind="refund",amount_minor=50).snapshot.state,
                         "review_required")

    def test_different_order_or_provider_cannot_mutate(self):
        for changes in ({"order_id":"order2"},{"provider":"different"}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                self.classify(**changes)
        self.assertEqual(self.order.state,"pending")

    def test_transaction_mismatch_and_early_refund_hold(self):
        paid=self.classify().snapshot
        self.assertEqual(self.classify(paid,transaction_id="tx2").reason,"transaction_mismatch")
        self.assertEqual(self.classify(kind="refund").snapshot.state,"review_required")

    def test_invalid_order_or_receipt_rejected(self):
        for amount in (0,-1,True,1.5,"1250",2**63):
            with self.subTest(amount=amount),self.assertRaises(ValueError):
                replace(self.receipt,amount_minor=amount)
        with self.assertRaises(ValueError):
            replace(self.order,state="captured")
        with self.assertRaises(ValueError):
            replace(self.receipt,kind="unknown")
        with self.assertRaises(ValueError):
            replace(self.order,currency="cny")
