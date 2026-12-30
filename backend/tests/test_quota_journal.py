from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.core.quota_journal import QuotaJournal, ReservationConflict, Allowance


class QuotaJournalTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "synthetic.sqlite"
        self.journal = QuotaJournal(self.path)

    def reserve(self, **kw):
        return self.journal.reserve(**dict(
            {"owner": "a", "period": "p1", "receipt": "r1", "limit": 10, "estimate": 4},
            **kw))

    def finish(self, **kw):
        return self.journal.finish(**dict(
            {"owner": "a", "period": "p1", "receipt": "r1"}, **kw))

    def snapshot(self, owner="a", period="p1"):
        return self.journal.snapshot(owner=owner, period=period)

    def test_held_and_settled_readback_across_restart(self):
        self.assertEqual(self.reserve(), "reserved")
        self.assertEqual(self.reserve(), "duplicate_held")
        self.assertEqual(self.snapshot(), Allowance(10, 4, 0))
        self.assertEqual(self.finish(actual=3), "settled")
        self.assertEqual(self.finish(actual=3), "duplicate_settled")
        self.assertEqual(self.reserve(), "duplicate_settled")
        self.journal = QuotaJournal(self.path)
        self.assertEqual(self.snapshot(), Allowance(10, 0, 3))
        self.assertEqual(self.snapshot().remaining, 7)

    def test_unknown_holds_and_cancelled_only_release(self):
        self.reserve()
        self.assertEqual(self.finish(), "held")
        self.assertEqual(self.snapshot().held, 4)
        self.assertEqual(self.finish(cancelled_before_dispatch=True), "released")
        self.assertEqual(self.finish(cancelled_before_dispatch=True), "duplicate_released")
        self.assertEqual(self.reserve(), "duplicate_released")
        self.assertEqual(self.snapshot().remaining, 10)
        with self.assertRaises(ReservationConflict):
            self.finish(actual=3)

    def test_actual_higher_than_estimate_remains_visible(self):
        self.reserve()
        self.assertEqual(self.finish(actual=12), "settled")
        self.assertEqual(self.snapshot().used, 12)
        self.assertEqual(self.snapshot().overrun, 2)
        self.assertEqual(self.reserve(receipt="r2", estimate=1), "exhausted")

    def test_concurrent_unique_reservations_cap(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(lambda i: self.reserve(receipt="r"+str(i), estimate=1),
                                     range(24)))
        self.assertEqual(outcomes.count("reserved"), 10)
        self.assertEqual(outcomes.count("exhausted"), 14)
        self.assertEqual(self.snapshot(), Allowance(10, 10, 0))

    def test_concurrent_replays_do_not_reserve_more(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(lambda _: self.reserve(), range(16)))
        self.assertEqual(outcomes.count("reserved"), 1)
        self.assertEqual(outcomes.count("duplicate_held"), 15)
        self.assertEqual(self.snapshot().held, 4)

    def test_owner_and_period_isolated(self):
        self.reserve()
        self.assertIsNone(self.snapshot(owner="b"))
        self.assertIsNone(self.snapshot(period="p2"))
        self.assertEqual(self.reserve(owner="b"), "reserved")
        self.assertEqual(self.reserve(period="p2", receipt="r2"), "reserved")
        self.finish(actual=2)
        self.assertEqual(self.snapshot(owner="b"), Allowance(10, 4, 0))
        self.assertEqual(self.snapshot(period="p2"), Allowance(10, 4, 0))
        with self.assertRaises(ReservationConflict):
            self.finish(owner="c", actual=1)

    def test_receipt_cannot_move_across_periods(self):
        self.reserve()
        with self.assertRaises(ReservationConflict):
            self.reserve(period="p2")
        self.assertIsNone(self.snapshot(period="p2"))
        with self.assertRaises(ReservationConflict):
            self.finish(period="p2", actual=1)
        self.assertEqual(self.snapshot(), Allowance(10, 4, 0))

    def test_conflicting_policy_and_terminal_evidence_preserved(self):
        self.reserve()
        with self.assertRaises(ReservationConflict):
            self.reserve(limit=20)
        with self.assertRaises(ReservationConflict):
            self.reserve(estimate=7)
        self.finish(actual=3)
        with self.assertRaises(ReservationConflict):
            self.finish(actual=4)
        with self.assertRaises(ReservationConflict):
            self.finish()
        self.assertEqual(self.snapshot(), Allowance(10, 0, 3))

    def test_invalid_units_and_empty_scope(self):
        for value in (True, -1, 0, "1", 2**63):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.reserve(estimate=value)
        with self.assertRaises(ValueError):
            self.reserve(owner="")
        self.assertEqual(self.reserve(limit=0), "exhausted")
        with self.assertRaises(ValueError):
            self.finish(actual=1, cancelled_before_dispatch=True)
