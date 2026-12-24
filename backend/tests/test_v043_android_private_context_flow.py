"""Synthetic-only private flow: no platform capture unless separately approved/proven."""
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[2] / "android-native/app/src/main"
N = ROOT / "java/xyz/fenever/assistant/nativeapp"
FLOW = (N / "DeviceContextPrivateFlow.kt").read_text()
PRIVATE = (N / "PrivateDeviceQuestionApi.kt").read_text()
API = (N / "Api.kt").read_text()


def assert_contract(flow=FLOW, private=PRIVATE, api=API):
    assert "proof.trust == ContextWindowTrust.VERIFIED_NON_SECURE" in flow
    assert "proof.explicitSystemButton && proof.osPermissionGranted && proof.foreground" in flow
    assert "!proof.consume() || !current() || !allowed(proof)" in flow
    assert "!consent.canPrepareBound(exactBinding, origin.provider)" in flow
    assert flow.index("!allowed(proof)") < flow.index("!consent.canPrepareBound(exactBinding, origin.provider)") < flow.index("val raw = try { readOnce() }")
    assert "contextApi.bindProvider(consent, origin.provider, explicitIntent, ::current)" in flow
    assert "consent.routeDisclosureCurrent(origin.provider)" in flow
    assert "preview.provider != origin.provider || preview.bindingCreatedAt == null" in flow
    assert 'name != "com.android.systemui"' in flow and '!name.startsWith("xyz.fenever.assistant")' in flow
    assert "active.host === origin.host" in flow and "active.sessionEpoch == origin.sessionEpoch" in flow
    assert "active.provider == origin.provider" in flow
    assert "无法控制其保留政策" in flow
    assert "consent.confirm(preview, explicitPreviewConfirmation)" in flow
    assert "!explicitOneTimeSend" in flow and "receipt = null\n        return privateApi.ask" in flow
    assert "consent.claimPrivateReceipt(receipt, provider)" in private and "consent.finishPrivate(lease)" in private
    assert 'put("messages", JsonArray(listOf(buildJsonObject {' in private
    assert 'put("role", JsonPrimitive("user"))' in private
    assert 'put("content", JsonPrimitive(text))' in private
    assert 'put("device_context_ref", JsonPrimitive(lease.receipt.contextRef))' in private
    assert 'equals("no-store", true)' in private and 'truth("ephemeral") && truth("device_context_used")' in private
    assert 'string("provider") == provider.providerId && string("model") == provider.model' in private
    assert "strictPrivateObject(json, response.body, 256 * 1024)" in private
    assert "if (!keys.add(key)) return null" in private and "if (++depth > 8) return null" in private
    for banned in ('put("attachments"', 'put("reply_to"', 'UiMsg(', 'StoredMessage(', 'Api.streamChat(', 'Api.chatPayload('):
        assert banned not in private
        assert banned not in flow
    scoped = api.split("private suspend fun privateDeviceQuestionRequest(", 1)[1].split("internal suspend fun getMessageMetadata", 1)[0]
    assert 'taskWriteTransport.exchangeExpectedOwner("/v1/chat", body, scope.server, scope.token, "POST", scope.owner,' in scoped
    assert "scope.current() && stillCurrent()" in scoped and "PrivateDeviceResponse(response.text, response.cacheControl)" in scoped
    assert "callJson(" not in scoped and "failDetail(" not in scoped
    # Production UI cannot reach this synthetic flow; no real service or Android capture capability.
    manifest = (ROOT / "AndroidManifest.xml").read_text()
    assert "BIND_ACCESSIBILITY_SERVICE" not in manifest
    for path in (N / "ui").glob("*.kt"):
        assert "DeviceContextPrivateFlow(" not in path.read_text()


def test_private_synthetic_contract():
    assert_contract()


@pytest.mark.parametrize("target,before,after", [
    ("flow", "proof.trust == ContextWindowTrust.VERIFIED_NON_SECURE", "true"),
    ("flow", "active.host === origin.host", "true"),
    ("flow", "!explicitOneTimeSend", "false"),
    ("flow", "!consent.canPrepareBound(exactBinding, origin.provider)", "false"),
    ("private", 'equals("no-store", true)', 'equals("public", true)'),
    ("private", "if (!keys.add(key)) return null", "keys.add(key)"),
    ("private", 'truth("ephemeral") && truth("device_context_used")', 'true'),
    ("private", 'put("messages", JsonArray(listOf(buildJsonObject {', 'put("history", JsonArray(listOf(buildJsonObject {'),
])
def test_unsafe_mutations_rejected(target, before, after):
    sources = dict(flow=FLOW, private=PRIVATE, api=API)
    assert before in sources[target]
    sources[target] = sources[target].replace(before, after)
    with pytest.raises(AssertionError):
        assert_contract(**sources)
