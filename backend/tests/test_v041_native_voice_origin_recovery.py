from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"


def test_voice_press_permission_and_system_results_use_original_origin():
    chat = (UI / "ChatUi.kt").read_text()
    voice = (UI / "VoiceUi.kt").read_text()
    assert "VoiceOrigin(navigation.capture(), catalogIdentity)" in chat
    assert "origin.current(Prefs.requestIdentity())" in chat
    assert "identity == currentIdentity && navigationCurrent(navigation)" in (UI / "VoiceOrigin.kt").read_text()
    assert "key(voiceOrigin) { rememberVoiceRecorder() }" in chat
    assert "ExternalInputSlot<VoiceOrigin>()" in chat
    assert "pressSlot.dispose()" in chat and "micSlot.dispose(); systemVoiceSlot.dispose()" in chat
    assert "fun takePress() = pressSlot.consume()?.takeIf { voiceCurrent(it.origin) }" in chat
    assert "val lease = takePress()" in chat
    assert chat.count("sendRecognized(t, lease)") == 2
    assert "sendNow(t, voiceSource = lease.origin)" in chat
    assert "if (takePress() == null) return@denied" in chat
    assert "if (takePress() == null) return@dead" in chat
    assert "if (!pressSlot.begin(captureVoiceComposer())) return@start" in chat
    assert "val send = !cancelling && voiceCurrent(voiceOrigin)" in chat
    assert "if (!send) pressSlot.consume()" in chat
    assert "voice.finish(send)" in chat
    assert "val origin = micSlot.consume()" in chat
    assert "micSlot.begin(voiceOrigin)" in chat
    assert "systemVoiceSlot.begin(captureVoiceComposer())" in chat
    assert "val lease = systemVoiceSlot.consume()" in chat
    for name in ("start", "zone", "finish", "tap"):
        assert f"val {name} = {name}Ref.value" in voice
    assert "finish(cancelling || !released)" in voice
    assert "if (started && !settled) finish(true)" in voice


def test_origin_to_send_preserves_generation_and_navigation_before_any_draft_or_queue():
    chat = (UI / "ChatUi.kt").read_text()
    send = chat.split("fun sendNow(", 1)[1].split("fun sendComposer(", 1)[0]
    assert "val originNavigation = voiceSource?.navigation ?: navigation.capture()" in send
    assert "val requestIdentity = voiceSource?.identity ?: Prefs.requestIdentity()" in send
    rejection = "!voiceSource.current(Prefs.requestIdentity())"
    assert send.index(rejection) < send.index("if (!sameRequest() || !allowHistoryWrite())") < send.index("relayQueue.enqueue(")
    assert "navigation.current(it, ::identityCurrent)" in send
    assert "runScope.renewal?.identity != requestIdentity" in send
    assert "sameRequest() && runScope.current() && hostCurrent() && outgoingPreflight.canPublish" in send
    assert "requestIdentity = requestIdentity, runScope = runScope" in send


def test_late_voice_result_never_enters_busy_relay_or_consumes_another_draft_attachments():
    chat = (UI / "ChatUi.kt").read_text()
    send = chat.split("fun sendNow(", 1)[1].split("fun sendComposer(", 1)[0]
    busy = send.split("if (voiceSource != null && (busy || streamVisible))", 1)[1].split("val replyLease", 1)[0]
    assert "keepVoiceDraft()" in busy and "return" in busy
    assert "relayQueue" not in busy and "pending =" not in busy
    assert send.index("if (voiceSource != null && (busy || streamVisible))") < send.index("relayQueue.enqueue(")
    retained = send.split("fun keepVoiceDraft()", 1)[1].split("// Queued dispatch", 1)[0]
    assert "!voiceSource.current(Prefs.requestIdentity())" in retained
    assert "retainVoiceTranscript(input.text, text)" in retained and "pending" not in retained

def test_recovered_final_only_text_is_a_current_origin_draft_not_a_send():
    chat = (UI / "ChatUi.kt").read_text()
    deferred = chat.split("voice.onDeferredFinal = ", 1)[1].split("voice.onError = ", 1)[0]
    assert deferred.index("if (takePress() != null)") < deferred.index("retainVoiceTranscript(input.text, t)")
    assert "TextFieldValue(retained, selection = TextRange(retained.length))" in deferred
    assert "voiceMode = false" in deferred
    assert "sendNow(" not in deferred and "relayQueue" not in deferred
    assert "pending =" not in deferred and "replyDraft =" not in deferred
    voice_hold = chat.split("val voiceHoldMod = Modifier.voiceHold(", 1)[1].split("fun setVoiceMode(", 1)[0]
    assert "!voice.finalizing" in voice_hold and "|| voice.finalizing" in voice_hold
    # With the recording overlay gone, a new tap must still be able to edit the draft.
    armed = chat.split("val voiceArmed = ", 1)[1].split("LaunchedEffect(fieldPending", 1)[0]
    assert "!voice.finalizing" in armed


def test_voice_callbacks_bind_composer_payload_before_recognition():
    chat = (UI / "ChatUi.kt").read_text()
    captured = chat.split("fun captureVoiceComposer()", 1)[1].split("fun sendRecognized", 1)[0]
    assert "VoiceComposerLease(voiceOrigin, composer.capture()," in captured
    assert "composer.rows, currentReply()?.lease)" in captured
    launch = chat.split("val pressSlot =", 1)[1].split("var voiceCancel", 1)[0]
    gate = launch.split("fun sendRecognized", 1)[1]
    assert launch.count("ExternalInputSlot<VoiceComposerLease<VoiceOrigin, TextFieldValue, AttItem>>()") == 2
    assert gate.index("if (!voiceCurrent(lease.origin)) return") < gate.index("if (!lease.unchanged(composer, currentReply()?.lease))")
    retained = gate.split("if (!lease.unchanged(composer, currentReply()?.lease))", 1)[1].split("sendNow(", 1)[0]
    assert "retainVoiceTranscript(input.text, t)" in retained and "return" in retained
    assert "pending =" not in retained and "reply" not in retained.lower()
    assert "sendNow(t, voiceSource = lease.origin)" in gate
