"""Isolated versioned entitlement snapshots with compare-and-swap.

No live account mutation or payment processing. A future trusted provisioning
adapter must verify the authoritative grant/revocation before calling replace.
The caller supplies an isolated database filename. A stale grant cannot
overwrite a later revoke, and already-used revisions cannot be recycled.
"""
from contextlib import closing, contextmanager
from datetime import datetime
import json
import sqlite3

from app.core.membership_policy import Entitlement, _key


class EntitlementConflict(ValueError):
    """Stale expected revision or inconsistent immutable snapshot."""


def _encode(entitlement):
    if not isinstance(entitlement, Entitlement):
        raise TypeError("expected Entitlement snapshot")
    return json.dumps(dict(owner_id=entitlement.owner_id,
        plan_id=entitlement.plan_id, revision=entitlement.revision,
        state=entitlement.state, valid_from=entitlement.valid_from.isoformat(),
        valid_until=entitlement.valid_until.isoformat(),
        providers=sorted(entitlement.providers), capabilities=sorted(entitlement.capabilities)),
        ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _decode(payload):
    values = json.loads(payload)
    for key in ("valid_from", "valid_until"):
        values[key] = datetime.fromisoformat(values[key])
    return Entitlement(**values)


class EntitlementStore:
    def __init__(self, path):
        if not path or str(path) == ":memory:":
            raise ValueError("explicit isolated database file required")
        self._path = path
        with self._write() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS membership_revision_v1(
                       owner TEXT NOT NULL, revision TEXT NOT NULL, payload TEXT NOT NULL,
                       PRIMARY KEY(owner, revision))""")
            db.execute("""CREATE TABLE IF NOT EXISTS membership_current_v1(
                       owner TEXT PRIMARY KEY, revision TEXT NOT NULL,
                       FOREIGN KEY(owner, revision) REFERENCES membership_revision_v1(owner, revision))""")

    def _connect(self):
        db = sqlite3.connect(self._path, timeout=10)
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @contextmanager
    def _write(self):
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def current(self, *, owner_id):
        owner_id = _key(owner_id)
        with closing(self._connect()) as db:
            return self._current_in(db, owner_id=owner_id)

    def _current_in(self, db, *, owner_id):
        owner_id = _key(owner_id)
        row = db.execute("""SELECT r.payload FROM membership_current_v1 AS c
            JOIN membership_revision_v1 AS r ON r.owner=c.owner AND r.revision=c.revision
            WHERE c.owner=?""", (owner_id,)).fetchone()
        return _decode(row[0]) if row else None

    def replace(self, *, entitlement, expected_revision):
        payload = _encode(entitlement)
        if expected_revision is not None:
            _key(expected_revision)
        owner, revision = entitlement.owner_id, entitlement.revision
        with self._write() as db:
            current = db.execute("SELECT revision FROM membership_current_v1 WHERE owner=?",
                                 (owner,)).fetchone()
            current_revision = current[0] if current else None
            previous = db.execute("""SELECT payload FROM membership_revision_v1
                                 WHERE owner=? AND revision=?""", (owner,revision)).fetchone()
            if previous is not None:
                if previous[0] != payload:
                    raise EntitlementConflict("revision reused with different data")
                if current_revision == revision:
                    return "duplicate_current"
                # A delayed old event is not an eligible replacement.
                raise EntitlementConflict("revision is no longer current")
            if current_revision != expected_revision:
                raise EntitlementConflict("expected revision is stale")
            db.execute("INSERT INTO membership_revision_v1(owner,revision,payload) VALUES(?,?,?)",
                       (owner,revision,payload))
            db.execute("""INSERT INTO membership_current_v1(owner,revision) VALUES(?,?)
                       ON CONFLICT(owner) DO UPDATE SET revision=excluded.revision""", (owner,revision))
            return "replaced"
