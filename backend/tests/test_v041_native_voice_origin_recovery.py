from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"


def test_voice_press_permission_and_system_results_use_original_origin():
    chat = (UI / "ChatUi.kt").read_text()
    voice = (UI / "VoiceUi.kt").read_text()
    assert "VoiceOrigin(navigation.capture(), catalogIdentity)" in chat
    assert "origin.identity == Prefs.requestIdentity()" in chat
    assert "key(voiceOrigin) { rememberVoiceRecorder() }" in chat
    assert "ExternalInputSlot<VoiceOrigin>()" in chat
    assert "pressSlot.dispose()" in chat and "micSlot.dispose(); systemVoiceSlot.dispose()" in chat
    assert "fun takePress() = pressSlot.consume()?.takeIf(::voiceCurrent)" in chat
    assert "if (takePress() != null)" in chat
    assert "if (takePress() == null) return@denied" in chat
    assert "if (takePress() == null) return@dead" in chat
    assert "if (!pressSlot.begin(voiceOrigin)) return@start" in chat
    assert "val send = !cancelling && voiceCurrent(voiceOrigin)" in chat
    assert "if (!send) pressSlot.consume()" in chat
    assert "voice.finish(send)" in chat
    assert "val origin = micSlot.consume()" in chat
    assert "micSlot.begin(voiceOrigin)" in chat
    assert "systemVoiceSlot.begin(voiceOrigin)" in chat
    assert "val origin = systemVoiceSlot.consume()" in chat
    for name in ("start", "zone", "finish", "tap"):
        assert f"val {name} = {name}Ref.value" in voice
    assert "finish(cancelling || !released)" in voice
    assert "if (started && !settled) finish(true)" in voice
