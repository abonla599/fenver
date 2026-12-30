"""Read-only monetary cost evidence for the future membership engine.

This is not a wallet, a charge, an entitlement grant or a migration of usage.json.
Callers must pass the authoritative per-call receipt and price captured for that
call, not a daily aggregate or today's price for a historical call. No provider
lookup, network access, persistence or mutation happens here. The existing
credits module remains the sole source of shadow-credit and multiplier rules.
"""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, localcontext
from typing import Mapping

from app.core.model_usage import TOKEN_FIELDS


@dataclass(frozen=True)
class CostBasis:
    receipt_id: str
    owner_id: str
    provider_id: str
    paid_by: str
    price_revision: str | None
    status: str
    currency: str | None = None
    input_per_m: Decimal | None = None
    output_per_m: Decimal | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    amount: Decimal | None = None


def _identity(value: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError("a stable, nonempty identifier is required")
    return value


def _price(value) -> Decimal:
    # Provider configuration may currently be a JSON number. String conversion
    # uses its decimal spelling, never the binary float's fractional expansion.
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError("price must be a finite decimal number")
    try:
        result = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError("invalid price") from error
    if not result.is_finite() or result < 0:
        raise ValueError("price must be finite and nonnegative")
    # Explicit supported range; reject rather than silently round a source price.
    if result > Decimal("1e12") or result.as_tuple().exponent < -12:
        raise ValueError("price outside supported precision")
    return result


def _tokens(value) -> int:
    if type(value) is not int or not 0 <= value <= 2**63 - 1:
        raise ValueError("token count must be a nonnegative integer")
    return value


def from_receipt(*, receipt_id: str, owner_id: str, provider_id: str,
                 paid_by: str, price_revision: str | None,
                 pricing: Mapping | None, receipt: Mapping | None) -> CostBasis:
    """Capture an immutable cost basis, without granting or consuming anything.

    The input mapping is the existing model_usage token shape. A missing or
    inconsistent receipt is unknown rather than free. Reasoning and cached
    tokens are subsets, never added a second time. No cache discount, free-period
    subsidy, currency conversion or per-call tariff is inferred.
    """
    identity = dict(receipt_id=_identity(receipt_id), owner_id=_identity(owner_id),
                    provider_id=_identity(provider_id), paid_by=paid_by,
                    price_revision=price_revision)
    if paid_by not in ("operator", "user"):
        raise ValueError("invalid payer")
    if price_revision is not None:
        _identity(price_revision)

    if receipt is None:
        return CostBasis(**identity, status="unknown_usage")
    if not isinstance(receipt, Mapping):
        raise ValueError("receipt must be a mapping")
    if set(receipt).difference(TOKEN_FIELDS):
        raise ValueError("only the per-call model_usage token shape is supported")
    if any(key not in receipt for key in
           ("prompt_tokens", "completion_tokens", "total_tokens")):
        return CostBasis(**identity, status="unknown_usage")

    prompt = _tokens(receipt["prompt_tokens"])
    completion = _tokens(receipt["completion_tokens"])
    total = _tokens(receipt["total_tokens"])
    reasoning = _tokens(receipt.get("reasoning_tokens", 0))
    cached = _tokens(receipt.get("cached_tokens", 0))
    if not total or total != prompt + completion or reasoning > completion or cached > prompt:
        return CostBasis(**identity, status="unknown_usage")
    usage = dict(prompt_tokens=prompt, completion_tokens=completion)

    if pricing is None or not price_revision:
        return CostBasis(**identity, **usage, status="unknown_price")
    if not isinstance(pricing, Mapping):
        raise ValueError("pricing must be a mapping")
    if pricing.get("mode") != "token":
        return CostBasis(**identity, **usage, status="unsupported_pricing")
    currency = pricing.get("currency")
    if not isinstance(currency, str) or len(currency) != 3 or not (
            currency.isascii() and currency.isalpha() and currency.isupper()):
        raise ValueError("explicit currency code required")
    if pricing.get("input_per_m") is None or pricing.get("output_per_m") is None:
        return CostBasis(**identity, **usage, currency=currency, status="unknown_price")
    input_price = _price(pricing["input_per_m"])
    output_price = _price(pricing["output_per_m"])
    with localcontext() as context:
        context.prec = 64
        amount = (Decimal(prompt) * input_price + Decimal(completion) * output_price) / Decimal(1_000_000)
    return CostBasis(**identity, **usage, status="priced", currency=currency,
                     input_per_m=input_price, output_per_m=output_price, amount=amount)
