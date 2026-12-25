"""Recording is a draw-only takeover of the existing composer, not a new gesture owner."""
import re
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / (
    "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
)
CHAT = (UI / "ChatUi.kt").read_text(encoding="utf-8")
VOICE = (UI / "VoiceUi.kt").read_text(encoding="utf-8")
COMPONENTS = (UI / "FenverComponents.kt").read_text(encoding="utf-8")


def test_recording_hides_entire_composer_without_removing_its_pointer_owner():
    # Scope the lock to the actual composer, not an arbitrary mention in comments.
    composer = CHAT.split("// ---------- .composer", 1)[1]
    overlay = "if (voice.listening) {\n                VoiceScreen("
    assert overlay in composer
    composer = composer.split(overlay, 1)[0]
    composer = re.sub(r"//[^\n]*", "", composer)
    assert re.search(r"Column\(Modifier\.fillMaxWidth\(\)"
                     r"\s*\.graphicsLayer \{ alpha = if \(voice\.listening\) 0f else 1f \}"
                     r"\s*\.padding\(horizontal = 12\.dp\)", composer)
    assert composer.count("InputCard(") == 1
    assert "voiceMod = voiceHoldMod" in composer
    assert "if (!voice.listening)" not in composer
    assert "AnimatedVisibility(visible = !voice.listening" not in composer
    # The same pointer owner remains inside the same measured input-card layout.
    card = CHAT.split("private fun InputCard(", 1)[1].split("internal class PopupTextToolbar", 1)[0]
    assert card.count(".then(voiceMod)") == 1
    assert "Layout(" in card and "measurables[1].measure(Constraints(" in card
    assert "field.placeRelative(left," in card
    assert re.search(r"Box\(Modifier\.fillMaxWidth\(\)\.heightIn\(min = 42.dp\)\.then\(voiceMod\)", CHAT)
    assert re.search(r"if \(voice\.listening\) \{\s*VoiceScreen\(voice\.heard, \{ voice\.level \}, voiceCancel,\s*"
                     r"Modifier\.align\(Alignment\.BottomCenter\)\)", CHAT)
    screen = VOICE.split("fun VoiceScreen(", 1)[1].split("private fun WaveBars(", 1)[0]
    assert "inline = true" in screen and "color = MaterialTheme.colorScheme.background" in screen
    assert "pointerInput" not in screen and "Dialog(" not in screen
    assert "松手发送，上移取消" in screen and "松手取消" in screen
    assert "WaveBars(level, waveInk, bars = 24)" in screen
    assert "Text(heard" in screen
    shell = COMPONENTS.split("private fun FenverSheetShell(", 1)[1].split("fun FenverChip(", 1)[0]
    assert "pointerInput" not in shell and "clickable(" not in shell
