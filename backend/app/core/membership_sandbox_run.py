"""Atomic, isolated rehearsal of entitlement, quota and receipt coordination.

This module is deliberately not wired to any HTTP endpoint, live model SDK,
billing or production data path. It stores no prompts, keys or model output.
A reservation and the matching run move together in a single SQLite transaction.
A claimed run is only a synthetic dispatch boundary, not proof a call occurred.
After a crash at that boundary we hold the quota; we never redispatch blindly.
"""
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
import json
import sqlite3

from app.core.cost_basis import from_receipt, _price
from app.core.cost_evidence_store import CostEvidenceStore
from app.core.membership_policy import evaluate, _key
from app.core.membership_store import EntitlementStore
from app.core.model_usage import TOKEN_FIELDS
from app.core.quota_journal import QuotaJournal


class RunConflict(ValueError):
    """Immutable run identity or observed terminal evidence conflicts."""


@dataclass(frozen=True)
class SandboxRequest:
    owner: str
    receipt: str
    period: str
    provider: str
    capability: str
    limit: int
    estimate: int
    paid_by: str
    price_revision: str | None
    pricing: dict | None

    def encode(self):
        for value in (self.owner, self.receipt, self.period, self.provider, self.capability):
            _key(value)
        # Validate numeric shape and pricing without persisting invented usage.
        if type(self.limit) is not int or not 0 <= self.limit <= 2**63-1:
            raise ValueError("invalid limit")
        if type(self.estimate) is not int or not 0 < self.estimate <= 2**63-1:
            raise ValueError("invalid estimate")
        if self.paid_by not in ("operator", "user"):
            raise ValueError("invalid payer")
        if self.price_revision is not None:
            _key(self.price_revision)
        if self.pricing is not None:
            if not isinstance(self.pricing, dict) or set(self.pricing) - {
                "mode", "currency", "input_per_m", "output_per_m"
            }:
                raise ValueError("only price snapshot fields may be stored")
            if self.pricing.get("mode") == "token":
                currency=self.pricing.get("currency")
                if not isinstance(currency,str) or len(currency)!=3 or not (
                        currency.isascii() and currency.isalpha() and currency.isupper()):
                    raise ValueError("explicit currency code required")
                for key in ("input_per_m","output_per_m"):
                    if self.pricing.get(key) is not None:
                        _price(self.pricing[key])
        return json.dumps(asdict(self),sort_keys=True,separators=(",",":"),allow_nan=False)


class SandboxRunCoordinator:
    def __init__(self, database):
        if not database or str(database) == ":memory:":
            raise ValueError("explicit isolated database file required")
        self._database=database
        self._membership=EntitlementStore(database)
        self._quota=QuotaJournal(database)
        self._cost=CostEvidenceStore(database)
        with self._write() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS membership_sandbox_run_v1(
                owner TEXT NOT NULL, receipt TEXT NOT NULL, request TEXT NOT NULL,
                entitlement_revision TEXT NOT NULL, state TEXT NOT NULL,
                PRIMARY KEY(owner,receipt))""")

    @contextmanager
    def _write(self):
        with closing(sqlite3.connect(self._database,timeout=10)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def _row(self,db,owner,receipt):
        return db.execute("""SELECT request,entitlement_revision,state
            FROM membership_sandbox_run_v1 WHERE owner=? AND receipt=?""",
            (_key(owner),_key(receipt))).fetchone()

    def _state(self,db,owner,receipt,state):
        db.execute("""UPDATE membership_sandbox_run_v1 SET state=?
            WHERE owner=? AND receipt=?""",(state,owner,receipt))

    def reserve(self,request,*,existing_access,now):
        payload=request.encode()
        # Reconstruct from the immutable serialized snapshot, not a mutable caller dict.
        request=SandboxRequest(**json.loads(payload))
        with self._write() as db:
            prior=self._row(db,request.owner,request.receipt)
            if prior:
                if prior[0]!=payload:
                    raise RunConflict("immutable request differs")
                return "duplicate_"+prior[2]
            decision=evaluate(owner_id=request.owner,provider_id=request.provider,
                capability=request.capability,existing_access=existing_access,now=now,
                entitlement=self._membership._current_in(db,owner_id=request.owner))
            if not decision.allowed:
                return decision.reason
            reserved=self._quota._reserve_in(db,owner=request.owner,period=request.period,
                receipt=request.receipt,limit=request.limit,estimate=request.estimate)
            if reserved=="exhausted":
                return reserved
            if reserved!="reserved":
                raise RunConflict("reservation belongs to another workflow")
            db.execute("INSERT INTO membership_sandbox_run_v1 VALUES(?,?,?,?,?)",
                (request.owner,request.receipt,payload,decision.revision,"reserved"))
            return "reserved"

    def claim(self,*,owner,receipt,existing_access,now):
        """Consume at most one local synthetic dispatch marker, not a remote call."""
        with self._write() as db:
            row=self._row(db,owner,receipt)
            if not row:
                raise RunConflict("no matching run")
            if row[2]!="reserved":
                return "duplicate_"+row[2]
            req=SandboxRequest(**json.loads(row[0]))
            decision=evaluate(owner_id=owner,provider_id=req.provider,capability=req.capability,
                existing_access=existing_access,now=now,
                entitlement=self._membership._current_in(db,owner_id=owner))
            if not decision.allowed or decision.revision!=row[1]:
                self._quota._finish_in(db,owner=owner,period=req.period,receipt=receipt,
                    actual=None,cancelled_before_dispatch=True)
                self._state(db,owner,receipt,"released")
                return "released"
            self._state(db,owner,receipt,"claimed")
            return "claimed"

    def observe(self,*,owner,receipt,provider,usage,actual_units):
        """Persist a verified synthetic result and settlement together.

        Unknown receipt evidence is held, not written as a final zero-cost
        receipt. A later authoritative result can reconcile it exactly once.
        Provider identity is checked against the original admitted request.
        """
        with self._write() as db:
            row=self._row(db,owner,receipt)
            if not row or row[2] not in ("claimed","unknown","settled"):
                raise RunConflict("run has no dispatch marker")
            req=SandboxRequest(**json.loads(row[0]))
            if _key(provider)!=req.provider:
                raise RunConflict("provider differs from admitted request")
            basis=from_receipt(receipt_id=receipt,owner_id=owner,provider_id=provider,
                paid_by=req.paid_by,price_revision=req.price_revision,pricing=req.pricing,
                receipt=usage)
            if actual_units is not None and (type(actual_units) is not int or
                                             not 0<=actual_units<=2**63-1):
                raise ValueError("invalid integer policy units")
            if basis.status=="unknown_usage" or actual_units is None:
                if row[2]=="settled":
                    raise RunConflict("terminal receipt cannot become unknown")
                self._state(db,owner,receipt,"unknown")
                return "held"
            self._cost._record_in(db,basis)
            result=self._quota._finish_in(db,owner=owner,period=req.period,receipt=receipt,
                actual=actual_units,cancelled_before_dispatch=False)
            self._state(db,owner,receipt,"settled")
            return result

    def observe_capture(self,*,owner,receipt,provider,capture,actual_units):
        """Rehearse the existing non-streaming model receipt boundary.

        Capture is the result of the existing per-call scope, not an HTTP/client
        payload. Missing receipts or usage_reported=False never become zero usage.
        No provider invocation or second usage ledger write occurs here.
        Policy units are still an explicit trusted input, not inferred tokens.
        """
        if capture is None:
            usage=None
        else:
            reported=getattr(capture,"usage_reported",None)
            if type(reported) is not bool:
                raise ValueError("explicit receipt usage_reported required")
            usage=({key:getattr(capture,key) for key in TOKEN_FIELDS}
                   if reported else None)
        return self.observe(owner=owner,receipt=receipt,provider=provider,
                            usage=usage,actual_units=actual_units)

    def cancel(self,*,owner,receipt):
        """Only an unclaimed reservation can be cancelled locally."""
        with self._write() as db:
            row=self._row(db,owner,receipt)
            if not row:
                raise RunConflict("no matching run")
            if row[2]=="released":
                return "duplicate_released"
            if row[2]!="reserved":
                raise RunConflict("cannot infer cancellation after dispatch marker")
            req=SandboxRequest(**json.loads(row[0]))
            self._quota._finish_in(db,owner=owner,period=req.period,receipt=receipt,
                actual=None,cancelled_before_dispatch=True)
            self._state(db,owner,receipt,"released")
            return "released"

    def read_for_owner(self,*,owner,receipt):
        with closing(sqlite3.connect(self._database,timeout=10)) as db:
            row=self._row(db,owner,receipt)
            return row[2] if row else None
