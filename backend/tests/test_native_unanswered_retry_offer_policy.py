"""Additive source integration assertions for the safe local retry offer.

These deliberately do not supersede answered-message edit/retry UI contracts.
The server still decides private provenance, current revision and admission.
"""
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
API = (NATIVE / "Api.kt").read_text()
SESSION = (NATIVE / "SessionApi.kt").read_text()
RECEIPT = (NATIVE / "RegenerationReceipt.kt").read_text()
POLICY = NATIVE / "RegenerationOfferPolicy.kt"
CHAT = (NATIVE / "ui/ChatUi.kt").read_text()


def test_visible_server_provider_is_read_only_for_retry_filter():
    assert "val source_provider_id: JsonElement? = null" in API
    assert 'row.source_provider_id as? JsonPrimitive)?.takeIf { it.isString }?.content' in RECEIPT
    put = SESSION.split("suspend fun replaceMessages(", 1)[1].split("/* 导出", 1)[0]
    assert 'put("source_provider_id"' not in put
    assert 'put("upload_ids"' not in put
    assert "RegenerationOfferPolicy.retryRef(session_id, retrySession, historyRevision," in RECEIPT


def test_local_filter_limits_are_conservative_and_match_server_ingress():
    policy = POLICY.read_text()
    limits = Path(__file__).resolve().parents[1] / "app/core/limits.py"
    limits = limits.read_text()
    assert "MAX_CHAT_MESSAGES = 50" in policy and "MAX_CHAT_MESSAGES = 50" in limits
    assert "MAX_MESSAGE_CHARS = 32_000" in policy and "MAX_MESSAGE_CHARS = 32_000" in limits
    assert 'value.codePointCount(0, value.length)' in policy
    assert "target.sourceProviderId ?: return null" in policy
    assert "provider.isNotBlank()" in policy
    assert "row.attachments != null || row.upload_ids != null" in RECEIPT


def test_click_cannot_reuse_stale_offer_or_launch_without_history_lock():
    retry = CHAT.split("fun retryUnanswered(", 1)[1].split("suspend fun applyHistoryMutation(", 1)[0]
    assert "retryOffer !== offer" in retry
    assert retry.index("history.consumeRetry(") < retry.index("Api.regeneration.prepare(")
    assert retry.index("if (!outgoingPreflight.lockHistoryAfterMutation(ticket)) return@launch") < retry.index("call.readTerminal")
    assert "persist(" not in retry and "streamInto(" not in retry and "sendNow(" not in retry
    tap = CHAT.split("onRegen = {", 1)[1].split("onFeedback =", 1)[0]
    assert "retryOffer === offer && editableRow()" in tap
    assert "messages.getOrNull(index)?.messageRef == offer.ref" in tap
