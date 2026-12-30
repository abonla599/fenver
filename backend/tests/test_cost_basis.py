"""Synthetic-only cost basis contract. No account, provider or payment call."""
import unittest
from dataclasses import FrozenInstanceError
from decimal import Decimal, localcontext

from app.core.cost_basis import from_receipt


class CostBasisTests(unittest.TestCase):
    def setUp(self):
        self.price = dict(mode="token", currency="CNY",
                          input_per_m=0.125, output_per_m=4.25)
        self.receipt = dict(prompt_tokens=17, completion_tokens=11, total_tokens=28,
                            reasoning_tokens=7, cached_tokens=12)
        self.fields = dict(receipt_id="synthetic-1", owner_id="owner-a",
                           provider_id="p-1", paid_by="operator",
                           price_revision="price-r1", pricing=self.price,
                           receipt=self.receipt)

    def calc(self, **overrides):
        return from_receipt(**{**self.fields, **overrides})

    def test_exact_amount_and_subsets_not_counted_twice(self):
        result = self.calc()
        self.assertEqual(result.status, "priced")
        self.assertEqual(result.amount, Decimal("0.000048875"))
        self.assertEqual(result.amount, self.calc(receipt={
            **self.receipt, "reasoning_tokens": 0, "cached_tokens": 0}).amount)

    def test_snapshot_immutable_under_price_and_receipt_changes(self):
        old = self.calc()
        self.price["output_per_m"] = 100
        self.receipt["completion_tokens"] = 18
        self.assertEqual(old.output_per_m, Decimal("4.25"))
        self.assertEqual(old.completion_tokens, 11)
        self.assertEqual(old.amount, Decimal("0.000048875"))
        with self.assertRaises(FrozenInstanceError):
            old.amount = Decimal(0)

    def test_known_zero_price_distinct_from_missing(self):
        free = self.calc(pricing={**self.price, "input_per_m": 0, "output_per_m": 0})
        self.assertEqual((free.status, free.amount), ("priced", Decimal(0)))
        for price in (None, {**self.price, "output_per_m": None}):
            with self.subTest(price=price):
                result = self.calc(pricing=price)
                self.assertEqual((result.status, result.amount), ("unknown_price", None))
        self.assertEqual(self.calc(price_revision=None).status, "unknown_price")

    def test_receipt_not_reconstructed_from_missing_or_conflicting_data(self):
        for receipt in (None, {}, {"prompt_tokens": 1},
                        {**self.receipt, "total_tokens": 0},
                        {**self.receipt, "total_tokens": 29},
                        {**self.receipt, "cached_tokens": 18},
                        {**self.receipt, "reasoning_tokens": 12}):
            with self.subTest(receipt=receipt):
                result = self.calc(receipt=receipt)
                self.assertEqual((result.status, result.amount), ("unknown_usage", None))

    def test_daily_aggregate_is_not_a_call_receipt(self):
        for key, value in (("calls", 1), ("unknown_usage", 0), ("day", "2026-12-30")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.calc(receipt={**self.receipt, key: value})

    def test_no_fake_per_call_or_free_period_discount(self):
        result = self.calc(pricing={**self.price, "mode": "per_call"})
        self.assertEqual((result.status, result.amount), ("unsupported_pricing", None))
        self.assertEqual(self.calc(pricing={**self.price, "free_until": "2999-01-01"}).amount,
                         self.calc().amount)

    def test_price_and_token_validation(self):
        for value in (True, -1, float("nan"), float("inf"), "1", Decimal("1e-13")):
            with self.subTest(price=value), self.assertRaises(ValueError):
                self.calc(pricing={**self.price, "input_per_m": value})
        for value in (True, -1, 1.5, "1", 2**63):
            with self.subTest(tokens=value), self.assertRaises(ValueError):
                self.calc(receipt={**self.receipt, "prompt_tokens": value})

    def test_currency_and_payer_not_assumed_or_converted(self):
        usd = self.calc(pricing={**self.price, "currency": "USD"}, paid_by="user")
        self.assertEqual((usd.currency, usd.paid_by), ("USD", "user"))
        self.assertEqual(usd.amount, self.calc().amount)
        for currency in (None, "cny", "￥", "US"):
            with self.subTest(currency=currency), self.assertRaises(ValueError):
                self.calc(pricing={**self.price, "currency": currency})
        with self.assertRaises(ValueError):
            self.calc(paid_by="wrong")

    def test_context_precision_independent_of_caller_and_identity_bound(self):
        with localcontext() as context:
            context.prec = 2
            self.assertEqual(self.calc().amount, Decimal("0.000048875"))
        self.assertNotEqual(self.calc(owner_id="owner-b"), self.calc())
        for field in ("receipt_id", "owner_id", "provider_id", "price_revision"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.calc(**{field: " "})


if __name__ == "__main__":
    unittest.main()
