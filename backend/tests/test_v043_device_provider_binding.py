"""A3.1 metadata-only route binding, real owner-authenticated router and synthetic stores."""
from concurrent.futures import ThreadPoolExecutor
import re

import pytest

from app.core import config_store, device_context, providers

OWNER = "default_user"
OTHER = "other-fixture"
HEADERS = {"X-Fenver-Expected-Owner": OWNER}
ENDPOINT = "/v1/device/context/provider-binding"
CONTEXT = "/v1/device/context"
DEVICE = "opaque-device-binding-fixture"


@pytest.fixture
def bound(monkeypatch, tmp_path):
    monkeypatch.setenv("FENVER_DEVICE_CONTEXT_ENABLED", "1")
    context = device_context.DeviceContextStore()
    provider_store = providers.ProviderStore(str(tmp_path / "providers.json"))
    common = {"label": "Synthetic service", "model": "fixture-model",
              "base_url": "https://original-fixture.invalid/v1",
              "api_key": "synthetic-noncredential", "is_default": True}
    first = provider_store.upsert({**common, "id": "shared-fixture"})
    owned = provider_store.upsert({**common, "id": "owned-fixture", "owner": OWNER})
    foreign = provider_store.upsert({**common, "id": "foreign-fixture", "owner": OTHER})
    monkeypatch.setattr(providers, "store", provider_store)
    monkeypatch.setattr(device_context, "context_store", context)
    return context, provider_store, first, owned, foreign


def request_payload(record):
    return {"provider": record["id"], "model": record["model"]}


def mint(client, record):
    response = client.post(ENDPOINT, json=request_payload(record), headers=HEADERS)
    assert response.status_code == 200, response.text
    assert set(response.json()) == {"binding_ref"}
    assert response.headers["cache-control"] == "no-store"
    token = response.json()["binding_ref"]
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", token)
    return token


def capture(token=None, record=None, **extra):
    data = {"device_id": DEVICE, "permission": "accessibility", "share_intent": True,
            "nodes": [{"text": "SyntheticScreenBoundaryCanary"}]}
    if record is not None:
        data.update(**request_payload(record), binding_ref=token)
    data.update(extra)
    return data


def grant(client, record, token):
    response = client.post(CONTEXT, json=capture(token, record), headers=HEADERS)
    assert response.status_code == 200, response.text
    assert set(response.json()) == {"ok", "ttl_seconds", "context_ref"}
    return response.json()["context_ref"]


def test_metadata_preflight_exact_owned_shared_no_secret_or_snapshot(client, bound, capsys):
    context, provider_store, first, owned, foreign = bound
    shared = mint(client, first)
    assert shared == mint(client, first)
    assert shared != mint(client, owned)
    assert shared != device_context.provider_binding_ref(OTHER, first["id"], first["model"])
    for data in (request_payload(foreign), {"provider":"missing-id", "model":first["model"]},
                 {**request_payload(first), "model":"wrong-model"}):
        response = client.post(ENDPOINT, json=data, headers=HEADERS)
        assert response.status_code == 403
        assert "binding_ref" not in response.json()
        assert response.headers["cache-control"] == "no-store"
    assert context.pending_count() == 0
    logged = capsys.readouterr()
    assert shared not in logged.out + logged.err
    assert first["api_key"] not in logged.out + logged.err
    assert first["base_url"] not in logged.out + logged.err


@pytest.mark.parametrize("headers", [{}, {"X-Fenver-Expected-Owner": OTHER},
                  [("X-Fenver-Expected-Owner", OWNER), ("X-Fenver-Expected-Owner", OWNER)]])
def test_binding_header_prevents_lookup_on_stale_owner(client, bound, monkeypatch, headers):
    _, provider_store, first, _, _ = bound
    def forbidden(*args):
        pytest.fail("provider lookup before owner fence")
    monkeypatch.setattr(provider_store, "get", forbidden)
    response = client.post(ENDPOINT, json=request_payload(first), headers=headers)
    assert response.status_code == 409


@pytest.mark.parametrize("raw", [
    '{"provider":"shared-fixture","provider":"foreign-fixture","model":"fixture-model"}',
    '{"provider":"shared-fixture","model":"fixture-model","model":"fixture-model"}',
    '{"provider":"shared-fixture","model":"fixture-model","nodes":[]}',
    '{"provider":true,"model":"fixture-model"}',
    '{"provider":"","model":"fixture-model"}',
    '{"provider":"shared-fixture","model":null}',
])
def test_strict_preflight_rejects_duplicate_extra_wrong_shape(client, bound, monkeypatch, raw):
    _, provider_store, _, _, _ = bound
    monkeypatch.setattr(provider_store, "get", lambda *_: pytest.fail("lookup malformed request"))
    response = client.post(ENDPOINT, content=raw, headers={**HEADERS, "Content-Type":"application/json"})
    assert response.status_code == 422
    assert "binding_ref" not in response.json()


def test_preflight_body_limit_and_feature_off_no_lookup(client, bound, monkeypatch):
    _, provider_store, first, _, _ = bound
    monkeypatch.setattr(provider_store, "get", lambda *_: pytest.fail("lookup disabled/overlimit"))
    assert client.post(ENDPOINT, content=b"x"*4097, headers=HEADERS).status_code == 413
    monkeypatch.setenv("FENVER_DEVICE_CONTEXT_ENABLED","0")
    assert client.post(ENDPOINT, json=request_payload(first), headers=HEADERS).status_code == 403


def test_bound_upload_rejects_missing_header_partial_foreign_and_wrong_token(client,bound):
    context, _, first, _, foreign = bound
    token = mint(client,first)
    assert client.post(CONTEXT,json=capture(token,first)).status_code == 409
    for raw, status in (
        (capture(provider=first["id"]),400),
        (capture("x"*43,first),403),
        (capture(token,foreign),403),
        (capture(token,{**first,"model":"wrong-model"}),403),
    ):
        result = client.post(CONTEXT,json=raw,headers=HEADERS)
        assert result.status_code == status
        assert "context_ref" not in result.json()
    assert context.pending_count() == 0


def test_exact_binding_no_leak_atomic_single_use_and_unbound_compatibility(client,bound):
    context, _, first, owned, _ = bound
    token = mint(client,first)
    other_token = mint(client,owned)
    ref = grant(client,first,token)
    assert not context.has_ref(OWNER,ref)
    assert not context.has_ref(OTHER,ref,expected_binding=token)
    assert context.consume(OWNER,ref) is None
    assert context.consume(OWNER,ref,expected_binding=other_token) is None
    assert context.has_ref(OWNER,ref,expected_binding=token)
    with ThreadPoolExecutor(max_workers=8) as pool:
        outputs=list(pool.map(lambda _:context.consume(OWNER,ref,expected_binding=token),range(8)))
    results=[item for item in outputs if item]
    assert len(results)==1
    snapshot=results[0]
    assert set(snapshot)=={"captured_at","package","window_title","permission","nodes"}
    assert token not in str(snapshot) and first["api_key"] not in str(snapshot)
    assert "SyntheticScreenBoundaryCanary" in device_context.render_for_model(snapshot)
    legacy=client.post(CONTEXT,json=capture()).json()["context_ref"]
    assert context.has_ref(OWNER,legacy)
    assert not context.has_ref(OWNER,legacy,expected_binding=token)
    assert context.consume(OWNER,legacy,expected_binding=token) is None
    assert context.consume(OWNER,legacy) is not None


@pytest.mark.parametrize("change", [{"base_url":"https://replaced-fixture.invalid/v1"},
     {"api_key":"different-synthetic-noncredential"}, {"paid_by":"user"}, {"supports_vision":True}])
def test_exact_route_change_invalidates_preflight_and_bound_grant(client,bound,change):
    context, provider_store, first, _, _ = bound
    old = mint(client,first)
    ref = grant(client,first,old)
    provider_store.upsert({**first, **change})
    refreshed = mint(client,first)
    assert refreshed != old
    response = client.post(CONTEXT,json=capture(old,first),headers=HEADERS)
    assert response.status_code == 403
    assert context.consume(OWNER,ref,expected_binding=refreshed) is None
    assert context.has_ref(OWNER,ref,expected_binding=old)


def test_binding_generation_off_on_and_env_observation_never_revive(client,bound,monkeypatch,tmp_path):
    context, _, first, _, _ = bound
    old = mint(client,first)
    ref = grant(client,first,old)
    monkeypatch.setenv("FENVER_DEVICE_CONTEXT_ENABLED","0")
    assert client.post(ENDPOINT,json=request_payload(first),headers=HEADERS).status_code==403
    monkeypatch.setenv("FENVER_DEVICE_CONTEXT_ENABLED","1")
    assert mint(client,first)!=old
    assert not context.has_ref(OWNER,ref,expected_binding=old)
    old = mint(client,first)
    ref = grant(client,first,old)
    # Even a direct feature check (e.g. render/dispatch guard), without a
    # store access, must observe OFF then ON and invalidate old bindings.
    monkeypatch.setenv("FENVER_DEVICE_CONTEXT_ENABLED","0")
    assert not device_context.feature_enabled()
    monkeypatch.setenv("FENVER_DEVICE_CONTEXT_ENABLED","1")
    assert device_context.feature_enabled()
    assert mint(client,first)!=old
    assert not context.has_ref(OWNER,ref,expected_binding=old)

    monkeypatch.delenv("FENVER_DEVICE_CONTEXT_ENABLED",raising=False)
    monkeypatch.setenv("CONFIG_DB_PATH",str(tmp_path/"config.json"))
    with config_store._lock:
        original=dict(config_store._config)
    try:
        config_store.apply_update({"device_context_enabled":True})
        old=mint(client,first)
        ref=grant(client,first,old)
        config_store.apply_update({"device_context_enabled":False})
        config_store.apply_update({"device_context_enabled":True})
        assert mint(client,first)!=old
        assert not context.has_ref(OWNER,ref,expected_binding=old)
    finally:
        with config_store._lock:
            config_store._config.clear()
            config_store._config.update(original)
