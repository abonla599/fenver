"""Synthetic callback verification contract ONLY.

This protocol is not WeChat/Alipay or any real merchant protocol, and must not
be accepted by a production endpoint. It demonstrates fail-closed envelope
verification with a caller-supplied fixture key and clock in isolated tests.
The real provider adapter must implement its own official verification.
"""
import hashlib
import hmac
import json
import re

from app.core.payment_order_policy import SandboxReceipt

_DOMAIN=b"fenver-payment-sandbox-v1\x00"
_FIELDS={"event_id","order_id","provider","kind","currency","amount_minor","transaction_id"}
_HEX=re.compile(r"[0-9a-f]{64}\Z")


class SandboxVerificationError(ValueError):
    """Synthetic envelope not accepted."""


def _unique_object(pairs):
    obj={}
    for key,value in pairs:
        if key in obj:
            raise SandboxVerificationError("duplicate key")
        obj[key]=value
    return obj


def verify_fixture(*,raw: bytes, timestamp: int, signature: str, fixture_key: bytes,
                   now: int, expected_provider: str) -> SandboxReceipt:
    """Verify exact raw bytes and freshness before parsing an isolated receipt.

    Fixture keys are supplied only by the caller; there is no default key,
    environment fallback, network interaction or production credential access.
    Event replay is handled by the isolated journal, not by the clock alone.
    """
    if not isinstance(fixture_key,bytes) or len(fixture_key)<32:
        raise SandboxVerificationError("explicit fixture key required")
    if not isinstance(raw,bytes) or not 0<len(raw)<=8192:
        raise SandboxVerificationError("invalid fixture body")
    if type(timestamp) is not int or type(now) is not int or timestamp<0 or now<0:
        raise SandboxVerificationError("integer fixture clock required")
    if not now-300<=timestamp<=now+30:
        raise SandboxVerificationError("fixture timestamp outside window")
    if not isinstance(signature,str) or not _HEX.fullmatch(signature):
        raise SandboxVerificationError("invalid fixture signature shape")
    signed=_DOMAIN+str(timestamp).encode("ascii")+b"\x00"+raw
    expected=hmac.new(fixture_key,signed,hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected,signature):
        raise SandboxVerificationError("fixture signature mismatch")
    try:
        data=json.loads(raw.decode("utf-8"),object_pairs_hook=_unique_object)
        if not isinstance(data,dict) or set(data)!=_FIELDS:
            raise SandboxVerificationError("unexpected fixture fields")
        receipt=SandboxReceipt(**data)
    except (ValueError,TypeError,UnicodeError) as error:
        raise SandboxVerificationError("invalid signed fixture body") from error
    if receipt.provider!=expected_provider:
        raise SandboxVerificationError("fixture provider mismatch")
    return receipt
