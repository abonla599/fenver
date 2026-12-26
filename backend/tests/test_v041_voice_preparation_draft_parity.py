"""The live Compose wire must retain an exact voice preparation only once."""
from pathlib import Path
import pytest

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
CHAT = (UI / "ChatUi.kt").read_text()
VOICE = (UI / "VoiceOrigin.kt").read_text()
COMPOSER = (UI / "ComposerDraftState.kt").read_text()


def assert_voice_preparation_recovery(chat, voice, composer):
    send = chat.split("fun sendNow(", 1)[1].split("fun sendComposer(", 1)[0]
    early_reply = send.split("if (!validReply()) {", 1)[1].split("val t = text.trim()", 1)[0]
    assert "keepVoiceDraft()" in early_reply
    assert "if (initialReservation == null) { keepVoiceDraft(); retainUnsentQueue(); return }" in send
    assert "voiceSource?.let { VoicePreparationDraft(it, initialReservation, text) }" in send
    assert send.index("val initialReservation = outgoingPreflight.reserve(") < send.index("VoicePreparationDraft(")
    assert send.index("outgoingPreflight.bindCreatedSession(previous, turnScope(), created)") < send.index("onPublishedForSend = { created ->") < send.index("voiceRecovery?.bindCreatedSession(bound, created, Prefs.requestIdentity())")
    create = chat.split("suspend fun ensureSession(", 1)[1].split("/* app.js pullFromHistory", 1)[0]
    assert create.index("sessionCatalog.recordCreated(") < create.index("sessionId = created.session_id") < create.index("val createdTicket = navigation.capture()") < create.index("onPublishedForSend?.invoke(createdTicket)") < create.index("Api.listSessions(listTicket.identity)")
    rollback = send.split("}, onUndispatched = {", 1)[1].split("}, onTransportMarked", 1)[0]
    assert "if (voiceSource == null && originalDraft.text.isEmpty())" in rollback
    assert "sendBucket.current() && sendBucket.state.owns(draftCapture)" in rollback
    assert "originalAttachments + intent.attachments.filterNot" in rollback and "restoreBeforeTransport(" not in rollback
    marked = send.split("}, onTransportMarked = {", 1)[1].split("})", 1)[0]
    assert marked.index("transportMayHaveStarted = true") < marked.index("selectedTaskFollowup = null")
    final = send.split("} finally {", 1)[1]
    assert "voiceRecovery?.restoreBeforeTransport(" in final
    assert "accepted || transportMayHaveStarted, Prefs.requestIdentity()" in final
    assert "{ navigation.current(it, ::identityCurrent) }, composer.owns(draftCapture), input.text" in final
    assert "if (retainedVoice != null && retainedVoice != input.text)" in final
    assert "if (voiceSource == null) {" in final
    assert send.count("restoreBeforeTransport(") == 1
    stream = chat.split("fun streamInto(", 1)[1].split("suspend fun applyHistoryMutation(", 1)[0]
    assert stream.index("prelaunch.markStarted") < stream.index("onTransportMarked?.invoke()") < stream.index("Api.streamChat(")
    assert "return prelaunch.started" in stream
    assert "mounted && capture.owner === owner" in composer.split("fun owns(", 1)[1].split("fun current(", 1)[0]
    assert "if (finished) return null" in voice
    assert "if (transportStarted || !validPreparation || !composerOwned ||" in voice
    assert "!navigationCurrent(destination)" in voice
    assert "rebound != preparation.copy(scope = preparation.scope.copy(sessionId = created.sessionId))" in voice
    assert "created.host !== original.host" in voice and "created.epoch != original.epoch" in voice
    assert "return retainVoiceTranscript(existing, transcript)" in voice


def test_voice_preparation_has_own_exact_recovery():
    assert_voice_preparation_recovery(CHAT, VOICE, COMPOSER)


@pytest.mark.parametrize("source,before,after", [
    ("chat", "if (initialReservation == null) { keepVoiceDraft(); retainUnsentQueue(); return }",
     "if (initialReservation == null) { retainUnsentQueue(); return }"),
    ("chat", "onPublishedForSend?.invoke(createdTicket)", "Unit"),
    ("chat", "accepted || transportMayHaveStarted, Prefs.requestIdentity()",
     "false, Prefs.requestIdentity()"),
    ("chat", "composer.owns(draftCapture)", "true"),
    ("chat", "if (voiceSource == null && originalDraft.text.isEmpty())", "if (originalDraft.text.isEmpty())"),
    ("voice", "!navigationCurrent(destination)", "false"),
    ("voice", "created.host !== original.host", "false"),
    ("voice", "created.epoch != original.epoch", "false"),
    ("composer", "mounted && capture.owner === owner", "true"),
])
def test_voice_recovery_mutation_is_detected(source, before, after):
    contents = {"chat": CHAT, "voice": VOICE, "composer": COMPOSER}
    assert before in contents[source]
    contents[source] = contents[source].replace(before, after, 1)
    with pytest.raises((AssertionError, IndexError, ValueError)):
        assert_voice_preparation_recovery(contents["chat"], contents["voice"], contents["composer"])
