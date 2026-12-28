"""The actual native UI gates/geometry use the IME performance policy.

This does not claim a frame-time result. Device instrumentation is still needed.
"""
from pathlib import Path
import pytest

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
CHAT = (UI / "ChatUi.kt").read_text()
VOICE = (UI / "VoiceUi.kt").read_text()
VIEWPORT = (UI / "HomeImeViewport.kt").read_text()
DECK = (UI / "HomeDeckUi.kt").read_text()


def test_keyboard_pixels_are_not_observed_by_parent_composition():
    assert "val imeInsets = WindowInsets.ime" in CHAT
    assert "derivedStateOf(structuralEqualityPolicy()) { imeInsets.getBottom(density) > 0 }" in CHAT
    assert "val keyboardUp = imeKeyboardUp || frameKeyboardUp" in CHAT
    assert CHAT.count("imeInsets.getBottom(density)") == 2
    assert CHAT.count("imeProgress = imeProgress") == 2
    assert "imeProgressState.resolve(imeInsets.getBottom(density), imeSource.getBottom(density)," in CHAT
    assert "imeTarget.getBottom(density)" in CHAT
    assert "composerVisualProgress(input.text.isNotEmpty() || canSend, imeProgress())" in CHAT
    assert "WindowInsets.ime.getBottom" not in CHAT
    # The independent account/settings window consumes its own insets;
    # the actual chat viewport still consumes them exactly once.
    chat_viewport = CHAT.split("    val displayedRoute = settingsRoute", 1)[0]
    assert chat_viewport.count(".safeDrawingPadding()") == 1
    assert ".imePadding()" not in CHAT


def test_explicit_typing_intent_hands_off_and_cancels_stale_ime_hides():
    assert "var fieldPending by remember(navigationStore, sessionEpoch)" in CHAT
    assert "val typingSurface = keyboardUp || fieldPending" in CHAT
    assert "openingIme = fieldPending" in CHAT
    assert "composerExpanded(keyboardUp, openingIme, input.text.isNotEmpty() || canSend)" in CHAT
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
    focus = CHAT.split("onComposerFocus = focusChanged@{ focused ->", 1)[1].split("voiceArmed =", 1)[0]
    assert "if (!composerRenderCurrent()) return@focusChanged" in focus
    assert "bucketAtRender.state.ownsEditor(editorLeaseAtRender)" in CHAT
    assert "if (composerRenderCurrent() && latestTyping" in CHAT
    assert "if (focused)" in focus and "imeStash.removeCallbacksAndMessages(null)" in focus
    assert "if (hardwareKeyboardConnected) hardwareInputLease = true" in focus
    assert "hardwareInputLease = false" in focus and "if (lostFocus) fieldPending = false" in focus
    focus_callback = CHAT.split(".onFocusChanged {", 1)[1].split("}", 1)[0]
    assert "predictionFocused = it.isFocused" in focus_callback
    assert "onComposerFocus(it.isFocused)" in focus_callback
    assert "!keyboardUp && !fieldPending && !hardwareTyping" in CHAT


def assert_home_ime_geometry(chat, viewport, deck):
    assert "val renderHome = homeContentReady && (voice.listening || (!hasDraftAttachments() && replyDraft == null))" in chat
    assert "val homeHeadingOnly = !voice.listening && (hardwareTyping || input.text.isNotEmpty())" in chat
    assert "val homeInputReady = !keyboardUp && !fieldPending && !hardwareTyping && homeInputEmpty" in chat
    assert "if (live && renderHome && !card.loading)" in chat
    assert "typing = typingSurface && !voice.listening" in chat
    assert "headingOnly = homeHeadingOnly" in chat and "reduceMotion = animScaleOff" in chat
    assert "heightCache.resolve(width, viewportHeight, typing || headingOnly || focusMode)" in viewport
    assert "Constraints.fixed(width, stableHeight)" in viewport
    assert ".clipToBounds()" in viewport
    measure, placement = viewport.split("layout(width, viewportHeight)", 1)
    measure = measure.split("Layout(", 1)[1]
    assert "imeProgress()" not in measure and "geometry.value" not in measure
    assert "geometry.value = HomeImeGeometry(viewportHeight, stableHeight)" in placement
    assert "child.placeRelative(0, 0)" in placement
    assert "alpha =" not in viewport, "never fade the whole home, including its heading"
    assert "focusMode = selectedHomeRecommendation != null && !voice.listening" in chat
    assert "imeLayers = imeLayers" in chat
    assert "homeImeRecommendationAlpha(imeProgress(), headingOnly, focusMode, reduceMotion, typing)" in viewport
    assert "homeHeadingTranslation(normalPx, topPx, scrollPx, heightPx, current.viewportHeight.toFloat()" in viewport
    assert "active = !focusMode && (typing || headingOnly), compact = compact, retainedDraft = headingOnly" in viewport
    hero = deck.split("internal fun EmptyHero(", 1)[1].split("private fun CompactHomeRecommendation", 1)[0]
    heading = hero.split('testTag("home-deck-handle")', 1)[1].split("One composed tree.", 1)[0]
    assert hero.count('Text("今天，想推进哪件事？"') == 1
    assert hero.count("Text(weekdayGreeting") == 1
    assert "translationY = imeLayers.headingTranslation(normalPx, 14.dp.toPx()," in heading
    assert "scroll.value.toFloat(), size.height, progress.floatValue <= 0.001f)" in heading, "previous scroll must not hide the heading during typing"
    assert "alpha =" not in heading.split("Box(Modifier.widthIn", 1)[0]
    assert "if (imeLayers.focusMode) Modifier.clearAndSetSemantics {}" in heading
    assert "alpha = imeLayers.recommendationOpacity()" in hero
    assert "translationY = imeLayers.quickRowsTranslation()" in hero
    assert "alpha = (1f - progress.floatValue).coerceIn(0f, 1f) * imeLayers.quickRowsOpacity(liftPx)" in hero
    assert "enabled = compactReady && interactive" in hero
    assert "CompositingStrategy.ModulateAlpha" in hero


def test_home_is_measured_at_stable_height_and_only_cards_fade_with_ime():
    assert_home_ime_geometry(CHAT, VIEWPORT, DECK)
    for where, before, after in (
        ("viewport", "typing || headingOnly || focusMode", "typing"),
        ("viewport", "child.placeRelative(0, 0)", "child.placeRelativeWithLayer(0,0) { alpha = 0f }"),
        ("viewport", "val viewportHeight = constraints.maxHeight",
         "val viewportHeight = constraints.maxHeight - imeProgress().toInt()"),
        ("chat", "focusMode = selectedHomeRecommendation != null && !voice.listening",
         "focusMode = true"),
        ("chat", "val renderHome = homeContentReady && (voice.listening || (!hasDraftAttachments() && replyDraft == null))",
         "val renderHome = homeContentReady && (voice.listening || !hasDraftAttachments())"),
        ("deck", "translationY = imeLayers.headingTranslation(normalPx, 14.dp.toPx(),",
         "translationY = fixedHeadingPosition(normalPx, 14.dp.toPx(),"),
        ("deck", "alpha = imeLayers.recommendationOpacity()", "alpha = 1f"),
        ("deck", 'Text("今天，想推进哪件事？"', 'Text("今天，想推进哪件事？"); Text("今天，想推进哪件事？"'),
    ):
        original = {"chat": CHAT, "viewport": VIEWPORT, "deck": DECK}[where]
        assert before in original
        with pytest.raises(AssertionError):
            assert_home_ime_geometry(CHAT.replace(before, after, 1) if where == "chat" else CHAT,
                                     VIEWPORT.replace(before, after, 1) if where == "viewport" else VIEWPORT,
                                     DECK.replace(before, after, 1) if where == "deck" else DECK)


def test_keyboard_geometry_does_not_recompose_chat_for_popup_or_arrow():
    assert "val fieldRect = remember { arrayOfNulls<Rect>(1) }" in CHAT
    assert ".onGloballyPositioned { fieldRect[0] = it.boundsInRoot() }" in CHAT
    # Only the small arrow overlays the bottom-right history corner; no in-flow rail or geometry tracking.
    assert "composerPx" not in CHAT
    rail = CHAT.split("val bottomTicket = navigation.capture()", 1)[1].split("// ---------- .composer", 1)[0]
    assert "AnimatedVisibility(" in rail and "FenverIcon.ArrowDown" in rail
    assert ".offset" not in rail and ".align(Alignment.BottomEnd)" in rail and "Modifier.fillMaxWidth()" not in rail
    assert "val frame = Rect()" in VOICE
    assert "if (now - lastMeasureAt >= 64L)" in VOICE
    assert "delay(250)" in VOICE and "polled[0]?.invoke()" in VOICE


def test_composer_measures_one_anchor_and_moves_existing_controls():
    card = CHAT.split("private fun InputCard(", 1)[1].split("internal class PopupTextToolbar", 1)[0]
    assert card.count(".then(voiceMod)") == 1
    assert card.count("BasicTextField(") == 1
    assert card.count("GhostCircleButton(onClick = onToggleVoice") == 1
    assert card.count("GhostCircleButton(onClick = onToggleAttach") == 1
    assert "if (!expanded)" not in card
    assert "val fraction = composerVisualProgress(input.text.isNotEmpty() || canSend, imeProgress())" in card
    assert "val height = interpolateImePixel(compactHeight, expandedHeight, fraction)" in card
    assert "field.placeRelative(left," in card
    assert "voiceButton.placeRelative(0, controlY(voiceButton.height))" in card
    assert "actions.placeRelative(width - actions.width, controlY(actions.height))" in card
    assert "if (canSend && expanded && sendLane != ComposerSendLane.BLOCKED)" in card
    assert "animateContentSize()" not in card
