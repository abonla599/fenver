"""Pin the actual service entry points; storage tests exercise real writes."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAIN = ROOT / "backend/app/main.py"
STORE = ROOT / "backend/app/session/session_store.py"


def _function(tree, name):
    return next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)


def _calls(node, method):
    return [n for n in ast.walk(node) if isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute) and n.func.attr == method]


def _keyword(call, key):
    return next(k.value for k in call.keywords if k.arg == key)


def test_sync_and_stream_share_exact_assistant_binding_and_never_use_client_hint():
    tree = ast.parse(MAIN.read_text(encoding="utf-8"))
    sync = _function(tree, "chat")
    producer = _function(tree, "_produce_stream")
    for scope, expected_count, quote_name in ((sync, 1, "quote"), (producer, 2, "reply_to")):
        writes = _calls(scope, "add_chat_assistant_message")
        receipts = _calls(scope, "add_chat_user_message")
        assert len(writes) == expected_count and len(receipts) == 1
        assert receipts[0].lineno < min(call.lineno for call in writes)
        for write in writes:
            ref = _keyword(write, "user_message_ref")
            quote = _keyword(write, "reply_to")
            assert isinstance(ref, ast.Name) and ref.id == "user_message_ref"
            assert isinstance(quote, ast.Name) and quote.id == quote_name
    claim = _calls(producer, "claim_message_save")
    assert len(claim) == 2
    assert all(first < second for first, second in zip(
        sorted(n.lineno for n in claim),
        sorted(n.lineno for n in _calls(producer, "add_chat_assistant_message"))))
    assert "run.reply_to = quote" in MAIN.read_text(encoding="utf-8")
    assert "request.reply_user_ref" not in MAIN.read_text(encoding="utf-8")


def test_history_replacement_never_reads_client_assistant_binding():
    tree = ast.parse(STORE.read_text(encoding="utf-8"))
    entry = ast.get_source_segment(STORE.read_text(encoding="utf-8"), _function(tree, "_entry"))
    replace = ast.get_source_segment(STORE.read_text(encoding="utf-8"), _function(tree, "replace"))
    assert "reply_user_ref" not in entry and "reply_user_ref" not in replace
    assert "self._prune_assistant_quote_links(cleaned)" in replace
