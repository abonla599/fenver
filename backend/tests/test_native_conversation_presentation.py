"""Presentation's boundaries: the live host still owns rows, requests and approvals."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
HOST = (ROOT / "ChatUi.kt").read_text()
PRESENTATION = (ROOT / "ConversationPresentation.kt").read_text()


def test_one_rendering_owner_for_settled_and_live_message_bubbles():
    assert "fun MessageRow(" not in HOST
    assert "fun StreamingBubble(" not in HOST
    assert PRESENTATION.count("internal fun MessageRow(") == 1
    assert PRESENTATION.count("internal fun StreamingBubble(") == 1
    assert PRESENTATION.count("private fun WorkspaceResponse(") == 1
    assert "itemsIndexed(card.msgs, key = { _, m ->" in HOST
    assert "chatMessageRenderKey(m.localId, m.localSend?.queueIntentId)" in HOST
    key = (ROOT / "OutgoingMessagePresentation.kt").read_text().split("internal fun chatMessageRenderKey(", 1)[1].split("internal enum class PendingChatPhase", 1)[0]
    assert 'queueIntentId?.let { "intent-$it" } ?: "local-$localId"' in key
    assert "messageId" not in key
    assert "MessageRow(" in HOST and "active = live && !voice.listening && focusMessage == null," in HOST
    assert "if (live && streamVisible) item {" in HOST
    assert "StreamingBubble(streamText.orEmpty(), streamTrace, streamTraceOpen," in HOST
    assert "remember(m.localId, active) { mutableStateOf(false) }" in PRESENTATION
    assert "remember(editing) { mutableStateOf(seedDraft ?: m.content) }" in PRESENTATION


def test_presentation_does_not_own_auth_writes_or_approval_transport():
    # The only existing network/prefs path is the scoped attachment thumbnail.
    # No generic request, ticket submission, chat mutation or credential lookup
    # may migrate from the host into this module.
    assert set(re.findall(r"\bApi\.(\w+)\(", PRESENTATION)) == {
        "messageScope", "uploadBytes",
    }
    assert set(re.findall(r"\bPrefs\.(\w+)\(", PRESENTATION)) == {"requestIdentity"}
    assert "Api.confirmApproval(command.rendered.ticketId, command.decision, owner.scope)" in HOST
    assert "if (!stillHere() || !actions.owns(command)) return@launch" in HOST
    assert 'onDecision?.invoke("allow")' in PRESENTATION
    assert 'onDecision?.invoke("reject")' in PRESENTATION
    assert 'onDecision?.invoke("__timeout__")' in PRESENTATION
    assert "val thumbnailCache = remember(navigationStore)" in HOST
    assert "thumbnailCache = thumbnailCache," in HOST
    assert "thumbnailIdentity = catalogIdentity," in HOST
    assert "thumbnailCurrent = {" in HOST
