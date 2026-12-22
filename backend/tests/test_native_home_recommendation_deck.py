"""Native home recommendation interaction source wiring; real touch/IME needs a device."""
from pathlib import Path
import pytest

UI = (Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui/ChatUi.kt").read_text()


def test_home_requires_current_empty_and_unobstructed_chat():
    gate = UI.split("val homeContentReady =", 1)[1].split("fun chooseHomeSuggestion", 1)[0]
    for check in ("messages.isEmpty()", "!sessionLoading", "!busy", "!streamVisible",
                  "!keyboardUp", "input.text.isEmpty()", "pending.isEmpty()", "replyDraft == null",
                  "!voice.listening", "!historyWritesBlocked()", "taskView?.visible != true"):
        assert check in gate
    assert "remember(identityId, homeServer, sessionId, homeEpoch, renderHome)" in gate
    assert "rememberUpdatedState(showHome)" in gate
    assert "homeEpoch == sessionEpoch" in gate
    assert "identityId == Prefs.currentEntry()?.userId.orEmpty()" in gate
    assert "homeServer == Prefs.baseUrl" in gate


def test_home_deck_and_quick_rows_live_in_fixed_sibling_viewport():
    message_area = UI.split("val areaListState", 1)[1].split("// ---------- .composer", 1)[0]
    composer = UI.split("// ---------- .composer", 1)[1].split("InputCard(", 1)[0]
    assert 'if (card.loading) item {' in message_area
    assert 'if (live && renderHome && !card.loading) {' in message_area
    assert 'item(key = "home-recommendation-deck")' not in message_area
    assert 'EmptyHero(homeExpanded, homeProgress, homeDragging, quickPrompts,' in message_area
    assert 'FollowUpSuggestions(modelTurnPrompts ?: localTurnPrompts,' in composer
    assert 'homeProgress' not in composer
    assert 'if (card.sid == sessionId) chooseHomeSuggestion(text)' in message_area
    assert 'BackHandler(enabled = showHome && (homeExpanded || homeDeckVisible)' in UI
    hero = UI.split("internal fun EmptyHero(", 1)[1].split("private fun CompactHomeRecommendation", 1)[0]
    assert 'BoxWithConstraints(Modifier.fillMaxSize().clipToBounds()' in hero
    assert '.verticalScroll(scroll, enabled = expanded && interactive)' in hero
    assert 'HomeStarterRows(quickPrompts, maxHeight = quickHeight.dp, enabled = compactReady,' in hero
    assert 'Modifier.align(Alignment.BottomCenter).testTag("home-quick-rows")' in hero
    assert '.graphicsLayer { alpha = (1f - progress.floatValue).coerceIn(0f, 1f) }' in hero
    quick = UI.split("private fun HomeStarterRows(", 1)[1].split("internal fun FollowUpSuggestions", 1)[0]
    assert "if (enabled) Modifier.verticalScroll(scroll) else Modifier.clearAndSetSemantics {}" in quick
    assert "prompts.take(3).forEach" in quick
    assert "heightIn(min = 48.dp)" in quick
    assert "FenverIcon(icon, scheme.onSurfaceVariant, Modifier.size(18.dp))" in quick
    assert ".background(" not in quick and ".border(" not in quick


def assert_layer_only_contract(source):
    hero = source.split("internal fun EmptyHero(", 1)[1].split("private fun CompactHomeRecommendation", 1)[0]
    assert "SubcomposeLayout" not in hero and "subcompose(" not in hero
    assert hero.count("HomeRecommendationCard(recommendation,") == 1
    measure = hero.split("Layout(modifier = Modifier.fillMaxWidth(), content = {", 1)[1]
    geometry, layers = measure.split("card.placeRelativeWithLayer(0, finalY", 1)
    assert "progress.floatValue" not in geometry, "drag progress must not invalidate measurement/placement"
    assert "collapsedHeight" not in geometry
    assert geometry.count(".measure(") == 1
    assert "it.measure(Constraints.fixed(width, cardHeight))" in geometry
    assert "measurables.maxOf { it.minIntrinsicHeight(width) }" in geometry
    assert "layout(width, expandedHeight.coerceIn(" in geometry
    assert "val finalY = (cardHeight + gap) * index" in geometry
    assert "progress.floatValue.coerceIn(0f, 1f)" in layers
    assert "homeDeckLayerTranslation(collapsedY, finalY.toFloat(), p)" in layers
    assert "homeDeckLayerScale(compactScale, p)" in layers
    quick = source.split("private fun HomeStarterRows(", 1)[1].split("internal fun FollowUpSuggestions", 1)[0]
    assert "heightIn(max = maxHeight)" in quick and "maxHeight *" not in quick
    assert "progress.floatValue" not in quick
    assert "graphicsLayer { alpha = (1f - progress.floatValue)" in hero


def test_deck_measurement_and_quick_rows_do_not_follow_progress():
    assert_layer_only_contract(UI)
    # Mutation checks: regress to animated measurement/height or a second natural-height pass.
    for before, after in (
        ("val width = constraints.maxWidth", "val p = progress.floatValue; val width = constraints.maxWidth"),
        ("heightIn(max = maxHeight)", "heightIn(max = maxHeight * progress.floatValue)"),
        ("it.measure(Constraints.fixed(width, cardHeight))", "it.measure(Constraints.fixed(width, cardHeight)); it.measure(Constraints.fixed(width, cardHeight))"),
    ):
        # Restrict width mutation to the actual deck measure block.
        if before.startswith("val width"):
            idx = UI.index("Layout(modifier = Modifier.fillMaxWidth(), content = {")
            broken = UI[:idx] + UI[idx:].replace(before, after, 1)
        else:
            broken = UI.replace(before, after, 1)
        try:
            assert_layer_only_contract(broken)
        except AssertionError:
            continue
        raise AssertionError("performance regression mutation was not rejected: " + before)


def test_deck_continuous_drag_velocity_cancel_and_equal_expanded_cards():
    hero = UI.split("internal fun EmptyHero(", 1)[1].split("internal fun FollowUpSuggestions", 1)[0]
    assert "awaitEachGesture {" in hero
    assert "if (claimed) latestCancel()" in hero
    assert "latestDrag(stepY, dragRange)" in hero
    assert "tracker.calculateVelocity().y" in hero
    assert "change.consume()" in hero
    assert 'CustomAccessibilityAction("收起推荐")' in hero
    assert 'home-deck-close' not in hero and 'FenverIcon.Close' not in hero
    assert 'Modifier.clickable(onClickLabel = "收起推荐")' not in hero
    assert 'Modifier.clickable(onClickLabel = "展开推荐", onClick = onOpen)' in hero
    assert "onOpen = { latestChange(true) }" in hero
    compact = hero.split("private fun CompactHomeRecommendation", 1)[1].split("private fun HomeRecommendationCard", 1)[0]
    assert compact.count("maxLines = 1, overflow = TextOverflow.Ellipsis") == 2
    assert "填入输入框" not in compact
    assert compact.count("Modifier.matchParentSize()") == 2
    assert "onSuggestion(recommendation.prompt)" in hero
    assert 'Text("填入输入框"' in hero
    assert "homeProgress.floatValue = homeDeckDragProgress" in UI
    assert "homeExpanded = homeDeckSettleExpanded" in UI
    assert "animationSpec = tween(durationMillis = homeDeckSettleDurationMs(start, target)" in UI
    assert "if (animScaleOff) homeProgress.floatValue = target" in UI
    assert "if (!renderHome || homeDragging) return@LaunchedEffect" in UI


def test_suggestion_select_only_fills_existing_composer():
    callback = UI.split("fun chooseHomeSuggestion(text: String)", 1)[1].split("}", 1)[0]
    assert "if (!homeStillCurrent()) return" in callback
    assert "homeExpanded = false" in callback
    assert "input = TextFieldValue(text, selection = TextRange(text.length))" in callback
    assert "inputFocus.requestFocus()" in callback
    assert "sendNow(" not in callback and "streamInto(" not in callback and "Api." not in callback
    assert "homeQuickPrompts(now.get(java.util.Calendar.HOUR_OF_DAY)" in UI
    assert "now.get(java.util.Calendar.DAY_OF_WEEK)" in UI
    assert "remember(identityId, homeServer, sessionId, homeEpoch)" in UI
    pill = UI.split("internal fun FollowUpSuggestions(", 1)[1].split("/* ---------------- 待发送附件行", 1)[0]
    assert ".heightIn(min = 48.dp)" in pill

def test_upper_recommendations_distinct_from_four_quick_suggestions():
    deck = UI.split("private val HOME_RECOMMENDATIONS = listOf(", 1)[1].split("/* v0.28", 1)[0]
    assert deck.count("HomeRecommendation(") == 3
    for title in ("整理今天的任务", "读一份资料", "继续推进一个项目"):
        assert title in deck
    pool = (Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui/HomeDeckState.kt").read_text()
    prompts = pool.split("internal val HOME_QUICK_PROMPT_GROUPS = listOf(", 1)[1].split("/** Exactly three", 1)[0]
    assert prompts.count('"') >= 48
    assert all(title not in prompts for title in ("整理今天的任务", "读一份资料", "继续推进一个项目"))


def assert_full_home_viewport_drag(source):
    hero = source.split("internal fun EmptyHero(", 1)[1].split("private fun CompactHomeRecommendation", 1)[0]
    assert "if (interactive) Modifier.pointerInput(dragRange, flingThreshold, expanded, scroll)" in hero
    assert 'BoxWithConstraints(Modifier.fillMaxSize().clipToBounds().testTag("home-deck-viewport")\n        .then(gesture).padding(horizontal = 12.dp))' in hero
    assert hero.count(".then(gesture)") == 1
    assert 'Box(Modifier.fillMaxWidth().testTag("home-deck-handle")' in hero
    assert "pointerInput" not in hero.split("BoxWithConstraints", 1)[1]
    assert "awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Initial)" in hero
    assert "awaitPointerEvent(PointerEventPass.Initial)" in hero
    assert "val slop = viewConfiguration.touchSlop" in hero
    assert "if (kotlin.math.abs(dx) > slop && kotlin.math.abs(dx) >= kotlin.math.abs(dy)) break" in hero
    assert "if (kotlin.math.abs(dy) <= slop) continue" in hero
    assert "if (!expanded && dy > 0f) break" in hero
    assert "homeDeckClaimDelta(expanded, scroll.value > 0,\n                            verticalIntent, dy, stepY, slop)" in hero
    assert "if (firstDelta == null) continue" in hero
    assert hero.index("if (firstDelta == null) continue") < hero.index("claimed = true")
    assert "latestDrag(firstDelta, dragRange)" in hero
    assert "val stepY = change.position.y - change.previousPosition.y" in hero
    assert "latestDrag(stepY, dragRange)" in hero
    assert "event.changes.any { it.id != down.id && it.pressed } || change.isConsumed" in hero
    assert hero.index("claimed = true") < hero.index("change.consume()", hero.index("claimed = true"))
    assert "if (claimed) latestCancel()" in hero
    assert "verticalScroll(scroll, enabled = expanded && interactive)" in hero
    assert hero.count("val scroll = rememberScrollState()") == 1
    assert hero.index("val scroll = rememberScrollState()") < hero.index("val gesture")


def test_full_viewport_drag_is_directional_and_exclusive():
    assert_full_home_viewport_drag(UI)
    for before, after in (
        (".then(gesture)", ".then(if (!expanded) gesture else Modifier)"),
        ('testTag("home-deck-handle")', 'testTag("home-deck-handle").then(gesture)'),
        ("if (interactive) Modifier.pointerInput", "if (true) Modifier.pointerInput"),
        ("PointerEventPass.Initial)", "PointerEventPass.Main)"),
        ("if (kotlin.math.abs(dy) <= slop) continue", "if (false) continue"),
        ("if (!expanded && dy > 0f) break", "if (false) break"),
        ("scroll.value > 0,", "false,"),
        ("if (firstDelta == null) continue", "if (firstDelta == null) break"),
        ("latestDrag(firstDelta, dragRange)", "latestDrag(dy, dragRange)"),
        ("flingThreshold, expanded, scroll)", "flingThreshold, expanded, scroll, dragging)"),
    ):
        assert before in UI
        with pytest.raises(AssertionError):
            prefix, hero = UI.split("internal fun EmptyHero(", 1)
            assert_full_home_viewport_drag(prefix + "internal fun EmptyHero(" + hero.replace(before, after, 1))


def assert_light_home_frame_contract(source):
    area = source.split("EmptyHero(homeExpanded,", 1)[1].split("// ---------- .composer", 1)[0]
    start = area.split("onDragStart = {", 1)[1].split("onDrag = {", 1)[0]
    delta = area.split("onDrag = {", 1)[1].split("onDragEnd = {", 1)[0]
    end = area.split("onDragEnd = {", 1)[1].split("onDragCancel = {", 1)[0]
    assert "homeStillCurrent()" in start and "homeStillCurrent()" in end
    assert "homeStillCurrent()" not in delta and "Prefs.currentEntry()" not in delta
    assert "currentHomeAllowed && homeDragging" in delta
    assert "homeEpoch == sessionEpoch" in delta and "card.sid == sessionId" in delta
    assert "identityId == Prefs.currentId && homeServer == Prefs.baseUrl" in delta
    assert "homeProgress.floatValue = homeDeckDragProgress" in delta
    hero = source.split("internal fun EmptyHero(", 1)[1].split("private fun CompactHomeRecommendation", 1)[0]
    assert "if (!fullyReady)" not in hero and "if (interactive && !fullyReady" not in hero
    assert "if (interactive && quickHeight >= 48f)" in hero
    assert 'CustomAccessibilityAction("收起推荐")' in hero and "home-deck-close" not in hero
    quick = source.split("private fun HomeStarterRows(", 1)[1].split("internal fun FollowUpSuggestions", 1)[0]
    assert "if (enabled) Modifier.verticalScroll(scroll) else Modifier.clearAndSetSemantics {}" in quick


def test_light_home_frame_keeps_identity_boundaries_and_stable_tree():
    assert_light_home_frame_contract(UI)
    for before, after in (
        ("currentHomeAllowed && homeDragging", "homeStillCurrent() && homeDragging"),
        ("identityId == Prefs.currentId && homeServer == Prefs.baseUrl", "true"),
        ("if (interactive && quickHeight >= 48f)", "if (interactive && !fullyReady && quickHeight >= 48f)"),
        ('CustomAccessibilityAction("收起推荐")', 'CustomAccessibilityAction("其他")'),
        ("if (enabled) Modifier.verticalScroll(scroll) else Modifier.clearAndSetSemantics {}", "Modifier.verticalScroll(scroll, enabled = enabled)"),
    ):
        assert before in UI
        with pytest.raises(AssertionError):
            assert_light_home_frame_contract(UI.replace(before, after, 1))


def assert_short_home_swipe_contract(source):
    hero = source.split("internal fun EmptyHero(", 1)[1].split("private fun CompactHomeRecommendation", 1)[0]
    assert "100.dp.toPx()" in hero and "500.dp.toPx()" in hero
    settle = source.split("LaunchedEffect(renderHome, homeExpanded, homeDragging, homeEpoch, homeServer)", 1)[1].split("fun homeStillCurrent()", 1)[0]
    assert "if (!renderHome || homeDragging) return@LaunchedEffect" in settle
    assert "if (animScaleOff) homeProgress.floatValue = target" in settle
    assert "else if (start != target) animate(initialValue = start, targetValue = target" in settle
    assert "tween(durationMillis = homeDeckSettleDurationMs(start, target)" in settle
    assert "CubicBezierEasing(0.20f, 0f, 0.20f, 1f)" in settle and "spring(" not in settle
    assert "if (!homeDragging) homeProgress.floatValue = value.coerceIn(0f, 1f)" in settle
    area = source.split("EmptyHero(homeExpanded,", 1)[1].split("// ---------- .composer", 1)[0]
    assert "homeDragIntent.start(homeExpanded)" in area
    assert "homeDragIntent.record(delta, range)" in area
    assert "homeExpanded = homeDeckSettleExpanded(homeDragIntent, velocity, threshold)" in area
    cancel = area.split("onDragCancel = {", 1)[1].split("onSuggestion", 1)[0]
    assert "homeDragging = false" in cancel and "homeExpanded =" not in cancel
    assert "if (claimed) latestCancel()" in hero


def test_short_swipe_monotonic_settle_and_cancellation_contract():
    assert_short_home_swipe_contract(UI)
    for before, after in (
        ("100.dp.toPx()", "180.dp.toPx()"),
        ("500.dp.toPx()", "850.dp.toPx()"),
        ("if (!homeDragging) homeProgress.floatValue = value.coerceIn", "homeProgress.floatValue = value.coerceIn"),
        ("homeDragIntent.record(delta, range)", "Unit"),
        ("homeDragIntent.start(homeExpanded)", "Unit"),
        ("CubicBezierEasing(0.20f, 0f, 0.20f, 1f)", "CubicBezierEasing(0.20f, -1f, 0.20f, 2f)"),
    ):
        prefix, hero = UI.split("internal fun EmptyHero(", 1)
        broken = prefix + "internal fun EmptyHero(" + hero.replace(before, after, 1) if "dp.toPx" in before else UI.replace(before, after, 1)
        with pytest.raises(AssertionError):
            assert_short_home_swipe_contract(broken)
