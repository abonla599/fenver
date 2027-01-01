"""Android read-aloud source/lifecycle wiring, not a device audio test."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "android-native/app/src/main"
UI = ROOT / "java/xyz/fenever/assistant/nativeapp/ui"
CHAT = (UI / "ChatUi.kt").read_text()
PRESENTATION = (UI / "ConversationPresentation.kt").read_text()
READER = (UI / "AndroidReadAloud.kt").read_text()


def test_read_aloud_is_explicit_and_has_no_remote_fallback():
    assert 'android.intent.action.TTS_SERVICE' in (ROOT / "AndroidManifest.xml").read_text()
    assert 'TextToSpeech(app) { status -> main.post { ready(ticket, status) } }' in READER
    assert 'it.isNetworkConnectionRequired' in READER
    assert 'tts.voice?.isNetworkConnectionRequired != false' in READER
    assert 'KEY_FEATURE_NOT_INSTALLED' in READER
    assert 'tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, id)' in READER
    assert 'synthesizeToFile' not in READER
    assert 'Api.' not in READER and 'http' not in READER
    assert 'if (readAloudAvailable) MessageMenuAction(' in PRESENTATION
    assert 'if (readingAloud) "停止朗读" else "本机朗读"' in PRESENTATION


def test_read_aloud_stops_on_scope_lifecycle_recording_and_audio_focus_loss():
    assert 'val readAloud = remember(voiceOrigin) { AndroidReadAloud(ctx) }' in CHAT
    assert 'Lifecycle.Event.ON_PAUSE || event == Lifecycle.Event.ON_STOP) readAloud.stop()' in CHAT
    assert 'lifecycleOwner?.lifecycle?.removeObserver(observer)\n            readAloud.stop()' in CHAT
    assert 'voiceCurrent(voiceOrigin)' in CHAT.split('onReadAloud = {', 1)[1].split('onToggleTrace', 1)[0]
    assert 'if (!pressSlot.begin(captureVoiceComposer())) return@start\n                readAloud.stop()' in CHAT
    assert 'ToolBtn("停止朗读") { readAloud.stop() }' in CHAT
    assert 'if (change < 0) main.post { if (active === ticket) finish(ticket, null) }' in READER
    assert 'active = null // stale callbacks' in READER
    assert 'ticket.engine?.shutdown()' in READER
    assert 'if (valid(ticket) && ticket.utterance == utteranceId)' in READER
