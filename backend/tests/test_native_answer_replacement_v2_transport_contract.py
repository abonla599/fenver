"""Additive source guards for opt-in v2, not a replacement for actual HTTP,
Gradle/device or existing answered-menu/edit contracts."""
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
API = (NATIVE / "Api.kt").read_text()
INTENT = (NATIVE / "AnswerReplacementIntent.kt").read_text()
WIRE = (NATIVE / "AnswerReplacementApi.kt").read_text()
HISTORY = (NATIVE / "HistoryRevision.kt").read_text()
HEADERS = (NATIVE / "RegenerationReceipt.kt").read_text()
CANONICAL = (NATIVE / "ui/AnswerReplacementCanonical.kt").read_text()
CHAT = (NATIVE / "ui/ChatUi.kt").read_text()


def test_dedicated_v2_wire_is_opt_in_and_no_ordinary_fallback():
    assert 'ANSWER_REPLACEMENT_VERSION = "plain-text-sse-v2"' in INTENT
    assert 'val path = "/v1/sessions/$sessionId/regeneration/${replacementVersion(editedContent != null, contextPolicy != null)}/stream"' in INTENT
    assert 'val body =' in INTENT and r'\"assistant_message_ref\"' in INTENT
    assert 'RegenerationIntent.Request(path, body, null)' in INTENT
    assert 'RegenerationIntent.Request(path, body, "$runId:$sequence")' in INTENT
    assert 'RegenerationIntent.Request("$path/cancel", body, null)' in INTENT
    assert "RegenerationTransport(base)" in WIRE
    assert "grant.permit.take(scope, sessionId)" in WIRE
    assert "/v1/chat" not in WIRE and "replaceMessages(" not in WIRE
    request = CHAT.split("suspend fun requestReplacementMenu(", 1)[1].split("fun openSession(", 1)[0]
    replace = CHAT.split("fun replaceAnswered(", 1)[1].split("suspend fun applyHistoryMutation(", 1)[0]
    assert "(if (edit) editCapability else replacementCapability) != route" in request and "Api.answerReplacement.readEligibility(detail, fixed, ::selected, edit = edit)" in request
    assert "Api.answerReplacement.prepare(sid, grant, fixed, ::selected, editedContent)" in replace
    assert "persist(" not in replace and "sendNow(" not in replace and "streamInto(" not in replace


def test_exact_capability_eligibility_read_and_shared_revision_guard():
    assert "headers(\"X-Fenver-Answer-Replacement-Stream\").singleOrNull()" in HEADERS
    assert 'request.method == "GET" && cacheResponse == null' in HEADERS
    assert "val retry = authorizedSession" in HEADERS
    assert "@kotlinx.serialization.Transient internal var replacementSession: String? = null" in API
    assert "val exact = (if (edit) detail.editSession else detail.replacementSession) == sid" in WIRE
    assert "val fresh = detail.currentChatSession == sid" in WIRE
    assert "if ((!exact && !fresh)" in WIRE
    assert "if (fresh && exactReceipt?.eligible == false) read(true) else exactReceipt" in WIRE
    assert 'headers("X-Fenver-Current-Chat-Text-Stream").singleOrNull() == CURRENT_CHAT_VERSION' in HEADERS
    assert "grant.version == replacementVersion(editedContent != null, grant.contextPolicy != null)" in WIRE
    assert "grant.contextPolicy == null || grant.contextPolicy == CURRENT_CHAT_POLICY" in WIRE
    assert "expected.version != replacementVersion(false, contextPolicy != null)" in HISTORY
    assert "expected.version != replacementVersion(true, contextPolicy != null)" in HISTORY
    assert "contextPolicy != null && contextPolicy != CURRENT_CHAT_POLICY" in HISTORY
    assert '/regeneration/$version/eligibility?base_revision=$revision' in WIRE
    assert '.header("X-Fenver-Expected-Owner", owner)' in WIRE
    assert ".followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)" in WIRE
    assert "if (frame.keys != keys) return null" in WIRE
    assert "receipt.baseRevision != base?.revision" in HISTORY
    assert "replacement !== expected" in HISTORY
    consume = HISTORY.split("fun consume(identity:", 1)[1]
    assert "replacement = null" in consume and "retry = null" in consume and "base = null" in consume


def test_bounded_strict_sse_no_local_transcript_publication():
    assert "strictPrivateObject(Json, data, 512 * 1024)" in WIRE
    assert "parseAnswerReplacementFrame(id, frame) ?: fail()" in WIRE
    assert "if (!current()) fail()" in WIRE
    assert "intent.accept(wire, typed)" in WIRE
    assert "type in setOf(\"start\", \"done\")" in WIRE
    assert "frame.fullText != received.toString()" in INTENT
    assert "Terminal.Cancelled" in INTENT
    assert "frame.resumable != false" in INTENT
    assert "validTaskResultRows(before.messages, scope)" in CANONICAL
    assert "validTaskResultRows(fresh.messages, scope)" in CANONICAL
    assert "validAutomationRows(before.messages, scope)" in CANONICAL
    assert "validAutomationRows(fresh.messages, scope)" in CANONICAL
    assert "confirmed && stillCurrent()" in CANONICAL
    assert "AnswerReplacementReconciliation.confirmed" in CANONICAL
