"""A3.1 contract coverage, on isolated test data only."""
from concurrent.futures import ThreadPoolExecutor
import json

import pytest

from app.core import config_store, device_context

DEVICE_A = "opaque-device-001"
DEVICE_B = "opaque-device-002"


def payload(device=DEVICE_A, **kwargs):
    fields = {"device_id": device, "permission": "accessibility", "share_intent": True,
              "nodes": [{"text":"普通屏幕标题", "depth":1}]}
    fields.update(kwargs)
    return device_context.DeviceContextPayload(**fields)


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setenv("FENVER_DEVICE_CONTEXT_ENABLED","on")
    obj = device_context.DeviceContextStore()
    monkeypatch.setattr(device_context,"context_store",obj)
    return obj


def test_legacy_absent_consent_and_invalid_opaque_id_refused(store):
    assert store.ingest(payload("old-phone",share_intent=False),"owner").status == 403
    for raw in ("short", "synthetic@example.invalid", "带验证码的设备标识哈哈哈哈哈哈"):
        refused=store.ingest(payload(raw),"owner")
        assert refused.status == 422
        assert refused.context_ref is None
    assert store.pending_count() == 0


def test_atomic_ref_replacement_owner_and_concurrent_consume(store):
    a=store.ingest(payload(),"owner")
    b=store.ingest(payload(),"owner")
    other=store.ingest(payload(DEVICE_B),"owner")
    different=store.ingest(payload(),"different")
    assert a.ok and b.ok and other.ok and different.ok
    assert a.context_ref != b.context_ref
    assert not store.has_ref("owner",a.context_ref)
    assert store.consume("different",b.context_ref) is None
    assert store.lookup("owner",DEVICE_A) is None
    with ThreadPoolExecutor(max_workers=8) as pool:
        answers=list(pool.map(lambda _:store.consume("owner",b.context_ref),range(8)))
    assert len([a for a in answers if a is not None]) == 1
    snap=next(a for a in answers if a is not None)
    assert "device_id" not in snap and "context_ref" not in snap
    assert store.has_ref("owner",other.context_ref)
    assert store.has_ref("different",different.context_ref)
    assert store.pending_count()==2


def test_config_generation_invalidation_on_unobserved_off_on_and_restore(store, monkeypatch, tmp_path):
    monkeypatch.delenv("FENVER_DEVICE_CONTEXT_ENABLED",raising=False)
    path=tmp_path/"config.json"
    monkeypatch.setenv("CONFIG_DB_PATH",str(path))
    # Restore process-global config after this isolated test. Generation is
    # monotonic and deliberately not reset to avoid reviving any grant.
    with config_store._lock:
        original=dict(config_store._config)
    try:
        config_store.apply_update({"device_context_enabled":True})
        a=store.ingest(payload(),"owner")
        assert a.ok and store.has_ref("owner",a.context_ref)
        # No context calls observe disabled state between these writes.
        config_store.apply_update({"device_context_enabled":False})
        config_store.apply_update({"device_context_enabled":True})
        assert not store.has_ref("owner",a.context_ref)
        b=store.ingest(payload(),"owner")
        assert b.ok
        config_store.restore(str(path))
        assert not store.has_ref("owner",b.context_ref)
        assert "_device_context_generation" not in json.loads(path.read_text("utf-8"))
    finally:
        with config_store._lock:
            config_store._config.clear()
            config_store._config.update(original)


def test_explicit_off_observed_invalidates_and_never_revives(store, monkeypatch):
    a=store.ingest(payload(),"owner")
    assert a.ok
    monkeypatch.setenv("FENVER_DEVICE_CONTEXT_ENABLED","off")
    assert not store.has_ref("owner",a.context_ref)
    assert store.status("owner")["enabled"] is False
    monkeypatch.setenv("FENVER_DEVICE_CONTEXT_ENABLED","on")
    assert store.consume("owner",a.context_ref) is None
    assert store.status("owner")["snapshot_count"]==0


@pytest.mark.parametrize("nodes", [
    [{"text":"EDIT_CANARY","editable":True}],
    [{"text":"REDACTED_FLAG_CANARY","redacted":True}],
    [{"text":"验证码"},{"text":"LABEL_VALUE_CANARY"}],
    [{"resource_id":"card number"},{"text":"RESOURCE_VALUE_CANARY"}],
    [{"text":"密\u200b码\nNORMALIZED_CANARY"}],
])
def test_redaction_patterns(store,nodes):
    grant=store.ingest(payload(nodes=nodes),"owner")
    assert grant.ok
    result=store.consume("owner",grant.context_ref)
    assert all(node["text"]==device_context.REDACTED for node in result["nodes"])


def test_expected_owner_mismatch_refuses_before_any_store_operation(client, store, monkeypatch):
    grant=store.ingest(payload(),"default_user")
    assert grant.ok
    expected="wrong-captured-owner"
    headers={"X-Fenver-Expected-Owner":expected}
    # The mismatch path must not even query or mutate either user's context.
    for name in ("status","revoke","ingest"):
        monkeypatch.setattr(store,name,lambda *a, **k:pytest.fail("store touched after owner mismatch"))
    for response in (
        client.get("/v1/device/context",headers=headers),
        client.post("/v1/device/context",headers=headers,json=payload().model_dump()),
        client.delete("/v1/device/context",headers=headers),
    ):
        assert response.status_code==409
        assert expected not in response.text
        assert response.headers["cache-control"]=="no-store"
    assert store.has_ref("default_user",grant.context_ref)


def test_header_revokes_exact_own_device_without_url_query(client, store, capsys):
    a=store.ingest(payload(DEVICE_A),"default_user")
    b=store.ingest(payload(DEVICE_B),"default_user")
    other=store.ingest(payload(DEVICE_A),"another-owner")
    assert a.ok and b.ok and other.ok
    response=client.delete("/v1/device/context",headers={
        "X-Fenver-Expected-Owner":"default_user",
        "X-Fenver-Device-Id":DEVICE_A,
    })
    assert response.status_code==200
    assert response.request.url.query==b""
    assert response.json()=={"ok":True,"revoked":1}
    assert not store.has_ref("default_user",a.context_ref)
    assert store.has_ref("default_user",b.context_ref)
    assert store.has_ref("another-owner",other.context_ref)
    output=capsys.readouterr()
    assert DEVICE_A not in output.out+output.err+response.text
    # Older callers may still use an exact legacy URL query.
    legacy=client.delete("/v1/device/context",params={"device_id":DEVICE_B})
    assert legacy.json()=={"ok":True,"revoked":1}
    assert store.has_ref("another-owner",other.context_ref)


@pytest.mark.parametrize("headers,params",[
    ([("X-Fenver-Device-Id",DEVICE_A),("X-Fenver-Device-Id",DEVICE_A)], []),
    ([("X-Fenver-Device-Id",DEVICE_A)], [("device_id",DEVICE_A)]),
    ([("X-Fenver-Device-Id",DEVICE_A)], [("device_id",DEVICE_B)]),
    ([], [("device_id",DEVICE_A),("device_id",DEVICE_B)]),
    ([("X-Fenver-Device-Id","invalid-sensitive-id@example.invalid")], []),
    ([("X-Fenver-Device-Id","")], []),
])
def test_ambiguous_or_invalid_device_selection_never_revokes_all(
        client, store, monkeypatch, headers, params, capsys):
    a=store.ingest(payload(DEVICE_A),"default_user")
    b=store.ingest(payload(DEVICE_B),"default_user")
    assert a.ok and b.ok
    monkeypatch.setattr(store,"revoke",lambda *a,**kw:pytest.fail("ambiguous revoke touched store"))
    response=client.delete("/v1/device/context",headers=headers,params=params)
    assert response.status_code==422
    output=capsys.readouterr()
    assert DEVICE_A not in response.text+output.out+output.err
    assert DEVICE_B not in response.text+output.out+output.err
    assert "invalid-sensitive-id@example.invalid" not in response.text+output.out+output.err
    assert response.headers["cache-control"]=="no-store"
    assert store.has_ref("default_user",a.context_ref)
    assert store.has_ref("default_user",b.context_ref)


def test_device_header_still_respects_expected_owner(client, store, monkeypatch):
    grant=store.ingest(payload(),"default_user")
    monkeypatch.setattr(store,"revoke",lambda *a,**kw:pytest.fail("wrong owner touched store"))
    response=client.delete("/v1/device/context",headers={
        "X-Fenver-Expected-Owner":"other-owner",
        "X-Fenver-Device-Id":DEVICE_A,
    })
    assert response.status_code==409
    assert "other-owner" not in response.text
    assert store.has_ref("default_user",grant.context_ref)


@pytest.mark.parametrize("label", [
    {"text":"登录密码："},
    {"text":"账户密码"},
    {"resource_id":"login_password_label"},
    {"resource_id":"com.example:id/login_password_label"},
])
def test_prefixed_sensitive_label_redacts_adjacent_value(store,label):
    grant=store.ingest(payload(nodes=[label, {"text":"SYNTHETIC_ADJACENT_VALUE"}]),"owner")
    assert grant.ok
    snap=store.consume("owner",grant.context_ref)
    assert snap["nodes"][1]["text"]==device_context.REDACTED
    assert "SYNTHETIC_ADJACENT_VALUE" not in device_context.render_for_model(snap)


def test_sensitive_value_does_not_redact_unrelated_next_caption(store):
    grant=store.ingest(payload(nodes=[{"text":"密码 hunter2"}, {"text":"普通可见提示"}]),"owner")
    snap=store.consume("owner",grant.context_ref)
    assert snap["nodes"][0]["text"]==device_context.REDACTED
    assert snap["nodes"][1]["text"]=="普通可见提示"


@pytest.mark.parametrize("raw", [
    '{"device_id":"opaque-device-001","permission":"accessibility","share_intent":false,"share_intent":true}',
    '{"device_id":"opaque-device-001","permission":"accessibility","share_intent":true,"share_intent":true}',
    '{"device_id":"opaque-device-002","device_id":"opaque-device-001","permission":"accessibility","share_intent":true}',
    '{"device_id":"opaque-device-001","permission":"accessibility","share_intent":true,"nodes":[{"password":true,"password":false,"text":"SYNTH_DUPLICATE_VALUE"}]}',
    '{"device_id":"opaque-device-001","permission":"accessibility","share_intent":true,"nodes":[{"text":"SYNTH_DUPLICATE_VALUE","text":"SYNTH_DUPLICATE_VALUE"}]}',
])
def test_duplicate_json_keys_reject_ambiguous_consent_or_node(client,store,raw,capsys):
    response=client.post("/v1/device/context",content=raw,
                         headers={"Content-Type":"application/json"})
    assert response.status_code==422, response.text
    assert response.headers["cache-control"]=="no-store"
    assert "context_ref" not in response.json()
    assert store.pending_count()==0
    output=capsys.readouterr()
    assert "SYNTH_DUPLICATE_VALUE" not in response.text+output.out+output.err
    assert DEVICE_A not in response.text+output.out+output.err
