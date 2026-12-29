"""Rollback-floor reader: retain the original ordinary-message write format.

Fixtures are synthetic, taken from the standard and calculator-bearing
server-authored association formats. Nothing is read from a live database.
"""
import json
import os
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from app.session.session_store import SessionStore, ORDINARY_ANSWER_BINDING

SID = "fixture-session"
OWNER = "fixture-owner"
USER_REF = "fixture-user"
ANSWER_REF = "fixture-answer"
USER = {"role": "user", "content": "合成问题", "message_ref": USER_REF,
        "source_provider_id": "fixture-provider", "source_epoch": "fixture-epoch",
        "source_tick": 1, "created_at": "2026-12-29T00:00:00+00:00"}
ANSWER = {"role": "assistant", "content": "完整原文", "message_ref": ANSWER_REF,
          "message_id": "fixture-message", "created_at": "2026-12-29T00:00:01+00:00"}
ORIGINAL = {"version": 1, "user_message_ref": USER_REF, "status": "completed",
            "binding_digest": "08e5f540c0800d723d2529829ea96bcdfa3f9cdc1e9685e0781dc645f481ee8a"}
EXTENDED = {"version": 1, "user_message_ref": USER_REF, "status": "completed",
            "binding_digest": "2e58f41ed1b6bcb4e4c12a10ad44d0d6499763c6b4541121ed1eb89d4eb624dd",
            "calculator_value": 408}


class CalculatorReaderCompatTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "sessions.json"

    def load(self, proof):
        row = {**deepcopy(ANSWER), ORDINARY_ANSWER_BINDING: deepcopy(proof)}
        record = {"owner": OWNER, "session_id": SID, "model": "fixture-provider",
                  "title": "合成", "created_at": USER["created_at"],
                  "messages": [deepcopy(USER), row]}
        self.path.write_text(json.dumps({SID: record}), encoding="utf-8")
        return SessionStore(str(self.path))

    def provenance(self, store, owner=OWNER):
        record = store.get(SID, OWNER)
        return store.get_ordinary_answer_provenance(
            SID, owner, ANSWER_REF, base_revision=store.history_revision(SID, record))

    def test_reader_accepts_both_exact_formats_without_public_fields(self):
        for proof in (ORIGINAL, EXTENDED):
            with self.subTest(extended=proof is EXTENDED):
                store = self.load(proof)
                self.assertEqual(self.provenance(store),
                                 {"user_message_ref": USER_REF, "status": "completed",
                                  "source_provider_id": "fixture-provider"})
                self.assertIsNone(self.provenance(store, "fixture-other"))
                record = store.get(SID, OWNER)
                public = store.public(record)
                self.assertEqual(public["messages"][-1]["content"], ANSWER["content"])
                self.assertNotIn("calculator_value", json.dumps(public))
                self.assertNotIn("binding_digest", json.dumps(public))

    def test_extended_proof_survives_unchanged_history_but_not_deleted_answer(self):
        store = self.load(EXTENDED)
        record = store.get(SID, OWNER)
        self.assertTrue(store.replace(SID, OWNER, store.public(record)["messages"],
                                      base_revision=store.history_revision(SID, record)))
        reopened = SessionStore(str(self.path))
        saved = reopened.get(SID, OWNER)
        self.assertEqual(saved["messages"][-1][ORDINARY_ANSWER_BINDING], EXTENDED)
        self.assertIsNotNone(self.provenance(reopened))
        self.assertTrue(reopened.replace(SID, OWNER, reopened.public(saved)["messages"][:1],
                                         base_revision=reopened.history_revision(SID, saved)))
        self.assertNotIn("calculator_value", self.path.read_text(encoding="utf-8"))
        self.assertIsNone(self.provenance(SessionStore(str(self.path))))

    def test_legacy_ack_preflight_keeps_existing_completed_provenance(self):
        for proof in (ORIGINAL, EXTENDED):
            with self.subTest(extended=proof is EXTENDED):
                store = self.load(proof)
                record = store.get(SID, OWNER)
                public = store.public(record)["messages"]
                incoming = [{k: v for k, v in row.items()
                             if k in ("role", "content", "message_ref", "message_id", "trace")}
                            for row in public]
                incoming[-1]["model"] = "fixture-model"
                self.assertEqual(store._android43_ack_models(SID, OWNER, record, public, incoming, json.dumps),
                                 {"fixture-message": (ANSWER["content"], "fixture-model")})

    def test_invalid_or_changed_association_is_not_retained(self):
        for proof in ({**EXTENDED, "calculator_value": 409}, {**EXTENDED, "calculator_value": True},
                      {**EXTENDED, "status": "cancelled"}, {**ORIGINAL, "unexpected": 1}):
            with self.subTest(proof=proof):
                store = self.load(proof)
                self.assertIsNone(self.provenance(store))
        store = self.load(EXTENDED)
        record = store.get(SID, OWNER)
        messages = store.public(record)["messages"]
        messages[-1]["content"] = "修改后的正文"
        self.assertTrue(store.replace(SID, OWNER, messages,
                                      base_revision=store.history_revision(SID, record)))
        self.assertIsNone(self.provenance(store))
        self.assertNotIn("calculator_value", self.path.read_text(encoding="utf-8"))

    @patch.dict(os.environ)
    def test_default_off_direct_append_preserves_only_existing_calculation(self):
        os.environ.pop("FENVER_CALCULATOR_DISPLAY_WRITE", None)
        store = self.load(EXTENDED)
        ref = store.add_chat_user_message(SID, OWNER, "新问题", source_provider_id="fixture-provider")
        self.assertTrue(store.add_chat_assistant_message(
            SID, OWNER, "新回答", "new-message", user_message_ref=ref,
            ordinary_status="completed", calculator_value=408))
        reopened = SessionStore(str(self.path))
        record = reopened.get(SID, OWNER)
        self.assertEqual(record["messages"][1][ORDINARY_ANSWER_BINDING], EXTENDED)
        answer = record["messages"][-1]
        self.assertEqual(set(answer[ORDINARY_ANSWER_BINDING]), set(ORIGINAL))
        self.assertEqual(reopened.get_ordinary_answer_provenance(
            SID, OWNER, answer["message_ref"], base_revision=reopened.history_revision(SID, record)),
            {"user_message_ref": ref, "status": "completed", "source_provider_id": "fixture-provider"})
        self.assertEqual(set(reopened.calculator_displays(SID, OWNER, record)), {ANSWER_REF})

    def test_ordinary_writer_still_uses_original_format(self):
        store = SessionStore(str(self.path))
        session = store.create("fixture-provider", OWNER)
        sid = session["session_id"]
        ref = store.add_chat_user_message(sid, OWNER, "合成问题", source_provider_id="fixture-provider")
        self.assertTrue(store.add_chat_assistant_message(
            sid, OWNER, "完整原文", "fixture-message", user_message_ref=ref, ordinary_status="completed"))
        proof = store.get(sid, OWNER)["messages"][-1][ORDINARY_ANSWER_BINDING]
        self.assertEqual(set(proof), set(ORIGINAL))

