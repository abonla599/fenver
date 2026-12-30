"""Isolated SQLite evidence, no live usage data, balances or payments."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.core.cost_basis import from_receipt
from app.core.cost_evidence_store import CostEvidenceStore, ReceiptConflict


class CostEvidenceStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "synthetic.sqlite"
        self.store = CostEvidenceStore(self.path)
        self.basis = from_receipt(
            receipt_id="r1", owner_id="a", provider_id="p", paid_by="operator",
            price_revision="1", pricing=dict(mode="token", currency="CNY",
                input_per_m=0.125, output_per_m=4.25),
            receipt=dict(prompt_tokens=17, completion_tokens=11, total_tokens=28))

    def read(self, owner="a"):
        return self.store.read_for_owner(owner_id=owner, receipt_id="r1")

    def test_idempotent_exact_replay_and_restart_readback(self):
        self.assertEqual(self.store.record(self.basis), "recorded")
        self.assertEqual(self.store.record(self.basis), "duplicate")
        self.store = CostEvidenceStore(self.path)
        self.assertEqual(self.read(), self.basis)

    def test_conflict_does_not_overwrite_prior_amount_or_price_revision(self):
        self.store.record(self.basis)
        for changed in (replace(self.basis, amount=self.basis.amount * 2),
                        replace(self.basis, price_revision="2"),
                        replace(self.basis, paid_by="user")):
            with self.subTest(changed=changed), self.assertRaises(ReceiptConflict):
                self.store.record(changed)
            self.assertEqual(self.read(), self.basis)

    def test_owner_isolation(self):
        self.store.record(self.basis)
        self.assertIsNone(self.read("b"))
        different_owner = replace(self.basis, owner_id="b")
        self.assertEqual(self.store.record(different_owner), "recorded")
        self.assertEqual(self.read("b"), different_owner)
        self.assertEqual(self.read(), self.basis)
        with self.assertRaises(ValueError):
            self.read("")

    def test_unknown_is_not_a_zero_amount(self):
        unknown = replace(self.basis, status="unknown_usage", amount=None,
                          prompt_tokens=None, completion_tokens=None)
        self.store.record(unknown)
        self.assertIsNone(self.read().amount)
        self.assertEqual(self.read().status, "unknown_usage")
        with self.assertRaises(ReceiptConflict):
            self.store.record(self.basis)

    def test_parallel_exact_receipts_one_insert(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: self.store.record(self.basis), range(24)))
        self.assertEqual(results.count("recorded"), 1)
        self.assertEqual(results.count("duplicate"), 23)
        self.assertEqual(self.read(), self.basis)

    def test_parallel_conflict_leaves_one_complete_record(self):
        changed = replace(self.basis, price_revision="2")
        def attempt(basis):
            try:
                return self.store.record(basis)
            except ReceiptConflict:
                return "conflict"
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, [self.basis, changed]))
        self.assertCountEqual(results, ["recorded", "conflict"])
        self.assertIn(self.read(), (self.basis, changed))

    def test_explicit_path_and_basis_required(self):
        with self.assertRaises(ValueError):
            CostEvidenceStore(None)
        with self.assertRaises(TypeError):
            self.store.record(dict())
        self.assertIsNone(self.read())


if __name__ == "__main__":
    unittest.main()
