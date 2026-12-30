"""Isolated allowance reservation journal for future entitlement integration.

Units are integer policy units supplied by a trusted server-side caller, NOT
money, balances, prices or charges. Nothing runs at import and no default DB
path is opened. No provider dispatch, permission grant or payment is performed.
Unknown outcome leaves a reservation held. Only an authoritative pre-dispatch
cancellation can release it; a real outcome may settle above the estimate and
must remain visible as actual consumption rather than be discarded.
"""
from contextlib import closing, contextmanager
from dataclasses import dataclass
import sqlite3


class ReservationConflict(ValueError):
    """Immutable scope, limit or terminal evidence differs."""


def _key(value):
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError("nonempty scope key required")
    return value


def _units(value, *, positive=False):
    if type(value) is not int or not (int(positive) <= value <= 2**63 - 1):
        raise ValueError("invalid integer policy units")
    return value


@dataclass(frozen=True)
class Allowance:
    limit: int
    held: int
    used: int

    @property
    def remaining(self):
        return max(0, self.limit - self.held - self.used)

    @property
    def overrun(self):
        return max(0, self.used + self.held - self.limit)


class QuotaJournal:
    def __init__(self, path):
        if not path or str(path) == ":memory:":
            raise ValueError("explicit isolated database file required")
        self._path = path
        with self._write() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS quota_period_v1 (
                        owner TEXT NOT NULL, period TEXT NOT NULL, cap INTEGER NOT NULL,
                        PRIMARY KEY(owner, period))""")
            db.execute("""CREATE TABLE IF NOT EXISTS quota_reservation_v1 (
                        owner TEXT NOT NULL, period TEXT NOT NULL, receipt TEXT NOT NULL,
                        reserved INTEGER NOT NULL, status TEXT NOT NULL, actual INTEGER,
                        PRIMARY KEY(owner, receipt))""")

    @contextmanager
    def _write(self):
        with closing(sqlite3.connect(self._path, timeout=10)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def _snapshot(self, db, owner, period):
        cap = db.execute("SELECT cap FROM quota_period_v1 WHERE owner=? AND period=?",
                         (owner, period)).fetchone()
        if cap is None:
            return None
        rows = db.execute("""SELECT reserved, status, actual FROM quota_reservation_v1
                           WHERE owner=? AND period=?""", (owner, period))
        held = used = 0
        for reserved, status, actual in rows:
            if status == "held":
                held += reserved
            elif status == "settled":
                used += actual
        return Allowance(cap[0], held, used)

    def snapshot(self, *, owner, period):
        owner, period = _key(owner), _key(period)
        with closing(sqlite3.connect(self._path, timeout=10)) as db, db:
            db.execute("BEGIN")
            return self._snapshot(db, owner, period)

    def reserve(self, *, owner, period, receipt, limit, estimate):
        with self._write() as db:
            return self._reserve_in(db, owner=owner, period=period, receipt=receipt, limit=limit, estimate=estimate)

    def _reserve_in(self, db, *, owner, period, receipt, limit, estimate):
        owner, period, receipt = map(_key, (owner, period, receipt))
        limit, estimate = _units(limit), _units(estimate, positive=True)
        db.execute("""INSERT INTO quota_period_v1(owner, period, cap) VALUES(?,?,?)
                    ON CONFLICT(owner, period) DO NOTHING""", (owner, period, limit))
        snapshot = self._snapshot(db, owner, period)
        if snapshot.limit != limit:
            raise ReservationConflict("period limit changed; reconciliation required")
        previous = db.execute("""SELECT period, reserved, status FROM quota_reservation_v1
                              WHERE owner=? AND receipt=?""",
                              (owner, receipt)).fetchone()
        if previous is not None:
            if previous[0] != period or previous[1] != estimate:
                raise ReservationConflict("reservation period or estimate differs")
            # A terminal receipt is never eligibility for a new dispatch.
            return "duplicate_" + previous[2]
        if estimate > snapshot.remaining:
            return "exhausted"
        db.execute("""INSERT INTO quota_reservation_v1(owner,period,receipt,reserved,status)
                    VALUES(?,?,?,?,'held')""", (owner, period, receipt, estimate))
        return "reserved"

    def finish(self, *, owner, period, receipt, actual=None, cancelled_before_dispatch=False):
        with self._write() as db:
            return self._finish_in(db, owner=owner, period=period, receipt=receipt, actual=actual, cancelled_before_dispatch=cancelled_before_dispatch)

    def _finish_in(self, db, *, owner, period, receipt, actual, cancelled_before_dispatch):
        owner, period, receipt = map(_key, (owner, period, receipt))
        if type(cancelled_before_dispatch) is not bool:
            raise ValueError("explicit boolean cancellation evidence required")
        if cancelled_before_dispatch and actual is not None:
            raise ValueError("cancellation cannot claim actual usage")
        target = "released" if cancelled_before_dispatch else "settled"
        if actual is not None:
            actual = _units(actual)
        previous = db.execute("""SELECT status, actual FROM quota_reservation_v1
                              WHERE owner=? AND period=? AND receipt=?""",
                              (owner, period, receipt)).fetchone()
        if previous is None:
            raise ReservationConflict("no matching reservation")
        if not cancelled_before_dispatch and actual is None:
            if previous[0] != "held":
                raise ReservationConflict("terminal receipt cannot become unknown")
            return "held"
        if previous[0] != "held":
            if previous == (target, actual):
                return "duplicate_" + target
            raise ReservationConflict("terminal evidence differs")
        db.execute("""UPDATE quota_reservation_v1 SET status=?,actual=?
                    WHERE owner=? AND period=? AND receipt=?""",
                   (target, actual, owner, period, receipt))
        return target
