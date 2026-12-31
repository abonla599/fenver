"""No real data, calls, charges, or implied full accounting coverage."""
from dataclasses import asdict, replace
from decimal import Decimal, localcontext
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from app.core.cost_basis import from_receipt
from app.core.cost_monitor import summarize_owner_costs, summarize_stored_owner_costs
from app.core.cost_evidence_store import CostEvidenceStore


def evidence(rid, *, owner="owner-a", payer="operator", currency="CNY",
             price=True, usage=True, mode="token", input_price=Decimal("0.125"),
             output_price=Decimal("4.25")):
    return from_receipt(
        receipt_id=rid, owner_id=owner, provider_id="fixture-provider",
        paid_by=payer, price_revision="v1" if price else None,
        pricing=dict(mode=mode, currency=currency, input_per_m=input_price,
                     output_per_m=output_price) if price else None,
        receipt=dict(prompt_tokens=17, completion_tokens=11, total_tokens=28)
        if usage else None,
    )


class CostMonitorTests(unittest.TestCase):
    def summarize(self, receipts):
        return summarize_owner_costs(owner_id="owner-a", receipts=receipts)

    def test_empty_does_not_claim_zero_cost(self):
        result = self.summarize([])
        self.assertEqual(result.receipt_count, 0)
        self.assertEqual(result.priced_subtotals, ())
        self.assertEqual(result.coverage, "supplied_receipts_only")

    def test_currency_and_payer_never_combined(self):
        a = evidence("a")
        b = evidence("b")
        c = evidence("c", currency="USD")
        d = evidence("d", payer="user")
        result = self.summarize([a, b, c, d])
        self.assertEqual(result.receipt_count, 4)
        self.assertEqual(result.priced_count, 4)
        self.assertEqual({(x.paid_by, x.currency): (x.receipts, x.amount)
                          for x in result.priced_subtotals},
                         {("operator", "CNY"): (2, a.amount + b.amount),
                          ("operator", "USD"): (1, c.amount),
                          ("user", "CNY"): (1, d.amount)})

    def test_unknowns_explicit_zero_price_distinct(self):
        zero = evidence("a", input_price=Decimal(0), output_price=Decimal(0))
        result = self.summarize([zero, evidence("b", price=False),
                                 evidence("c", usage=False),
                                 evidence("d", mode="per_call", payer="user")])
        self.assertEqual(result.priced_count, 1)
        self.assertEqual(result.priced_subtotals[0].amount, Decimal(0))
        self.assertEqual({(x.paid_by, x.status): x.receipts for x in result.unpriced_counts},
                         {("operator", "unknown_price"): 1, ("operator", "unknown_usage"): 1,
                          ("user", "unsupported_pricing"): 1})

    def test_duplicate_and_conflict(self):
        a = evidence("a")
        self.assertEqual(self.summarize([a, a]).receipt_count, 1)
        with self.assertRaises(ValueError):
            self.summarize([a, replace(a, price_revision="v2")])

    def test_cross_owner_rejected_no_partial_result(self):
        with self.assertRaises(ValueError):
            self.summarize([evidence("a"), evidence("b", owner="owner-b")])
        with self.assertRaises(ValueError):
            summarize_owner_costs(owner_id="", receipts=[])
        self.assertNotIn("owner-a", str(asdict(self.summarize([evidence("private-id")]))))
        self.assertNotIn("private-id", str(asdict(self.summarize([evidence("private-id")]))))
        self.assertNotIn("fixture-provider", str(asdict(self.summarize([evidence("private-id")]))))

    def test_inconsistent_rows_rejected(self):
        a = evidence("a")
        for invalid in (replace(a, amount=Decimal("NaN")),
                        replace(a, amount=a.amount + Decimal("0.01")),
                        replace(a, status="unknown_price"),
                        replace(a, currency="cny"),
                        replace(a, paid_by="unknown"),
                        replace(a, status="mystery")):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.summarize([invalid])

    def test_bound_includes_replays_and_inexact_context_not_inherited(self):
        a = evidence("a")
        with patch("app.core.cost_monitor.MAX_RECEIPTS", 2):
            with self.assertRaises(ValueError):
                self.summarize([a, a, a])
        b = evidence("b")
        with localcontext() as ctx:
            ctx.prec = 4
            result = self.summarize([a, b])
        self.assertEqual(result.priced_subtotals[0].amount, a.amount + b.amount)

    def test_stored_owner_read_only_snapshot(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "isolated ? store.sqlite"
            store = CostEvidenceStore(path)
            a, b = evidence("a"), evidence("b", price=False)
            store.record(a)
            store.record(b)
            store.record(evidence("a", owner="other-account", currency="USD"))
            before = path.read_bytes()
            self.assertEqual(summarize_stored_owner_costs(path=path, owner_id="owner-a"),
                             self.summarize([a, b]))
            self.assertEqual(summarize_stored_owner_costs(path=path, owner_id="no-records"),
                             summarize_owner_costs(owner_id="no-records", receipts=[]))
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(store.read_for_owner(owner_id="owner-a", receipt_id="a"), a)

    def test_stored_bound_and_invalid_path_fail_without_creation(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "missing.sqlite"
            with self.assertRaises(ValueError):
                summarize_stored_owner_costs(path=path, owner_id="owner-a")
            self.assertFalse(path.exists())
            store = CostEvidenceStore(path)
            for i in range(3):
                store.record(evidence(str(i)))
            with patch("app.core.cost_monitor.MAX_RECEIPTS", 2), self.assertRaises(ValueError):
                summarize_stored_owner_costs(path=path, owner_id="owner-a")

    def test_stored_mismatched_receipt_identity_fails_closed(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "fixture.sqlite"
            store = CostEvidenceStore(path)
            store.record(evidence("a", owner="owner-a"))
            store.record(evidence("b", owner="owner-b"))
            with sqlite3.connect(path) as conn:
                payload = conn.execute("SELECT payload FROM cost_evidence_v1 WHERE owner_id=?",
                                       ("owner-b",)).fetchone()[0]
                conn.execute("UPDATE cost_evidence_v1 SET payload=? WHERE owner_id=?",
                             (payload, "owner-a"))
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                summarize_stored_owner_costs(path=path, owner_id="owner-a")
            self.assertEqual(path.read_bytes(), before)
