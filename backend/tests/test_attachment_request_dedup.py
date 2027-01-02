"""Synthetic request-local attachment deduplication, never real user data."""
import ast
import base64
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.core import uploads


@pytest.fixture
def sandbox(tmp_path):
    store = uploads.UploadStore(str(tmp_path / "files"))
    with patch.object(uploads, "store", store):
        yield store


def test_repeated_long_text_once_and_exact_original(sandbox):
    body = "中文数据" * 6000
    rec = sandbox.save("long.txt", body.encode(), owner="alice")
    ident = rec["id"]
    with patch.object(sandbox, "read_text", wraps=sandbox.read_text) as reads:
        single = uploads.build_user_content("总结", [ident], False, "alice")
        reads.reset_mock()
        repeated = uploads.build_user_content("总结", [ident] * 5, False, "alice")
        assert repeated == single
        assert reads.call_count == 1
    assert "已截断" in repeated
    path = Path(sandbox.get(ident, "alice")["path"])
    assert path.read_bytes() == body.encode()


def test_preserve_first_occurrence_and_distinct_ids_even_same_filename(sandbox):
    a = sandbox.save("same.txt", b"first", owner="alice")["id"]
    b = sandbox.save("same.txt", b"second", owner="alice")["id"]
    out = uploads.build_user_content("read", [b, a, b, a], False, "alice")
    assert out == uploads.build_user_content("read", [b, a], False, "alice")
    assert out.index("second") < out.index("first")
    assert out.count("[附件 same.txt]") == 2


def test_invalid_owner_or_deleted_never_hidden_by_dedup(sandbox):
    a = sandbox.save("ok.txt", b"first", owner="alice")["id"]
    b = sandbox.save("private.txt", b"other owner", owner="bob")["id"]
    with pytest.raises(uploads.UploadError):
        uploads.build_user_content("read", [a, a, b, b], False, "alice")
    sandbox.delete(a, "alice")
    with pytest.raises(uploads.UploadError):
        uploads.build_user_content("read", [a, a], False, "alice")


def test_same_image_once_not_text_fallback(sandbox):
    # Genuine small PNG, decoded and validated by the existing upload path.
    import struct, zlib
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + chunk(b"IEND", b""))
    a = sandbox.save("image.png", png, owner="alice")["id"]
    with patch.object(sandbox, "data_uri", wraps=sandbox.data_uri) as reads:
        parts = uploads.build_user_content("read", [a, a], True, "alice")
        assert len(parts) == 2 and reads.call_count == 1
        assert parts[1]["image_url"]["url"].endswith(base64.b64encode(png).decode())
    with pytest.raises(uploads.UploadError):
        uploads.build_user_content("read", [a, a], False, "alice")


def test_real_prepare_chat_function_history_matches_prompt(sandbox):
    # Execute exact _prepare_chat body with only unrelated service dependencies
    # stubbed; does not import the production app or call a provider.
    source = Path(__file__).resolve().parents[1] / "app/main.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    func = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_prepare_chat")
    scope = dict(ChatRequest=object, Principal=object, provider_store=SimpleNamespace(resolve=lambda *a, **k: {"supports_vision": False}),
                 thinking_request_index=lambda *a: None, build_user_content=uploads.build_user_content, upload_store=sandbox)
    exec(compile(ast.Module(body=[func], type_ignores=[]), str(source), "exec"), scope)
    a = sandbox.save("one.txt", b"one", owner="alice")["id"]
    b = sandbox.save("two.txt", b"two", owner="alice")["id"]
    req = SimpleNamespace(messages=[{"role":"user","content":"read"}], provider="synthetic", model=None,
                          thinking_level=None, attachments=[b, a, b, a])
    _, messages, history, _ = scope["_prepare_chat"](req, SimpleNamespace(user_id="alice"))
    assert history == "read\n[附件] two.txt、one.txt"
    assert messages[-1]["content"] == uploads.build_user_content("read", [b, a], False, "alice")
    assert req.attachments == [b, a, b, a] and req.messages == [{"role":"user","content":"read"}]
