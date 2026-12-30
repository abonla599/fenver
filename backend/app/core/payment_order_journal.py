"""Isolated sandbox order/event state journal, no merchant or actual money.

Future trusted provider adapter must verify the actual order receipt and
authorization before invoking this contract. No credentials, network, refund
request or membership update is performed. Transactions and event IDs are
scoped to the provider; ambiguous events enter review, not proof of payment.
"""
from contextlib import closing, contextmanager
from dataclasses import asdict, replace
import json
import sqlite3

from app.core.payment_order_policy import SandboxOrder, SandboxReceipt, Transition, classify, _key


class OrderEvidenceConflict(ValueError):
    """An immutable order/event identifier differs."""


def _encode(obj):
    return json.dumps(asdict(obj),sort_keys=True,separators=(",",":"),ensure_ascii=False)


class SandboxOrderJournal:
    def __init__(self,path):
        if not path or str(path)==":memory:":
            raise ValueError("explicit isolated database file required")
        self._path=path
        with self._write() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS sandbox_order_v1(
                order_id TEXT PRIMARY KEY, owner TEXT NOT NULL, initial TEXT NOT NULL,
                current TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS sandbox_receipt_v1(
                provider TEXT NOT NULL,event_id TEXT NOT NULL,payload TEXT NOT NULL,
                reason TEXT NOT NULL, PRIMARY KEY(provider,event_id))""")
            db.execute("""CREATE TABLE IF NOT EXISTS sandbox_tx_v1(
                provider TEXT NOT NULL,transaction_id TEXT NOT NULL,order_id TEXT NOT NULL,
                PRIMARY KEY(provider,transaction_id))""")

    @contextmanager
    def _write(self):
        with closing(sqlite3.connect(self._path,timeout=10)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def create(self,order):
        if not isinstance(order,SandboxOrder) or order.state!="pending" or order.transaction_id is not None:
            raise ValueError("only a new pending sandbox order is accepted")
        payload=_encode(order)
        with self._write() as db:
            row=db.execute("SELECT initial FROM sandbox_order_v1 WHERE order_id=?",
                           (order.order_id,)).fetchone()
            if row:
                if row[0]!=payload:
                    raise OrderEvidenceConflict("immutable order fields differ")
                return "duplicate"
            db.execute("INSERT INTO sandbox_order_v1 VALUES(?,?,?,?)",
                       (order.order_id,order.owner_id,payload,payload))
            return "created"

    def read_for_owner(self,*,owner_id,order_id):
        owner_id,order_id=map(_key,(owner_id,order_id))
        with closing(sqlite3.connect(self._path,timeout=10)) as db:
            row=db.execute("SELECT current FROM sandbox_order_v1 WHERE owner=? AND order_id=?",
                           (owner_id,order_id)).fetchone()
            return SandboxOrder(**json.loads(row[0])) if row else None

    def record(self,receipt):
        if not isinstance(receipt,SandboxReceipt):
            raise TypeError("expected trusted synthetic receipt")
        payload=_encode(receipt)
        with self._write() as db:
            row=db.execute("SELECT current FROM sandbox_order_v1 WHERE order_id=?",
                           (receipt.order_id,)).fetchone()
            if row is None:
                raise OrderEvidenceConflict("unknown order")
            order=SandboxOrder(**json.loads(row[0]))
            if order.provider!=receipt.provider:
                raise OrderEvidenceConflict("receipt provider differs")
            earlier=db.execute("""SELECT payload FROM sandbox_receipt_v1
                WHERE provider=? AND event_id=?""",(receipt.provider,receipt.event_id)).fetchone()
            if earlier:
                if earlier[0]!=payload:
                    raise OrderEvidenceConflict("immutable event differs")
                return Transition(order,"duplicate_event")
            prior_tx=db.execute("""SELECT order_id FROM sandbox_tx_v1
                WHERE provider=? AND transaction_id=?""",
                (receipt.provider,receipt.transaction_id)).fetchone()
            if prior_tx and prior_tx[0]!=receipt.order_id:
                transition=Transition(replace(order,state="review_required"),"transaction_already_bound")
            else:
                transition=classify(order,receipt)
                if prior_tx is None:
                    # Even ambiguous evidence binds the reference for review;
                    # another order must not interpret it as a new capture.
                    db.execute("INSERT INTO sandbox_tx_v1 VALUES(?,?,?)",
                               (receipt.provider,receipt.transaction_id,receipt.order_id))
            db.execute("UPDATE sandbox_order_v1 SET current=? WHERE order_id=?",
                       (_encode(transition.snapshot),order.order_id))
            db.execute("INSERT INTO sandbox_receipt_v1 VALUES(?,?,?,?)",
                       (receipt.provider,receipt.event_id,payload,transition.reason))
            return transition
