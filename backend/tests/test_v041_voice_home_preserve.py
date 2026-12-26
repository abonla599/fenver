"""Recording only takes the bottom area; both text placeholders use the same brand copy."""
from pathlib import Path
import re
import pytest

UI = Path(__file__).resolve().parents[2] / (
    "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
)
CHAT = (UI / "ChatUi.kt").read_text(encoding="utf-8")
DECK = (UI / "HomeDeckUi.kt").read_text(encoding="utf-8")
VOICE = (UI / "VoiceUi.kt").read_text(encoding="utf-8")


def assert_brand_input_placeholder(chat):
    card = chat.split("private fun InputCard(", 1)[1].split("private fun Modifier.pasteBackstop(", 1)[0]
    card = re.sub(r"//[^\n]*", "", card)
    assert 'val inputPlaceholder = if (replying) "回复" else if (bodyRecommendationFocus) "围绕此内容展开对话" else "问问 Fenver"' in card
    assert 'Text(if (voiceLive) "正在听你说…" else inputPlaceholder,' in card
    assert 'Text(inputPlaceholder,' in card
    assert 'Text("按住说话"' in card
    assert '长按语音' in card and "contentDescription =" in card
    assert 'Text(if (keyboardUp)' not in card
    assert '发消息或按住说话…' not in card and '点一下打字，按住说话…' not in card
    return True


def assert_voice_home_contract(chat, voice, deck=DECK):
    gate = chat.split("val homeContentReady =", 1)[1].split("val finalAssistant", 1)[0]
    assert "val homeInputEmpty = input.text.isEmpty() && !hasDraftAttachments() && replyDraft == null" in gate
    assert "val homeInputReady = !keyboardUp && !fieldPending && !hardwareTyping && homeInputEmpty" in gate
    assert "val renderHome = homeContentReady && (voice.listening || (!hasDraftAttachments() && replyDraft == null))" in gate
    assert "val homeHeadingOnly = !voice.listening && (hardwareTyping || input.text.isNotEmpty())" in gate
    assert "val showHome = homeContentReady && homeInputReady && !voice.listening" in gate
    assert "rememberUpdatedState(homeDeckInteractive)" in gate
    assert "key(deckScope)" in deck
    assert "HomeDeckScope(identityId, homeServer, card.sid, homeEpoch)" in chat
    assert "homeEpoch, showHome)" not in gate
    assert "LaunchedEffect(interactive)" in deck and "motion.cancel()" in deck
    messages = chat.split("val areaListState", 1)[1].split("// ---------- .composer", 1)[0]
    assert "if (live && renderHome && !card.loading) {" in messages
    assert "typing = typingSurface && !voice.listening" in messages
    assert messages.count("interactive = homeDeckInteractive") == 1
    assert "headingOnly = homeHeadingOnly" in messages
    assert "HomeImeViewport(" in messages and "HomeDeckHost(" in messages
    assert "userScrollEnabled = !voice.listening" in messages
    assert "active = live && !voice.listening" in messages
    # The only new touch guard is inside the message area, outside the hold owner.
    assert ".blockRecordingHistoryTouches(voice.listening)" in messages
    guard = chat.split("private fun Modifier.blockRecordingHistoryTouches", 1)[1].split("internal fun FollowUpSuggestions", 1)[0]
    assert "awaitPointerEvent(PointerEventPass.Initial).changes.forEach { it.consume() }" in guard
    composer = chat.split("// ---------- .composer", 1)[1]
    overlay = "if (voice.listening) {\n                VoiceScreen("
    assert overlay in composer
    composer = composer.split(overlay, 1)[0]
    assert ".graphicsLayer { alpha = if (voice.listening) 0f else 1f }" in composer
    assert composer.count("InputCard(") == 1
    hero = deck.split("internal fun EmptyHero(", 1)[1].split("private fun CompactHomeRecommendation", 1)[0]
    assert "if (interactive) Modifier.pointerInput" in hero
    assert "verticalScroll(scroll, enabled = expanded && interactive)" in hero
    assert "enabled = fullyReady && interactive" in hero
    assert "enabled = compactReady && interactive" in hero
    assert "if ((interactive || imeLayers.keepsStartersMounted) && quickHeight >= 48f)" in hero
    screen = voice.split("fun VoiceScreen(", 1)[1].split("private fun WaveBars(", 1)[0]
    assert "BoxWithConstraints(modifier.fillMaxWidth())" in screen
    assert "val panelMaxHeight = minOf(176.dp, maxHeight * 0.36f)" in screen
    assert "Modifier.heightIn(max = panelMaxHeight)" in screen
    assert "inline = true" in screen and "maxLines = 2" in screen
    assert "fillMaxSize()" not in screen and "pointerInput" not in screen and "Dialog(" not in screen


def test_recording_preserves_home_viewport_and_caps_bottom_panel():
    assert_voice_home_contract(CHAT, VOICE)
    for before, after in (
        ("if (live && renderHome && !card.loading)", "if (live && showHome && !card.loading)"),
        ("homeContentReady && (voice.listening || (!hasDraftAttachments() && replyDraft == null))",
         "homeContentReady && homeInputReady"),
        ("HomeDeckScope(identityId, homeServer, card.sid, homeEpoch)", "HomeDeckScope(identityId, homeServer, card.sid, 0)"),
        ("typing = typingSurface && !voice.listening", "typing = typingSurface"),
        ("val homeInputReady = !keyboardUp && !fieldPending && !hardwareTyping && homeInputEmpty", "val homeInputReady = homeInputEmpty"),
        ("interactive = homeDeckInteractive", "interactive = true"),
        ("userScrollEnabled = !voice.listening", "userScrollEnabled = true"),
    ):
        assert before in CHAT
        with pytest.raises(AssertionError):
            assert_voice_home_contract(CHAT.replace(before, after, 1), VOICE)
    with pytest.raises(AssertionError):
        assert_voice_home_contract(CHAT, VOICE.replace("minOf(176.dp, maxHeight * 0.36f)", "maxHeight"))


def test_brand_placeholder_is_shared_by_both_input_states():
    assert_brand_input_placeholder(CHAT)
    for before, after in (
        ('val inputPlaceholder = if (replying) "回复" else if (bodyRecommendationFocus) "围绕此内容展开对话" else "问问 Fenver"', 'val inputPlaceholder = "旧文字"'),
        ('Text(inputPlaceholder,', 'Text("发消息…",'),
        ('else inputPlaceholder,', 'else "点一下打字，按住说话…",'),
    ):
        assert before in CHAT
        with pytest.raises(AssertionError):
            assert_brand_input_placeholder(CHAT.replace(before, after, 1))
