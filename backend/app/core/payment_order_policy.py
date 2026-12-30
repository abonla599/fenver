"""Pure sandbox payment-order transition policy, no payment operations.

The verified event is an internal representation for a future authenticated
provider adapter, NOT proof by itself. No web route, signature credentials,
merchant registration, charge, refund, entitlement grant or real user data.
A mismatch or ambiguous lifecycle is held for reconciliation, never marked paid.
"""
from dataclasses import dataclass, replace


def _key(value):
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError("stable nonempty identifier required")
    return value


def _currency(value):
    if (not isinstance(value, str) or len(value) != 3 or
            not value.isascii() or not value.isalpha() or not value.isupper()):
        raise ValueError("explicit currency code required")
    return value


def _minor_units(value):
    if type(value) is not int or not 0 < value <= 2**63 - 1:
        raise ValueError("positive integer minor units required")
    return value


@dataclass(frozen=True)
class SandboxOrder:
    order_id: str
    owner_id: str
    provider: str
    currency: str
    amount_minor: int
    state: str = "pending"
    transaction_id: str | None = None

    def __post_init__(self):
        for value in (self.order_id,self.owner_id,self.provider):
            _key(value)
        _currency(self.currency)
        _minor_units(self.amount_minor)
        if self.state not in ("pending","captured","cancelled","refunded","review_required"):
            raise ValueError("unknown order state")
        if self.transaction_id is not None:
            _key(self.transaction_id)
        if self.state in ("captured","refunded") and self.transaction_id is None:
            raise ValueError("captured/refunded state requires transaction reference")


@dataclass(frozen=True)
class SandboxReceipt:
    event_id: str
    order_id: str
    provider: str
    kind: str
    currency: str
    amount_minor: int
    transaction_id: str

    def __post_init__(self):
        for value in (self.event_id,self.order_id,self.provider,self.transaction_id):
            _key(value)
        if self.kind not in ("capture","cancel","refund"):
            raise ValueError("unsupported sandbox event")
        _currency(self.currency)
        _minor_units(self.amount_minor)


@dataclass(frozen=True)
class Transition:
    snapshot: SandboxOrder
    reason: str


def classify(order: SandboxOrder, receipt: SandboxReceipt) -> Transition:
    """Classify one already-verified synthetic receipt, without side effects.

    No partial refund, conversion or assumed capture. Unexpected matching
    receipts are retained by the future journal for review. A different
    order/provider never changes this order. This does not issue entitlements.
    """
    if not isinstance(order,SandboxOrder) or not isinstance(receipt,SandboxReceipt):
        raise TypeError("explicit sandbox order and receipt required")
    if (receipt.order_id,receipt.provider) != (order.order_id,order.provider):
        raise ValueError("receipt order/provider does not match")
    if (receipt.currency,receipt.amount_minor) != (order.currency,order.amount_minor):
        return Transition(replace(order,state="review_required"),"amount_or_currency_mismatch")
    if order.state == "review_required":
        return Transition(order,"reconciliation_required")
    if order.transaction_id is not None and receipt.transaction_id != order.transaction_id:
        return Transition(replace(order,state="review_required"),"transaction_mismatch")
    if receipt.kind == "capture":
        if order.state == "pending":
            return Transition(replace(order,state="captured",
                                      transaction_id=receipt.transaction_id),"capture_recorded")
        if order.state == "captured":
            return Transition(order,"already_captured")
    elif receipt.kind == "cancel":
        if order.state == "pending":
            return Transition(replace(order,state="cancelled",
                                      transaction_id=receipt.transaction_id),"cancel_recorded")
        if order.state == "cancelled":
            return Transition(order,"already_cancelled")
    elif receipt.kind == "refund":
        if order.state == "captured":
            return Transition(replace(order,state="refunded"),"refund_recorded")
        if order.state == "refunded":
            return Transition(order,"already_refunded")
    return Transition(replace(order,state="review_required"),"unexpected_lifecycle")
