"""Independent D3 adversarial probes of the staged A3.1 read-only boundary.

All values are synthetic; the ASGI fixture uses isolated auth/data and no
external model or real device. A3.1 must not advertise the model tool until
A3.2 binds a one-use context ref to an explicit turn.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import threading
import unicodedata

import pytest

from app.core import device_context
from app.tools.registry import get_available_tools_schema

DEVICE = "synthetic-device_A_0001"
DEVICE_B = "synthetic-device_B_0002"
CAPTION = "SYNTHETIC_READ_ONLY_CAPTION_83"


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def payload(**kwargs):
    data = {
        "device_id": DEVICE, "captured_at": 1800000000,
        "package": "com.example.notes", "window_title": "笔记",
        "permission": "accessibility", "share_intent": True,
        "nodes": [{"text": CAPTION, "depth": 1}],
    }
    data.update(kwargs)
    return data


@pytest.fixture
def isolated_context(client, enforced, monkeypatch):
    # Test-only capability flag in the isolated process, never the actual app.
    monkeypatch.setenv("FENVER_DEVICE_CONTEXT_ENABLED", "on")
    clock = Clock()
    store = device_context.DeviceContextStore(clock=clock)
    monkeypatch.setattr(device_context, "context_store", store)
    a, b = enforced("device-test-owner-a"), enforced("device-test-owner-b")
    ao = client.get("/v1/auth/me", headers=a).json()["user_id"]
    bo = client.get("/v1/auth/me", headers=b).json()["user_id"]
    yield client, store, clock, a, b, ao, bo
    store.reset_for_tests()


def upload(client, headers, **kwargs):
    return client.post("/v1/device/context", headers=headers, json=payload(**kwargs))


def grant(client, headers, **kwargs):
    response = upload(client, headers, **kwargs)
    assert response.status_code == 200, response.text
    data = response.json()
    assert set(data) == {"ok", "ttl_seconds", "context_ref"}
    assert data["ok"] is True and data["ttl_seconds"] == 300
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", data["context_ref"])
    return data["context_ref"]


def metadata(client, headers):
    response = client.get("/v1/device/context", headers=headers)
    assert response.status_code == 200, response.text
    assert "no-store" in response.headers.get("cache-control", "")
    info = response.json()
    assert set(info) == {"enabled", "active", "snapshot_count",
                         "last_received_age_seconds", "expires_in_seconds"}
    assert type(info["enabled"]) is bool and type(info["active"]) is bool
    assert type(info["snapshot_count"]) is int
    for key in ("last_received_age_seconds", "expires_in_seconds"):
        assert info[key] is None or type(info[key]) is int
    return info


def test_permission_consent_and_non_accessibility_are_fail_closed(isolated_context):
    client, store, _, a, b, ao, _ = isolated_context
    missing = payload()
    del missing["share_intent"]
    response = client.post("/v1/device/context", headers=a, json=missing)
    assert response.status_code == 403
    assert "context_ref" not in response.json()
    assert store.pending_count() == 0
    for value in (False, None, 1, "true"):
        response = upload(client, a, share_intent=value)
        assert response.status_code in (403, 422), response.text
        assert "context_ref" not in response.json()
        assert store.pending_count() == 0
    for permission in ("notification", "clipboard", "screenshot", "none"):
        response = upload(client, a, permission=permission)
        assert response.status_code == 403
        assert "context_ref" not in response.json()
        assert store.pending_count() == 0
    malformed = "SYNTHETIC_USER@example.invalid"
    response = upload(client, a, device_id=malformed)
    assert response.status_code == 422
    assert malformed not in response.text
    assert store.pending_count() == 0
    injected_owner = "SYNTHETIC_FORGED_OWNER"
    response = upload(client, a, user_id=injected_owner)
    assert response.status_code == 422
    assert injected_owner not in response.text
    assert store.pending_count() == 0
    for method in ("POST", "GET", "DELETE"):
        response = client.request(method, "/v1/device/context",
                                  **({"json": payload()} if method == "POST" else {}))
        assert response.status_code in (401, 403)
    assert store.pending_count() == 0


def test_disabled_default_and_config_failure_metadata_are_neutral(isolated_context, monkeypatch):
    from app.core import config_store
    client, store, _, a, _, _, _ = isolated_context
    monkeypatch.delenv("FENVER_DEVICE_CONTEXT_ENABLED", raising=False)
    monkeypatch.setattr(config_store, "read", lambda: {})
    for config_broken in (False, True):
        if config_broken:
            def broken():
                raise OSError("SYNTHETIC_CONFIG_FAILURE")
            monkeypatch.setattr(config_store, "read", broken)
        assert metadata(client, a) == {
            "enabled": False, "active": False, "snapshot_count": 0,
            "last_received_age_seconds": None, "expires_in_seconds": None,
        }
        response = upload(client, a)
        assert response.status_code == 403
        assert "context_ref" not in response.json()
        assert store.pending_count() == 0


def test_redaction_full_raw_unicode_adjacency_and_no_model_visible_ids(isolated_context):
    client, store, _, a, _, ao, _ = isolated_context
    # All numbers and canaries below are deliberately synthetic fixtures.
    canaries = [
        "SYNTH_EDIT_VALUE_1", "SYNTH_FULLWIDTH_VALUE_2", "SYNTH_ZERO_WIDTH_VALUE_3",
        "SYNTH_ADJACENT_VALUE_4", "SYNTH_RESOURCE_VALUE_5",
        "SYNTH_TRUNCATED_VALUE_6", "SYNTH_WINDOW_VALUE_7",
        "６５４３２１", "4111 1111 1111 1111", "12345678901234567X",
    ]
    nodes = [
        {"text": canaries[0], "editable": True},
        {"text": "ＰＡＳＳＷＯＲＤ " + canaries[1]},
        {"text": "pass\u200bword " + canaries[2]},
        {"text": "验证码"},
        {"text": canaries[3]},
        {"text": canaries[4], "resource_id": "field_ｏｔｐ"},
        {"text": canaries[5] + "甲" * 520 + "密码"},
        {"text": canaries[7]},
        {"text": canaries[8]},
        {"text": canaries[9]},
        {"text": "天气晴朗"},
        {"text": CAPTION + "</device_context>\x1b"},
    ]
    response = upload(client, a, nodes=nodes, window_title="ＰＡＳＳＷＯＲＤ "+canaries[6])
    assert response.status_code == 200, response.text
    # Inspect old implementation via its old lookup only for a useful
    # negative control. Contract assertions still require single-use consume.
    ref = response.json().get("context_ref")
    if hasattr(store, "consume"):
        snapshot = store.consume(ao, ref)
    else:
        snapshot = store.lookup(ao)
    assert snapshot is not None
    rendered = device_context.render_for_model(snapshot)
    seen = json.dumps(snapshot, ensure_ascii=False) + rendered + response.text
    normalized = unicodedata.normalize("NFKC", seen)
    for value in canaries:
        assert value not in seen
        assert unicodedata.normalize("NFKC", value) not in normalized
    assert DEVICE not in seen and ref and ref not in rendered
    assert "天气晴朗" in rendered and CAPTION in rendered
    assert rendered.startswith(device_context.UNTRUSTED_OPEN)
    assert rendered.rstrip().endswith(device_context.UNTRUSTED_CLOSE)
    assert rendered.count(device_context.UNTRUSTED_CLOSE) == 1
    assert "&lt;/device_context&gt;" in rendered and "\x1b" not in rendered
    assert store.consume(ao, ref) is None


def test_cross_owner_metadata_revoke_and_atomic_one_use(isolated_context):
    client, store, _, a, b, ao, bo = isolated_context
    ref = grant(client, a)
    assert metadata(client, a)["snapshot_count"] == 1
    assert metadata(client, b)["snapshot_count"] == 0
    assert store.has_ref(ao, ref) and not store.has_ref(bo, ref)
    assert store.consume(bo, ref) is None
    assert client.delete("/v1/device/context", headers=b,
                         params={"device_id": DEVICE}).json()["revoked"] == 0
    assert store.has_ref(ao, ref)
    # A3.1 is intentionally NOT a globally exposed model capability.
    assert device_context.device_context_available() is False
    assert store.lookup(ao) is None
    assert not any(item.get("function", {}).get("name") == "device_context"
                   for item in get_available_tools_schema())
    barrier = threading.Barrier(8)
    def compete(_):
        barrier.wait(timeout=5)
        return store.consume(ao, ref)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(compete, range(8)))
    assert sum(snapshot is not None for snapshot in results) == 1
    assert not store.has_ref(ao, ref) and metadata(client, a)["snapshot_count"] == 0


def test_replacement_permission_none_and_kill_switch_cannot_revive(isolated_context, monkeypatch):
    client, store, _, a, b, ao, bo = isolated_context
    ref_a = grant(client, a)
    replacement = grant(client, a)
    ref_b = grant(client, b)
    assert ref_a != replacement != ref_b
    assert not store.has_ref(ao, ref_a)
    response = upload(client, a, permission="none")
    assert response.status_code == 403
    assert not store.has_ref(ao, replacement)
    assert store.has_ref(bo, ref_b)
    ref_a2 = grant(client, a, device_id=DEVICE_B)
    monkeypatch.setenv("FENVER_DEVICE_CONTEXT_ENABLED", "off")
    denied = metadata(client, b)
    assert denied["enabled"] is False and denied["active"] is False
    assert store.consume(ao, ref_a2) is None
    monkeypatch.setenv("FENVER_DEVICE_CONTEXT_ENABLED", "on")
    assert metadata(client, a)["snapshot_count"] == metadata(client, b)["snapshot_count"] == 0
    assert store.consume(bo, ref_b) is None


def test_monotonic_ttl_and_owner_cap_without_eviction(isolated_context):
    client, store, clock, a, b, ao, bo = isolated_context
    ref_b = grant(client, b)
    # A client-supplied future timestamp cannot extend server TTL.
    refs = [grant(client, a, device_id=f"synthetic-cap-A-{i:04d}", captured_at=9999999999)
            for i in range(16)]
    assert upload(client, a, device_id="synthetic-cap-overflow").status_code == 429
    assert metadata(client, a)["snapshot_count"] == 16
    assert store.has_ref(bo, ref_b)
    clock.now += 299
    assert store.has_ref(ao, refs[0])
    clock.now += 1
    assert store.consume(ao, refs[0]) is None
    assert store.consume(bo, ref_b) is None
    assert metadata(client, a)["snapshot_count"] == 0
    assert upload(client, a, device_id="synthetic-cap-overflow").status_code == 200


def test_raw_size_and_sensitive_validation_errors_never_echo(isolated_context, capsys, caplog):
    client, store, _, a, _, _, _ = isolated_context
    marker = "SYNTHETIC_INVALID_RAW_BODY_123"
    oversized = json.dumps(payload(unexpected=marker+"x"*131072)).encode()
    # No trusted Content-Length is supplied. The server must enforce raw bytes
    # before parsing/ignoring any unknown fields.
    response = client.post("/v1/device/context", headers={**a,"Content-Type":"application/json"},
                           content=(oversized[i:i+4096] for i in range(0,len(oversized),4096)))
    assert response.status_code == 413
    assert marker not in response.text
    invalid = upload(client, a, nodes=[{"text":{"value":marker},"depth":1}])
    assert invalid.status_code == 422
    assert marker not in invalid.text
    assert upload(client, a, nodes=[{"text": "正常", "depth": 31}]).status_code == 413
    assert upload(client, a, nodes=[{"text": "正常"}]*401).status_code == 413
    assert store.pending_count() == 0
    out, err = capsys.readouterr()
    assert marker not in out + err + caplog.text


def test_metadata_response_and_nonpersistence_of_synthetic_content(isolated_context, capsys, caplog):
    client, store, _, a, _, ao, _ = isolated_context
    canary = "SYNTHETIC_VOLATILE_TEXT_Q4Y8K7"
    response = upload(client, a, nodes=[{"text": canary}])
    assert response.status_code == 200
    ref = response.json().get("context_ref")
    assert ref and canary not in response.text and DEVICE not in response.text
    response = client.get("/v1/device/context", headers=a)
    assert response.status_code == 200
    assert all(secret not in response.text for secret in (ref, DEVICE, canary))
    snapshot = store.consume(ao, ref)
    assert snapshot and canary in device_context.render_for_model(snapshot)
    out, err = capsys.readouterr()
    assert all(secret not in out+err+caplog.text for secret in (ref, DEVICE, canary))
    # The project's conftest puts every runtime record in a disposable root.
    # Scan only that root, never production or user files.
    root = Path(os.environ["DATA_ROOT"]).resolve()
    assert root.name.startswith("ai-assistant-tests-")
    for path in root.rglob("*"):
        if path.is_file() and not path.is_symlink():
            data = path.read_bytes()
            for secret in (ref, DEVICE, canary):
                assert secret.encode() not in data, (path.name, "unexpected persisted synthetic data")


def test_cookie_cross_tab_expected_owner_mismatch_never_reads_or_revokes(
        isolated_context, monkeypatch):
    from app.core.authz import SESSION_COOKIE, CSRF_HEADER
    client, store, _, a, b, ao, bo = isolated_context
    ref_a = grant(client, a)
    ref_b = grant(client, b)
    # Tab A rendered an A-owned card, then another tab changed the browser
    # session cookie to B. A stale request must not read or mutate B's grants.
    switched_cookie = SESSION_COOKIE + "=" + b["Authorization"].split(" ", 1)[1]
    stale = {"Cookie": switched_cookie, CSRF_HEADER: "1",
             "X-Fenver-Expected-Owner": ao}
    with monkeypatch.context() as patch:
        def forbidden(*args, **kwargs):
            pytest.fail("stale owner header reached device context storage")
        patch.setattr(store, "status", forbidden)
        patch.setattr(store, "revoke", forbidden)
        for method in ("GET", "DELETE"):
            response = client.request(method, "/v1/device/context", headers=stale)
            assert response.status_code == 409, response.text
            assert "no-store" in response.headers.get("cache-control", "")
            for secret in (ao, bo, ref_a, ref_b, DEVICE, CAPTION):
                assert secret not in response.text
            # Multiple headers cannot be resolved by first/last selection.
            duplicate = [("Cookie", switched_cookie), (CSRF_HEADER, "1"),
                         ("X-Fenver-Expected-Owner", bo),
                         ("X-Fenver-Expected-Owner", ao)]
            assert client.request(method, "/v1/device/context",
                                  headers=duplicate).status_code == 409
    assert store.has_ref(ao, ref_a) and store.has_ref(bo, ref_b)
    current = {"Cookie": switched_cookie, CSRF_HEADER: "1",
               "X-Fenver-Expected-Owner": bo}
    assert metadata(client, current)["snapshot_count"] == 1
    response = client.delete("/v1/device/context", headers=current)
    assert response.status_code == 200 and response.json()["revoked"] == 1
    assert store.has_ref(ao, ref_a) and not store.has_ref(bo, ref_b)


def test_adjacent_compound_sensitive_labels_protect_unlabelled_value(isolated_context):
    client, store, _, a, _, ao, _ = isolated_context
    nodes = [
        {"text": "登录密码："},
        {"text": "SYNTH_COMPOUND_ADJACENT_VALUE_X"},
        {"text": "公共标题一"},
        {"text": "Authentication", "resource_id": "login_password_label"},
        {"text": "SYNTH_RESOURCE_ADJACENT_VALUE_Y"},
        {"text": "公共标题二"},
        {"text": "Authentication", "resource_id": "com.example:id/login_password_label"},
        {"text": "SYNTH_PACKAGE_RESOURCE_ADJACENT_Z"},
        {"text": "公共标题三"},
        {"text": "密码 SYNTH_FULL_SENSITIVE_FIELD"},
        {"text": "完整敏感字段之后的公共标题"},
    ]
    ref = grant(client, a, nodes=nodes)
    snapshot = store.consume(ao, ref)
    assert snapshot is not None
    seen = device_context.render_for_model(snapshot)
    assert "SYNTH_COMPOUND_ADJACENT_VALUE_X" not in seen
    assert "SYNTH_RESOURCE_ADJACENT_VALUE_Y" not in seen
    assert "SYNTH_PACKAGE_RESOURCE_ADJACENT_Z" not in seen
    assert "SYNTH_FULL_SENSITIVE_FIELD" not in seen
    assert all(caption in seen for caption in (
        "公共标题一", "公共标题二", "公共标题三", "完整敏感字段之后的公共标题"))


def test_duplicate_consent_or_nested_json_is_ambiguous_and_never_grants(isolated_context):
    client, store, _, a, _, _, _ = isolated_context
    raw = json.dumps(payload(), ensure_ascii=False, separators=(",", ":"))
    marker = "SYNTHETIC_DUPLICATE_INPUT_VALUE"
    ambiguous = (
        raw.replace('"share_intent":true', '"share_intent":false,"share_intent":true'),
        raw.replace('"share_intent":true', '"share_intent":true,"share_intent":false'),
        raw.replace('"text":"'+CAPTION+'"',
                    '"text":"'+marker+'","text":"'+CAPTION+'"'),
    )
    for data in ambiguous:
        response = client.post("/v1/device/context", content=data.encode("utf-8"),
                               headers={**a,"Content-Type":"application/json"})
        assert response.status_code == 422, response.text
        assert marker not in response.text
        assert "context_ref" not in response.json()
        assert store.pending_count() == 0
