from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.core.membership_policy import Entitlement, evaluate
from app.core.membership_store import EntitlementConflict, EntitlementStore


class MembershipStoreTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "synthetic-membership.sqlite"
        self.store = EntitlementStore(self.path)
        self.now = datetime(2026,12,31,tzinfo=timezone.utc)
        self.plan = Entitlement("a","synthetic","r1","active",self.now,
            self.now+timedelta(days=30), {"p1"}, {"chat"})

    def write(self, plan=None, expect=None):
        return self.store.replace(entitlement=plan or self.plan,expected_revision=expect)

    def read(self, owner="a"):
        return self.store.current(owner_id=owner)

    def test_exact_replay_and_restart(self):
        self.assertEqual(self.write(),"replaced")
        self.assertEqual(self.write(),"duplicate_current")
        self.store = EntitlementStore(self.path)
        self.assertEqual(self.read(),self.plan)

    def test_revocation_cannot_be_replaced_by_delayed_grant(self):
        self.write()
        revoked=replace(self.plan,revision="r2",state="revoked")
        self.assertEqual(self.write(revoked,"r1"),"replaced")
        with self.assertRaises(EntitlementConflict):
            self.write()
        with self.assertRaises(EntitlementConflict):
            self.write(replace(self.plan,revision="late-r3"),"r1")
        with self.assertRaises(EntitlementConflict):
            self.write(self.plan,"r2")
        decision=evaluate(owner_id="a", provider_id="p1", capability="chat",
            existing_access=True, entitlement=self.read(), now=self.now)
        self.assertFalse(decision.allowed)
        self.assertEqual(self.read(),revoked)

    def test_revision_conflict_retains_previous(self):
        self.write()
        with self.assertRaises(EntitlementConflict):
            self.write(replace(self.plan,state="revoked"))
        self.assertEqual(self.read(),self.plan)

    def test_independent_owners_and_absent_owner(self):
        self.write()
        self.assertIsNone(self.read("b"))
        b=replace(self.plan,owner_id="b")
        self.assertEqual(self.write(b),"replaced")
        self.assertEqual(self.read("b"),b)
        self.assertEqual(self.read(),self.plan)

    def test_concurrent_writers_same_expected_revision(self):
        self.write()
        candidates=[replace(self.plan,revision="r2",state="revoked"),
                    replace(self.plan,revision="r3",state="pending")]
        def attempt(candidate):
            try:
                return self.write(candidate,"r1")
            except EntitlementConflict:
                return "stale"
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(attempt,candidates))
        self.assertCountEqual(results,["replaced","stale"])
        self.assertIn(self.read(),candidates)

    def test_concurrent_replay_exactly_one_revision_write(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(lambda _: self.write(),range(16)))
        self.assertEqual(results.count("replaced"),1)
        self.assertEqual(results.count("duplicate_current"),15)
        self.assertEqual(self.read(),self.plan)

    def test_new_owner_requires_none_expected_and_input_explicit(self):
        with self.assertRaises(EntitlementConflict):
            self.write(expect="r0")
        self.assertIsNone(self.read())
        with self.assertRaises(ValueError):
            EntitlementStore(None)
        with self.assertRaises(TypeError):
            self.store.replace(entitlement={},expected_revision=None)
