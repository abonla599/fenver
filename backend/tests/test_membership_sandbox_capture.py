"""Real legacy receipt projection with synthetic dependencies; no live SDK/store.

The exact llm_client module is evaluated under a test-local module name and
stubbed provider/accounting dependencies. The existing model_usage implementation
and sandbox transaction modules are real. This is not the full application or
a network/production dispatch test.
"""
from datetime import datetime, timedelta, timezone
import importlib.util
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from app import core
from app.core import model_usage
from app.core.membership_policy import Entitlement
from app.core.membership_store import EntitlementStore
from app.core.membership_sandbox_run import SandboxRequest, SandboxRunCoordinator
from app.core.cost_evidence_store import CostEvidenceStore
from app.core.quota_journal import QuotaJournal


class CaptureContractTest(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"synthetic.sqlite"
        self.now=datetime(2026,12,31,tzinfo=timezone.utc)
        store=EntitlementStore(self.path)
        store.replace(entitlement=Entitlement("a","test","r1","active",self.now,
            self.now+timedelta(days=1),{"p"},{"chat"}),expected_revision=None)
        self.run=SandboxRunCoordinator(self.path)
        self.cost=CostEvidenceStore(self.path)
        self.quota=QuotaJournal(self.path)
        request=SandboxRequest("a","id","period","p","chat",20,4,"operator","price1",
            {"mode":"token","currency":"CNY","input_per_m":1,"output_per_m":4})
        self.assertEqual(self.run.reserve(request,existing_access=True,now=self.now),"reserved")
        self.assertEqual(self.run.claim(owner="a",receipt="id",existing_access=True,now=self.now),"claimed")
        self.ledger=Mock()
        self.progress=Mock()
        self.sdk=Mock()
        provider={"id":"p","model":"synthetic-model","paid_by":"operator"}
        providers=ModuleType("app.core.providers")
        providers.store=object()
        providers.build_client=lambda *a,**kw:SimpleNamespace(chat=SimpleNamespace(
            completions=SimpleNamespace(create=self.sdk)))
        providers.thinking_kwargs_for=lambda *a,**kw:{}
        continuity=ModuleType("app.core.provider_continuity")
        continuity.resolve_call_provider=lambda *a,**kw:provider
        continuity.require_current_route=lambda *a,**kw:None
        ledger=ModuleType("app.core.usage")
        ledger.record_call=self.ledger
        progress=ModuleType("app.core.task_progress")
        progress.record_model_call=self.progress
        name="_fenver_synthetic_membership_capture"
        source=Path(model_usage.__file__).with_name("llm_client.py")
        spec=importlib.util.spec_from_file_location(name,source)
        module=importlib.util.module_from_spec(spec)
        # The imported module retains stub references; the global package
        # registry and attributes are restored immediately after evaluation.
        with patch.dict(sys.modules,{name:module,"app.core.providers":providers,
                "app.core.provider_continuity":continuity,"app.core.usage":ledger,
                "app.core.task_progress":progress}), patch.object(core,"usage",ledger,create=True), \
                patch.object(core,"task_progress",progress,create=True):
            spec.loader.exec_module(module)
        self.client=module

    def _response(self,usage):
        return SimpleNamespace(usage=usage,choices=[SimpleNamespace(
            message=SimpleNamespace(content="synthetic reply"))])

    def _capture(self):
        with self.client.capture_model_receipt() as scope:
            text=self.client.get_llm_response(None,[{"role":"user","content":"fixture"}],
                provider_id="p",user_id="a")
            self.assertEqual(text,"synthetic reply")
            return scope.receipt

    def _observe(self,capture,actual):
        return self.run.observe_capture(owner="a",receipt="id",provider="p",
            capture=capture,actual_units=actual)

    def test_known_actual_projection_and_existing_ledger_once(self):
        self.sdk.return_value=self._response(SimpleNamespace(prompt_tokens=3,
            completion_tokens=2,total_tokens=5,
            completion_tokens_details=SimpleNamespace(reasoning_tokens=1),
            prompt_tokens_details=SimpleNamespace(cached_tokens=1)))
        receipt=self._capture()
        self.assertTrue(receipt.usage_reported)
        self.assertEqual(self._observe(receipt,5),"settled")
        self.assertEqual(self._observe(receipt,5),"duplicate_settled")
        self.assertEqual(self.ledger.call_count,1)
        self.assertEqual(self.progress.call_count,1)
        self.assertEqual(self.sdk.call_count,1)
        self.assertEqual(self.ledger.call_args.kwargs["total_tokens"],5)
        self.assertEqual(str(self.cost.read_for_owner(owner_id="a",receipt_id="id").amount),"0.000011")

    def test_missing_usage_legacy_zero_projection_is_not_final_zero(self):
        self.sdk.return_value=self._response(None)
        receipt=self._capture()
        self.assertFalse(receipt.usage_reported)
        self.assertEqual(receipt.total_tokens,0)
        self.assertEqual(self._observe(receipt,0),"held")
        self.assertIsNone(self.cost.read_for_owner(owner_id="a",receipt_id="id"))
        self.assertEqual(self.quota.snapshot(owner="a",period="period").held,4)
        self.assertEqual(self.ledger.call_count,1)

    def test_failed_call_preserves_no_receipt_and_no_redispatch(self):
        self.sdk.side_effect=RuntimeError("synthetic unavailable")
        with self.client.capture_model_receipt() as scope:
            with self.assertRaises(RuntimeError):
                self.client.get_llm_response(None,[{"role":"user","content":"fixture"}],
                    provider_id="p",user_id="a")
            self.assertIsNone(scope.receipt)
        self.assertEqual(self._observe(None,None),"held")
        self.assertEqual(self.run.claim(owner="a",receipt="id",existing_access=True,now=self.now),
            "duplicate_unknown")
        self.assertEqual(self.ledger.call_count,1)
        self.assertFalse(self.ledger.call_args.kwargs["ok"])
        self.assertEqual(self.sdk.call_count,1)

    def test_inconsistent_captured_usage_held(self):
        self.sdk.return_value=self._response(SimpleNamespace(
            prompt_tokens=3,completion_tokens=2,total_tokens=99))
        receipt=self._capture()
        self.assertTrue(receipt.usage_reported)
        self.assertEqual(self._observe(receipt,99),"held")
        self.assertIsNone(self.cost.read_for_owner(owner_id="a",receipt_id="id"))
        self.assertEqual(self.quota.snapshot(owner="a",period="period").held,4)

    def test_nonboolean_usage_marker_rejected(self):
        with self.assertRaises(ValueError):
            self._observe(SimpleNamespace(usage_reported="true"),1)
        self.assertEqual(self.run.read_for_owner(owner="a",receipt="id"),"claimed")
        self.assertEqual(self.sdk.call_count,0)
