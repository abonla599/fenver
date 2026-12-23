"""Dormant C3.1 Android wire boundary; actual Kotlin/Java tests own behavior."""
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[2] / "android-native/app/src/main"
NATIVE = ROOT / "java/xyz/fenever/assistant/nativeapp"
API = (NATIVE / "Api.kt").read_text()
CONSENT = (NATIVE / "DeviceContextConsent.kt").read_text()
WIRE = (NATIVE / "DeviceContextApi.kt").read_text()
PREFS = (NATIVE / "Prefs.kt").read_text()
PAYLOAD = (ROOT / "java/xyz/fenever/assistant/core/DeviceContextPayload.java").read_text()


def assert_wire(api=API, consent=CONSENT, wire=WIRE, prefs=PREFS, payload=PAYLOAD):
    assert "private var enabled = false" in consent
    assert 'permission != "accessibility"' in consent
    assert "pending !== preview" in consent and "!explicitUserConfirmation" in consent
    assert "approved !== lease" in consent and "approved = null\n        inFlight = lease" in consent
    assert "lease.preview.generation == generation" in consent and "current() && previewFresh(lease.preview)" in consent
    assert "preview.bindingCreatedAt == null || fresh(preview.bindingCreatedAt)" in consent
    assert "inFlight === lease" in consent and "received === expected" in consent
    assert 'payload.put("share_intent", true)' in payload
    assert 'payload.put("provider", provider)' in payload and 'payload.put("model", model)' in payload
    assert 'payload.put("binding_ref", bindingRef)' in payload and "if (bound && (!validRouteField(provider) || !validRouteField(model) || !validBindingRef(bindingRef)))" in payload
    assert 'request("/v1/device/context/provider-binding", body, "POST", consent.scope, null, ::current)' in wire
    assert 'result.keys != setOf("binding_ref")' in wire
    assert "expected.provider != provider" in consent
    assert 'payload.put("device_id", id)' in payload and 'payload.put("device_id", fieldText' not in payload
    assert 'n.editable || isSensitive(n.resourceId, n.text, n.password)' in payload
    assert "String full = normalized(raw);" in payload and "sensitiveText(raw) ? REDACTED : cleanText(raw)" in payload
    assert 'request("/v1/device/context", lease.preview.json, "POST", consent.scope, null)' in wire
    assert "if (!stillHere() || !consent.claim(lease)) return null" in wire and "consent.finish(lease)" in wire
    assert 'result.keys != setOf("ok", "ttl_seconds", "context_ref")' in wire
    assert "if (!DeviceContextConsent.validContextRef(ref)) return null" in wire
    assert 'request("/v1/device/context", null, "GET", scope, null, stillCurrent)' in wire
    assert 'request("/v1/device/context", null, "DELETE", consent.scope, consent.deviceId, ::current)' in wire
    assert "if (!consent.beginRevoke()) return false" in wire and "consent.finishRevoke()" in wire
    scoped = api.split("private suspend fun deviceContextRequest(", 1)[1].split("internal suspend fun getMessageMetadata", 1)[0]
    assert "fun current() = scope.current() && stillCurrent()" in scoped
    assert "taskWriteTransport.exchangeExpectedOwner(path, body, scope.server, scope.token, method, scope.owner, deviceId," in scoped
    assert "if (!current()) throw ApiException" in scoped
    transport = (NATIVE / "TaskWriteTransport.kt").read_text()
    assert 'header("X-Fenver-Expected-Owner", expectedOwner)' in transport
    assert 'header("X-Fenver-Device-Id", deviceId)' in transport
    assert "?device_id=" not in wire
    assert ".followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)" in transport
    assert "callJson" not in scoped and "failDetail(" not in scoped and "reauth" not in scoped
    assert "identity != requestIdentity()" in prefs.split("internal fun deviceContextDeviceId(", 1)[1].split("/** Also captures", 1)[0]
    assert "DeviceContextPayload.newDeviceId()" in prefs
    # No real capture or UI wiring in this wave.
    manifest = (ROOT / "AndroidManifest.xml").read_text()
    assert "android.accessibilityservice.AccessibilityService" not in manifest
    for path in (NATIVE / "ui").glob("*.kt"):
        assert "deviceContextConsent(" not in path.read_text()


def test_exact_preview_scope_transport_only():
    assert_wire()


@pytest.mark.parametrize("parameter,before,after", [
    ("consent", "pending !== preview", "false"),
    ("consent", "approved !== lease", "false"),
    ("consent", "lease.preview.generation == generation", "true"),
    ("wire", 'request("/v1/device/context", lease.preview.json, "POST", consent.scope, null)', 'request("/v1/device/context", "", "POST", consent.scope)'),
    ("api", "scope.current() && stillCurrent()", "scope.current()"),
    ("payload", 'n.editable || isSensitive(n.resourceId, n.text, n.password)', 'isSensitive(n.resourceId, cleanText(n.text), n.password)'),
    ("payload", 'payload.put("device_id", id)', 'payload.put("device_id", fieldText(id))'),
])
def test_critical_mutations_fail(parameter, before, after):
    sources = dict(api=API, consent=CONSENT, wire=WIRE, prefs=PREFS, payload=PAYLOAD)
    assert before in sources[parameter]
    sources[parameter] = sources[parameter].replace(before, after)
    with pytest.raises(AssertionError):
        assert_wire(**sources)
