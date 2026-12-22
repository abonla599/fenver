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
    assert "if (!listening || !attempts.terminal(ticket)) return" in voice
    assert "if (!listening || !attempts.accepts(ticket)) return" in voice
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
    assert finish.index("val t = (pending?.takeIf") < finish.index("closePress()") < finish.index("onFinal?.invoke(t)")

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
