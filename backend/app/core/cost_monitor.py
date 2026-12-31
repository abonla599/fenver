"""Read-only summary of explicitly supplied cost evidence, not a bill.

This module has no network, public route or payment integration. A trusted
caller must establish the owner and supply either an explicit receipt sample or
a trusted existing cost-evidence database path.
The result is limited to that sample: omitted receipts are not inferred, unknown
prices/usage are not zero, and different currencies are never added together.
"""
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal, localcontext
import json
from pathlib import Path
import sqlite3
from typing import Iterable

from app.core.cost_basis import CostBasis, _identity, _price, _tokens

MAX_RECEIPTS = 10_000
_UNPRICED = ("unknown_usage", "unknown_price", "unsupported_pricing")


@dataclass(frozen=True)
class PricedSubtotal:
    paid_by: str
    currency: str
    receipts: int
    amount: Decimal


@dataclass(frozen=True)
class UnpricedCount:
    paid_by: str
    status: str
    receipts: int


@dataclass(frozen=True)
class CostSummary:
    receipt_count: int
    priced_count: int
    priced_subtotals: tuple[PricedSubtotal, ...]
    unpriced_counts: tuple[UnpricedCount, ...]
    # This is not a complete account balance or an authoritative supplier bill.
    coverage: str = "supplied_receipts_only"


def summarize_owner_costs(*, owner_id: str, receipts: Iterable[CostBasis]) -> CostSummary:
    """Summarize one known owner's bounded sample without including identifiers.

    Duplicate identical evidence is counted once. Conflicting or foreign evidence
    rejects the whole request, rather than accidentally increasing an estimate
    or returning another owner's totals. No partial result is returned on error.
    """
    _identity(owner_id)
    seen: dict[str, CostBasis] = {}
    priced: dict[tuple[str, str], tuple[int, Decimal]] = {}
    unpriced: dict[tuple[str, str], int] = {}
    with localcontext() as context:
        # CostBasis supports bounded 64-bit token counts, prices <= 1e12 at
        # 12 decimal places and <=10,000 receipts. 96 digits avoid rounding.
        context.prec = 96
        for count, basis in enumerate(receipts, start=1):
            if count > MAX_RECEIPTS:
                raise ValueError("cost evidence sample exceeds supported bound")
            if not isinstance(basis, CostBasis):
                raise TypeError("expected immutable cost evidence")
            if basis.owner_id != owner_id:
                raise ValueError("cost evidence owner does not match")
            receipt_id = _identity(basis.receipt_id)
            _identity(basis.provider_id)
            if basis.price_revision is not None:
                _identity(basis.price_revision)
            if basis.paid_by not in ("operator", "user"):
                raise ValueError("invalid payer")
            # Validate before equality comparison so malformed Decimal values
            # cannot make replay or a total behave differently.
            if basis.status == "priced":
                _identity(basis.price_revision)
                currency = basis.currency
                if (not isinstance(currency, str) or len(currency) != 3
                        or not currency.isascii() or not currency.isalpha()
                        or not currency.isupper()):
                    raise ValueError("invalid currency")
                prompt = _tokens(basis.prompt_tokens)
                completion = _tokens(basis.completion_tokens)
                amount = (Decimal(prompt) * _price(basis.input_per_m)
                          + Decimal(completion) * _price(basis.output_per_m)) / Decimal(1_000_000)
                if (not 0 < prompt + completion <= 2**63 - 1
                        or not isinstance(basis.amount, Decimal)
                        or not basis.amount.is_finite() or basis.amount != amount):
                    raise ValueError("inconsistent priced receipt")
            elif basis.status in _UNPRICED:
                if basis.amount is not None:
                    raise ValueError("unpriced receipt contains a monetary amount")
            else:
                raise ValueError("unknown cost evidence status")
            previous = seen.get(receipt_id)
            if previous is not None:
                if previous != basis:
                    raise ValueError("conflicting immutable receipt evidence")
                continue
            seen[receipt_id] = basis
            if basis.status == "priced":
                key = (basis.paid_by, currency)
                n, subtotal = priced.get(key, (0, Decimal(0)))
                priced[key] = (n + 1, subtotal + amount)
            else:
                key = (basis.paid_by, basis.status)
                unpriced[key] = unpriced.get(key, 0) + 1
    return CostSummary(
        receipt_count=len(seen),
        priced_count=sum(n for n, _ in priced.values()),
        priced_subtotals=tuple(PricedSubtotal(payer, currency, n, amount)
                               for (payer, currency), (n, amount) in sorted(priced.items())),
        unpriced_counts=tuple(UnpricedCount(payer, status, n)
                              for (payer, status), n in sorted(unpriced.items())),
    )


def summarize_stored_owner_costs(*, path: Path, owner_id: str) -> CostSummary:
    """Read a bounded owner snapshot from the existing isolated receipt store.

    The caller is responsible for trusted server-side path/owner selection.
    Never expose this helper directly as a request handler. Open SQLite in
    read-only mode; do not create a database, migrate its schema, update receipts,
    read other owners, or claim completeness of upstream cost capture.
    """
    _identity(owner_id)
    if not isinstance(path, Path) or not path.is_file():
        raise ValueError("existing trusted cost evidence store required")
    uri = path.resolve(strict=True).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=10)) as connection:
        connection.execute("PRAGMA query_only=ON")
        cursor = connection.execute("""
            SELECT receipt_id, payload FROM cost_evidence_v1
            WHERE owner_id=? ORDER BY receipt_id LIMIT ?
        """, (owner_id, MAX_RECEIPTS + 1))

        def evidence():
            for receipt_id, payload in cursor:
                try:
                    if not isinstance(payload, str) or len(payload) > 16_384:
                        raise ValueError("invalid payload")
                    values = json.loads(payload)
                    for key in ("input_per_m", "output_per_m", "amount"):
                        if values[key] is not None:
                            values[key] = Decimal(values[key])
                    basis = CostBasis(**values)
                    if basis.owner_id != owner_id or basis.receipt_id != receipt_id:
                        raise ValueError("receipt identity mismatch")
                except (ValueError, TypeError, KeyError, ArithmeticError):
                    raise ValueError("invalid stored cost evidence") from None
                yield basis

        return summarize_owner_costs(owner_id=owner_id, receipts=evidence())
