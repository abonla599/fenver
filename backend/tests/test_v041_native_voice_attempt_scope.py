"""The physical press and the bound recognizer attempt have different lifetimes."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"

def test_voice_recognizer_has_ticket_per_binding_and_rejects_old_callback():
    voice = (UI / "VoiceUi.kt").read_text(encoding="utf-8")
    assert "rec ?: " not in voice
    assert "val ticket = attempts.begin() ?: return" in voice
    assert "it.setRecognitionListener(listener(ticket))" in voice
    assert "private fun listener(ticket: VoiceAttemptGate.Ticket)" in voice
    for name in ("onPartialResults", "onRmsChanged"):
        block = voice[voice.index("override fun "+name):]
        assert block.index("if (!attempts.accepts(ticket)) return") < 180
    assert "if (!attempts.accepts(ticket) || expireFinalWait(ticket)) return" in voice
    assert "if (!attempts.terminal(ticket)) return" in voice
    assert "attempts.finalWaitExpired(ticket, SystemClock.uptimeMillis())" in voice
    assert "if (!attempts.isCurrent(ticket) || !listening) return@Runnable" in voice

def test_voice_invalidation_precedes_release_and_retry_rebinds_listener():
    voice = (UI / "VoiceUi.kt").read_text(encoding="utf-8")
    close = voice[voice.index("private fun closePress()"):voice.index("fun finish(send: Boolean)")]
    assert close.index("attempts.close()") < close.index("releaseRecognizer()")
    assert "pending = null" in close and "listening = false; holding = false; heard = " in close
    release = voice[voice.index("private fun releaseRecognizer()"):voice.index("private fun closePress()")]
    assert release.index("rec = null") < release.index("old?.cancel()") < release.index("old?.destroy()")
    retry = voice[voice.index("val retry = attempts.retry(ticket)"):voice.index("if (!attempts.terminal(ticket)) return", voice.index("val retry = attempts.retry(ticket)"))]
    assert retry.index("releaseRecognizer()") < retry.index("startAttempt(retry)")
    finish = voice[voice.index("fun finish(send: Boolean)"):voice.index("fun destroy()")]
    immediate = finish[finish.index("val t = (pending?.takeIf"):]
    assert immediate.index("if (t.isNotBlank())") < immediate.index("closePress()") < immediate.index("onFinal?.invoke(t)")
    assert immediate.index("onFinal?.invoke(t)") < immediate.index("attempts.beginFinalWait(")

def test_old_reentrant_start_exception_cannot_close_new_retry():
    voice = (UI / "VoiceUi.kt").read_text(encoding="utf-8")
    start = voice[voice.index("private fun startAttempt("):voice.index("private fun armWatchdog(")]
    assert start.count("if (!attempts.isCurrent(ticket)) return") == 2
    assert start.count("if (!attempts.accepts(ticket)) {") == 2
    assert start.count("armWatchdog(ticket)\n            return") >= 1
    assert start.index("if (!attempts.isCurrent(ticket)) return") < start.index("r.startListening")
    failure = start[start.index("} catch (_: Exception) {", start.index("r.startListening")):]
    assert failure.index("if (!attempts.isCurrent(ticket)) return") < failure.index("closePress()")
    assert failure.index("if (!attempts.accepts(ticket))") < failure.index("closePress()")

def test_final_only_wait_is_hidden_bounded_and_draft_only():
    voice = (UI / "VoiceUi.kt").read_text(encoding="utf-8")
    await_final = voice.split("private fun awaitFinalResult(", 1)[1].split("private fun expireFinalWait", 1)[0]
    assert await_final.index("listening = false; holding = false; finalizing = true") < await_final.index("active.stopListening()")
    assert await_final.index("mainHandler.postDelayed(timeout, FINAL_RESULT_WAIT_MS)") < await_final.index("active.stopListening()")
    assert "const val FINAL_RESULT_WAIT_MS = 1_200L" in voice
    complete = voice.split("private fun completeFinalWait(", 1)[1].split("fun destroy()", 1)[0]
    assert "if (!attempts.isFinalWait(ticket)) return" in complete
    assert complete.index("closePress()") < complete.index("onDeferredFinal?.invoke(t, error)")
    assert "onFinal?.invoke(" not in complete
    listener = voice.split("private fun listener(", 1)[1].split("fun checkup()", 1)[0]
    assert "onFinal?.invoke(" not in listener
    assert "VoiceTextResult.latest(heard, firstText(results))" in listener
    finish = voice.split("fun finish(send: Boolean)", 1)[1].split("private fun awaitFinalResult(", 1)[0]
    assert "error?.let(::errText)" in finish
    assert "error == null && rec != null" in finish
    watchdog = voice.split("private fun armWatchdog(", 1)[1].split("private fun releaseRecognizer(", 1)[0]
    assert "onFinal?.invoke(" not in watchdog
    assert "closePress()" in watchdog


def test_early_client_interruption_rebind_is_bounded_to_the_original_hold():
    voice = (UI / "VoiceUi.kt").read_text(encoding="utf-8")
    listener = voice.split("private fun listener(", 1)[1].split("private fun reportError", 1)[0]
    assert "if (attempts.accepts(ticket) && holding) speechStarted = true" in listener
    assert "error == SpeechRecognizer.ERROR_CLIENT ||" in listener
    assert "error == SpeechRecognizer.ERROR_NO_MATCH ||" in listener
    assert "error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT)" in listener
    assert "!speechStarted && heard.isBlank() && pending.isNullOrBlank()" in listener
    assert "keepSend && holding)" in listener
    assert listener.index("val retry = attempts.retry(ticket)") < listener.index("releaseRecognizer()", listener.index("val retry = attempts.retry(ticket)"))
    resume = listener.split("val resume = Runnable", 1)[1].split("retryStart = resume", 1)[0]
    assert "if (!attempts.accepts(retry) || !holding || !keepSend) return@Runnable" in resume
    assert "startAttempt(retry)" in resume
    assert "mainHandler.postDelayed(resume, CLIENT_RETRY_DELAY_MS)" in listener
    assert "const val CLIENT_RETRY_DELAY_MS = 200L" in voice
    close = voice.split("private fun closePress()", 1)[1].split("private fun requireMicForPress()", 1)[0]
    assert close.index("attempts.close()") < close.index("clearRetryStart()") < close.index("releaseRecognizer()")
    start = voice.split("private fun startAttempt(", 1)[1].split("private fun armWatchdog(", 1)[0]
    assert start.index("if (!requireMicForPress()) return") < start.index("SpeechRecognizer.createSpeechRecognizer")

def test_rebinding_keeps_original_physical_deadline_even_when_handler_is_late():
    voice = (UI / "VoiceUi.kt").read_text(encoding="utf-8")
    physical_start = voice.split("fun start() {", 1)[1].split("private fun startAttempt(", 1)[0]
    start_attempt = voice.split("private fun startAttempt(", 1)[1].split("private fun armWatchdog(", 1)[0]
    watchdog = voice.split("private fun armWatchdog(", 1)[1].split("private fun releaseRecognizer(", 1)[0]
    assert "pressDeadlineMs = SystemClock.uptimeMillis() + MAX_SESSION_MS" in physical_start
    assert "pressDeadlineMs =" not in start_attempt
    assert start_attempt.index("armWatchdog(ticket)") < start_attempt.index("SpeechRecognizer.createSpeechRecognizer")
    assert "val remaining = (pressDeadlineMs - SystemClock.uptimeMillis()).coerceAtLeast(0L)" in watchdog
    assert "remaining == 0L || !mainHandler.postDelayed(wd, remaining)" in watchdog
    assert "closePress()" in watchdog and "onFinal?.invoke" not in watchdog
    listener = voice.split("private fun listener(", 1)[1].split("private fun reportError", 1)[0]
    assert "armWatchdog(retry)" in listener
    assert "remaining == 0L" not in listener  # Deadline gating stays centralized.
    assert "const val MAX_SESSION_MS = 60_000L" in voice
    assert "const val FINAL_RESULT_WAIT_MS = 1_200L" in voice


def test_silence_recovery_shares_the_one_retry_gate_and_no_text_guard():
    voice = (UI / "VoiceUi.kt").read_text(encoding="utf-8")
    listener = voice.split("private fun listener(", 1)[1].split("private fun reportError", 1)[0]
    gate = (UI / "VoiceAttemptGate.kt").read_text(encoding="utf-8")
    early = listener.split("val earlyNoSpeechError =", 1)[1].split("val retry = attempts.retry(ticket)", 1)[0]
    assert all(f"SpeechRecognizer.ERROR_{code}" in early for code in ("CLIENT","NO_MATCH","SPEECH_TIMEOUT"))
    assert "!speechStarted && heard.isBlank() && pending.isNullOrBlank()" in early
    assert "keepSend && holding)" in early
    assert listener.index("if (attempts.isFinalWait(ticket))") < listener.index("val earlyNoSpeechError =")
    assert "if (!accepts(ticket) || retried || isFinalWait(ticket)) return null" in gate
    assert "retried = true" in gate
