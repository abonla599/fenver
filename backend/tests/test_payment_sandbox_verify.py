"""Offline signed-envelope contract; no real payment protocol or key."""
import hashlib
import hmac
import json
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.core.payment_order_policy import SandboxOrder
from app.core.payment_order_journal import SandboxOrderJournal
from app.core.payment_sandbox_verify import verify_fixture,SandboxVerificationError


class PaymentSandboxVerifyTests(unittest.TestCase):
    def setUp(self):
        self.key=secrets.token_bytes(32)
        self.now=1800000000
        self.event=dict(event_id="e1",order_id="o1",provider="synthetic",kind="capture",
                        currency="CNY",amount_minor=1250,transaction_id="tx1")
        self.raw=json.dumps(self.event,separators=(",",":")).encode()

    def sign(self,body=None,timestamp=None,key=None):
        body=self.raw if body is None else body
        timestamp=self.now if timestamp is None else timestamp
        return hmac.new(key or self.key,b"fenver-payment-sandbox-v1\x00"+
                        str(timestamp).encode()+b"\x00"+body,hashlib.sha256).hexdigest()

    def verify(self,**kwargs):
        return verify_fixture(**dict(dict(raw=self.raw,timestamp=self.now,
            signature=self.sign(),fixture_key=self.key,now=self.now,
            expected_provider="synthetic"),**kwargs))

    def test_signed_fixture_matches_and_records_idempotently(self):
        receipt=self.verify()
        self.assertEqual(receipt.amount_minor,1250)
        with TemporaryDirectory() as temp:
            journal=SandboxOrderJournal(Path(temp)/"isolated.sqlite")
            journal.create(SandboxOrder("o1","owner-a","synthetic","CNY",1250))
            self.assertEqual(journal.record(receipt).reason,"capture_recorded")
            self.assertEqual(journal.record(self.verify()).reason,"duplicate_event")
            self.assertEqual(journal.read_for_owner(owner_id="owner-a",order_id="o1").state,"captured")

    def test_tampered_payload_timestamp_and_wrong_key_fail(self):
        for changes in ({"raw":self.raw.replace(b"1250",b"1251")},
                        {"timestamp":self.now-1},
                        {"fixture_key":secrets.token_bytes(32)},
                        {"signature":"wrong"}):
            with self.subTest(changes=changes),self.assertRaises(SandboxVerificationError):
                self.verify(**changes)

    def test_freshness_even_exact_valid_signature(self):
        for timestamp in (self.now-301,self.now+31):
            with self.subTest(timestamp=timestamp),self.assertRaises(SandboxVerificationError):
                self.verify(timestamp=timestamp,signature=self.sign(timestamp=timestamp))
        for timestamp in (self.now-300,self.now+30):
            self.assertEqual(self.verify(timestamp=timestamp,signature=self.sign(timestamp=timestamp)).event_id,"e1")

    def test_signed_unknown_field_duplicate_and_invalid_amount_fail(self):
        bodies=[json.dumps(dict(self.event,extra=True)).encode(),
                self.raw.replace(b'"amount_minor":1250',b'"amount_minor":1250,"amount_minor":1'),
                self.raw.replace(b'1250',b'true'),
                b'[]',b'\xff']
        for body in bodies:
            with self.subTest(body=body),self.assertRaises(SandboxVerificationError):
                self.verify(raw=body,signature=self.sign(body))

    def test_missing_key_oversize_and_provider_mismatch(self):
        for changes in ({"fixture_key":b""},{"raw":b"x"*8193},{"expected_provider":"other"}):
            with self.subTest(changes=changes),self.assertRaises(SandboxVerificationError):
                self.verify(**changes)
