"""The actual native UI gates/geometry use the IME performance policy.

This does not claim a frame-time result. Device instrumentation is still needed.
"""
from pathlib import Path
import pytest

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
CHAT = (UI / "ChatUi.kt").read_text()
VOICE = (UI / "VoiceUi.kt").read_text()
VIEWPORT = (UI / "HomeImeViewport.kt").read_text()


def test_keyboard_pixels_are_not_observed_by_parent_composition():
    assert "val imeInsets = WindowInsets.ime" in CHAT
    assert "derivedStateOf(structuralEqualityPolicy()) { imeInsets.getBottom(density) > 0 }" in CHAT
    assert "val keyboardUp = imeKeyboardUp || frameKeyboardUp" in CHAT
    assert CHAT.count("imeInsets.getBottom(density)") == 2
    assert "imeBottomPx = { imeInsets.getBottom(density) }" in CHAT
    assert "WindowInsets.ime.getBottom" not in CHAT
    assert CHAT.count(".safeDrawingPadding()") == 1
    assert ".imePadding()" not in CHAT


def test_explicit_typing_intent_hands_off_and_cancels_stale_ime_hides():
    assert "var fieldPending by remember(navigationStore, sessionEpoch)" in CHAT
    assert "val typingSurface = keyboardUp || fieldPending" in CHAT
    assert "openingIme = fieldPending" in CHAT
    assert "composerExpanded(keyboardUp, openingIme, input.text.isNotEmpty(), busy)" in CHAT
    intent = CHAT.split("LaunchedEffect(fieldPending, keyboardUp)", 1)[1].split("val voiceHoldMod", 1)[0]
    assert intent.index("imeStash.removeCallbacksAndMessages(null)") < intent.index("keyboardController?.show()")
    assert "if (keyboardUp) fieldPending = false" in intent
    assert intent.index("withFrameNanos { }") < intent.index("inputFocus.requestFocus()")
    hide = CHAT.split("fun stashIme()", 1)[1].split("fun sendNow(", 1)[0]
    assert "fieldPending = false" in hide
    assert "if (hostCurrent() && sessionEpoch == hideEpoch && !fieldPending) hide()" in hide
    assert "delay(IME_OPEN_REQUEST_TIMEOUT_MS)" in intent
    timeout = intent.split("delay(IME_OPEN_REQUEST_TIMEOUT_MS)", 1)[1].split("BackHandler", 1)[0]
    assert "fieldPending = false" in timeout and "hide(" not in timeout
    assert "BackHandler(enabled = fieldPending && !keyboardUp)" in CHAT
    focus = CHAT.split("onComposerFocus = { focused ->", 1)[1].split("voiceArmed =", 1)[0]
    assert "if (focused)" in focus and "imeStash.removeCallbacksAndMessages(null)" in focus
    assert "if (hardwareKeyboardConnected) hardwareInputLease = true" in focus
    assert "hardwareInputLease = false" in focus and "if (lostFocus) fieldPending = false" in focus
    assert ".onFocusChanged { onComposerFocus(it.isFocused) }" in CHAT
    assert "!keyboardUp && !fieldPending && !hardwareTyping" in CHAT


def assert_home_ime_geometry(chat, viewport):
    assert "val renderHome = homeContentReady && (voice.listening || homeInputEmpty ||" in chat
    assert "(selectedHomeRecommendation != null && pending.isEmpty() && replyDraft == null)" in chat
    assert "val homeInputReady = !keyboardUp && !fieldPending && !hardwareTyping && homeInputEmpty" in chat
    assert "if (live && renderHome && !card.loading)" in chat
    assert "typing = typingSurface && !voice.listening" in chat
    assert "heightCache.resolve(width, viewportHeight, typing || focusMode)" in viewport
    assert "Constraints.fixed(width, stableHeight)" in viewport
    assert ".clipToBounds()" in viewport and "Modifier.clearAndSetSemantics" in viewport
    measure, layer = viewport.split("child.placeRelativeWithLayer(0, 0)", 1)
    assert "imeBottomPx()" not in measure
    assert "alpha = if (focusMode) 1f else homeImeOpacity(typing, imeBottomPx()" in layer
    assert "focusMode = selectedHomeRecommendation != null && !voice.listening" in chat
    assert "CompositingStrategy.ModulateAlpha" in layer


def test_home_is_measured_at_stable_height_and_inset_alpha_is_layer_only():
    assert_home_ime_geometry(CHAT, VIEWPORT)
    for where, before, after in (
        ("viewport", "typing || focusMode", "typing"),
        ("viewport", "if (focusMode) 1f else homeImeOpacity", "homeImeOpacity"),
        ("viewport", "val viewportHeight = constraints.maxHeight",
         "val viewportHeight = constraints.maxHeight - imeBottomPx()"),
        ("chat", "focusMode = selectedHomeRecommendation != null && !voice.listening",
         "focusMode = true"),
        ("chat", "(selectedHomeRecommendation != null && pending.isEmpty() && replyDraft == null)",
         "(selectedHomeRecommendation != null)"),
    ):
        original = CHAT if where == "chat" else VIEWPORT
        assert before in original
        with pytest.raises(AssertionError):
            assert_home_ime_geometry(CHAT.replace(before, after, 1) if where == "chat" else CHAT,
                                     VIEWPORT.replace(before, after, 1) if where == "viewport" else VIEWPORT)


def test_keyboard_geometry_does_not_recompose_chat_for_popup_or_arrow():
    assert "val fieldRect = remember { arrayOfNulls<Rect>(1) }" in CHAT
    assert ".onGloballyPositioned { fieldRect[0] = it.boundsInRoot() }" in CHAT
    assert "val composerPx = remember { mutableIntStateOf(0) }" in CHAT
    assert ".onSizeChanged { composerPx.intValue = it.height }" in CHAT
    assert ".offset { IntOffset(0, -composerPx.intValue - 14.dp.roundToPx()) }" in CHAT
    assert "val frame = Rect()" in VOICE
    assert "if (now - lastMeasureAt >= 64L)" in VOICE
    assert "delay(250)" in VOICE and "polled[0]?.invoke()" in VOICE
