"""Actual isolated cursor file and exact bounded scheduler under synthetic inputs."""
import ast
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import RLock
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from app.agents.task_delivery_cursor import DeliveryCursor


class CursorTest(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.task_path=Path(tmp.name)/"tasks.json"
        self.task_path.write_text('{"tasks":{}}')
        self.cursor_path=Path(str(self.task_path)+".publication-cursor.json")

    def test_atomic_stable_cursor_and_unchanged_tasks(self):
        original=self.task_path.read_bytes()
        cursor=DeliveryCursor(self.task_path)
        self.assertIsNone(cursor.load())
        self.assertTrue(cursor.advance("id-50"))
        self.assertEqual(DeliveryCursor(self.task_path).load(),"id-50")
        self.assertEqual(json.loads(self.cursor_path.read_bytes()),{"version":1,"after":"id-50"})
        self.assertEqual(self.task_path.read_bytes(),original)
        with patch("app.agents.task_delivery_cursor.write_json_atomic",side_effect=AssertionError("unnecessary write")):
            self.assertTrue(cursor.advance("id-50"))

    def test_malformed_cursor_has_no_authority_and_remains_on_disk(self):
        for raw in (b"not json",b'{"version":2,"after":"id"}',
                    b'{"version":true,"after":"id"}',b'{"version":1,"after":"../path"}',
                    b'{"version":1,"after":"id","receipt":"fake"}',b"x"*513):
            self.cursor_path.write_bytes(raw)
            self.assertIsNone(DeliveryCursor(self.task_path).load())
            self.assertEqual(self.cursor_path.read_bytes(),raw)

    def test_cursor_write_failure_never_overwrites_last_good_position(self):
        cursor=DeliveryCursor(self.task_path)
        cursor.advance("id-1")
        with patch("app.agents.task_delivery_cursor.write_json_atomic",side_effect=OSError("fixture")):
            self.assertFalse(cursor.advance("id-2"))
        self.assertEqual(DeliveryCursor(self.task_path).load(),"id-1")
        self.assertTrue(cursor.advance("id-2"))
        self.assertEqual(DeliveryCursor(self.task_path).load(),"id-2")

    def test_distinct_task_roots_are_not_shared(self):
        other=self.task_path.with_name("other-tasks.json")
        DeliveryCursor(self.task_path).advance("id-a")
        self.assertIsNone(DeliveryCursor(other).load())
        DeliveryCursor(other).advance("id-b")
        self.assertEqual(DeliveryCursor(self.task_path).load(),"id-a")
        self.assertEqual(DeliveryCursor(other).load(),"id-b")

    def test_invalid_cursor_never_writes(self):
        cursor=DeliveryCursor(self.task_path)
        with patch("app.agents.task_delivery_cursor.write_json_atomic",
                   side_effect=AssertionError("invalid write")):
            for value in ("",None,False,"../other","x"*129):
                self.assertFalse(cursor.advance(value))
        self.assertFalse(self.cursor_path.exists())

    def test_exact_pool_scan_moves_across_restart_after_pre_attempt_loss(self):
        """Evaluate the original scheduler methods with only synthetic task IDs.

        Real DeliveryCursor and real pending_ids selection code; no application
        import, session writes, model calls or prod paths in this local harness.
        """
        from bisect import bisect_right
        root=Path(__file__).resolve().parents[1]/"app"
        ids=[f"task-{i:03}" for i in range(51)]
        fake_store=SimpleNamespace(_lock=RLock(),_default_path=lambda:str(self.task_path),
            task_store={i:SimpleNamespace(task_id=i) for i in ids})
        source=root/"agents/task_result_publication.py"
        parsed=ast.parse(source.read_text())
        pending=next(n for n in parsed.body if isinstance(n,ast.FunctionDef) and n.name=="pending_ids")
        ns={"store":fake_store,"pending":lambda task:True,"bisect_right":bisect_right}
        exec(compile(ast.Module(body=[pending],type_ignores=[]),str(source),"exec"),ns)
        source=root/"task_center.py"
        parsed=ast.parse(source.read_text())
        pool=next(n for n in parsed.body if isinstance(n,ast.ClassDef) and n.name=="TaskPool")
        methods={"__init__","configure_result_reconciliation","reconcile_results","shutdown"}
        pool.body=[f for f in pool.body if isinstance(f,ast.FunctionDef) and f.name in methods]
        ns={"store":fake_store,"task_result_publication":SimpleNamespace(pending_ids=ns["pending_ids"]),
            "DeliveryCursor":DeliveryCursor}
        exec(compile(ast.Module(body=[pool],type_ignores=[]),str(source),"exec"),ns)
        first=ns["TaskPool"]()
        first.configure_result_reconciliation(lambda:None)
        class Crashed(RuntimeError): pass
        def crash(*_): raise Crashed()
        first._publish_result=crash
        with self.assertRaises(Crashed):
            first.reconcile_results()
        self.assertEqual(DeliveryCursor(self.task_path).load(),ids[49])
        first.shutdown()
        second=ns["TaskPool"]()
        second.configure_result_reconciliation(lambda:None)
        seen=[]
        second._publish_result=lambda task,sessions:seen.append(task)
        second.reconcile_results()
        self.assertEqual(len(seen),50)
        self.assertEqual(seen[0],ids[50])
        self.assertEqual(set(seen),{ids[50],*ids[:49]})
        second.shutdown()
