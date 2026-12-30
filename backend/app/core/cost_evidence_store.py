"""Isolated per-receipt cost evidence store, not a balance or payment ledger.

The caller explicitly provides a SQLite path. Nothing opens at import, no
production path/default, no usage.json migration, and no provider call. Future
integration must bind owner and receipt identifiers to trusted server context
and capture price at dispatch; do not expose this module directly as an API.
An exact receipt replay is idempotent; conflicting evidence is never replaced.
"""
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from decimal import Decimal

from app.core.cost_basis import CostBasis


class ReceiptConflict(ValueError):
    """A prior immutable receipt with this identity differs."""


def _payload(basis: CostBasis) -> str:
    if not isinstance(basis, CostBasis):
        raise TypeError("expected a CostBasis")
    values = asdict(basis)
    for key in ("input_per_m", "output_per_m", "amount"):
        value = values[key]
        if isinstance(value, Decimal):
            # Capture the literal decimal representation, not a binary float.
            values[key] = format(value, "f")
    return json.dumps(values, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


class CostEvidenceStore:
    def __init__(self, path):
        if not path:
            raise ValueError("explicit isolated database path required")
        self._path = path
        with closing(self._connect()) as connection, connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS cost_evidence_v1 (
                    owner_id TEXT NOT NULL,
                    receipt_id TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    PRIMARY KEY (owner_id, receipt_id)
                )
            """)

    def _connect(self):
        return sqlite3.connect(self._path, timeout=10)

    def record(self, basis: CostBasis) -> str:
        """Return recorded/duplicate after an atomic transaction, or raise."""
        with closing(self._connect()) as connection, connection:
            return self._record_in(connection, basis)

    def _record_in(self, connection, basis):
        payload = _payload(basis)
        result = connection.execute("""
            INSERT INTO cost_evidence_v1 (owner_id, receipt_id, payload)
            VALUES (?, ?, ?)
            ON CONFLICT(owner_id, receipt_id) DO NOTHING
        """, (basis.owner_id, basis.receipt_id, payload))
        if result.rowcount == 1:
            return "recorded"
        previous = connection.execute("""
            SELECT payload FROM cost_evidence_v1 WHERE owner_id=? AND receipt_id=?
        """, (basis.owner_id, basis.receipt_id)).fetchone()
        if previous is None or previous[0] != payload:
            raise ReceiptConflict("receipt already recorded with different evidence")
        return "duplicate"

    def read_for_owner(self, *, owner_id: str, receipt_id: str) -> CostBasis | None:
        """Internal read only. Caller must already have established owner."""
        if not isinstance(owner_id, str) or not owner_id.strip():
            raise ValueError("owner required")
        if not isinstance(receipt_id, str) or not receipt_id.strip():
            raise ValueError("receipt required")
        with closing(self._connect()) as connection:
            result = connection.execute("""
                SELECT payload FROM cost_evidence_v1 WHERE owner_id=? AND receipt_id=?
            """, (owner_id, receipt_id)).fetchone()
        if result is None:
            return None
        values = json.loads(result[0])
        for key in ("input_per_m", "output_per_m", "amount"):
            if values[key] is not None:
                values[key] = Decimal(values[key])
        return CostBasis(**values)
