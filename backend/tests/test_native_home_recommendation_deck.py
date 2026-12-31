"""Native home recommendation interaction source wiring; real touch/IME needs a device."""
from pathlib import Path
import pytest

DIR = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
UI = (DIR / "ChatUi.kt").read_text()
DECK = (DIR / "HomeDeckUi.kt").read_text()
STATE = (DIR / "HomeDeckState.kt").read_text()


def test_home_requires_current_empty_and_unobstructed_chat():
    gate = UI.split("val homeContentReady =", 1)[1].split("fun chooseHomeSuggestion", 1)[0]
    for check in ("messages.isEmpty()", "!sessionLoading", "!busy", "!streamVisible",
                  "!keyboardUp", "input.text.isEmpty()", "!hasDraftAttachments()", "replyDraft == null",
                  "!voice.listening", "!historyWritesBlocked()", "taskView?.visible != true"):
        assert check in gate
    assert "key(deckScope)" in DECK
    assert "HomeDeckScope(identityId, homeServer, card.sid, homeEpoch)" in UI
    assert "showHome && !modelMenuOpen && settingsPage == null" in gate
    assert "drawerState.targetValue == DrawerValue.Closed" in gate
    assert "rememberUpdatedState(homeDeckInteractive)" in gate
    assert "homeEpoch == sessionEpoch" in gate
    assert "identityId == Prefs.currentEntry()?.userId.orEmpty()" in gate
    assert "homeServer == Prefs.baseUrl" in gate


def test_home_deck_and_quick_rows_live_in_fixed_sibling_viewport():
    message_area = UI.split("val areaListState", 1)[1].split("// ---------- .composer", 1)[0]
    composer = UI.split("// ---------- .composer", 1)[1].split("InputCard(", 1)[0]
    assert 'if (card.loading) item {' in message_area
    assert 'if (live && renderHome && !card.loading) {' in message_area
    assert 'item(key = "home-recommendation-deck")' not in message_area
    assert 'HomeDeckHost(' in message_area
    assert 'FollowUpSuggestions(modelTurnPrompts ?: localTurnPrompts,' in composer
    assert 'homeProgress' not in composer
    assert 'card.sid == sessionId && chooseHomeSuggestion(text)' in message_area
    assert 'BackHandler(enabled = interactive && (expanded || deckVisible))' in DECK
    hero = DECK.split("internal fun EmptyHero(", 1)[1].split("private fun CompactHomeRecommendation", 1)[0]
    assert 'BoxWithConstraints(Modifier.fillMaxSize().clipToBounds()' in hero
    assert '.verticalScroll(scroll, enabled = expanded && interactive)' in hero
    assert 'HomeStarterRows(quickPrompts, maxHeight = quickHeight.dp, enabled = compactReady && interactive,' in hero
    assert 'Modifier.align(Alignment.BottomCenter).testTag("home-quick-rows")' in hero
    assert 'alpha = (1f - progress.floatValue).coerceIn(0f, 1f) * imeLayers.quickRowsOpacity(liftPx)' in hero
    quick = DECK.split("private fun HomeStarterRows(", 1)[1]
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
    assert "scaleY =" not in layers and "scaleX =" not in layers
    assert "alpha = p" not in layers
    card = source.split("private fun HomeRecommendationCard", 1)[1].split("/** Empty-chat starters", 1)[0]
    assert "drawWithCache {" in card
    draw = card.split("drawWithCache {", 1)[1].split("onDrawWithContent {", 1)
    assert "progress.floatValue" not in draw[0]
    assert "homeDeckVisibleHeight(compactHeightPx, size.height, p)" in draw[1]
    assert "clipPath(outline)" in draw[1] and "drawRoundRect(scheme.surface" in draw[1]
    assert "homeDeckDetailAlpha(index, progress.floatValue)" in card
    assert "scaleY =" not in card and "scaleX =" not in card
    quick = source.split("private fun HomeStarterRows(", 1)[1]
    assert "heightIn(max = maxHeight)" in quick and "maxHeight *" not in quick
    assert "progress.floatValue" not in quick
    assert "alpha = (1f - progress.floatValue).coerceIn(0f, 1f) * imeLayers.quickRowsOpacity(liftPx)" in hero


def test_deck_measurement_and_quick_rows_do_not_follow_progress():
    assert_layer_only_contract(DECK)
    # Mutation checks: regress to animated measurement/height or a second natural-height pass.
    for before, after in (
        ("val width = constraints.maxWidth", "val p = progress.floatValue; val width = constraints.maxWidth"),
        ("heightIn(max = maxHeight)", "heightIn(max = maxHeight * progress.floatValue)"),
        ("it.measure(Constraints.fixed(width, cardHeight))", "it.measure(Constraints.fixed(width, cardHeight)); it.measure(Constraints.fixed(width, cardHeight))"),
        ("// Shape reveal is draw-only inside the card.", "scaleY = p // Shape reveal is draw-only inside the card."),
        ("val outline = Path()", "val outline = Path(); val p = progress.floatValue"),
    ):
        # Restrict width mutation to the actual deck measure block.
        if before.startswith("val width"):
            idx = DECK.index("Layout(modifier = Modifier.fillMaxWidth(), content = {")
            broken = DECK[:idx] + DECK[idx:].replace(before, after, 1)
        else:
            broken = DECK.replace(before, after, 1)
        try:
            assert_layer_only_contract(broken)
        except AssertionError:
            continue
        raise AssertionError("performance regression mutation was not rejected: " + before)


def test_deck_continuous_drag_velocity_cancel_and_equal_expanded_cards():
    hero = DECK.split("internal fun EmptyHero(", 1)[1]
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
    assert "Modifier.matchParentSize()" not in compact
    assert ".background(" not in compact and ".border(" not in compact
    assert "homeDeckCompactContentAlpha(p)" in hero
    assert "onBodyClick = { onRecommendation(recommendation, HomeRecommendationMode.BODY) }" in hero
    assert "onActionClick = { onRecommendation(recommendation, HomeRecommendationMode.ACTION) }" in hero
    assert "Text(recommendation.action" in hero
    assert "return homeDeckDragProgress(progress, delta, homeDeckVisualRange(range))" in STATE
    assert "expanded = homeDeckSettleExpanded" in STATE
    assert "animationSpec = tween(durationMillis = homeDeckSettleDurationMs(start, target)" in DECK
    assert "if (animScaleOff) progress.floatValue = target" in DECK
    assert "if (dragging) return@LaunchedEffect" in DECK


def test_suggestion_select_only_fills_existing_composer():
    callback = UI.split("fun chooseHomeSuggestion(text: String)", 1)[1].split("}", 1)[0]
    assert "if (!homeStillCurrent()) return false" in callback
    assert "motion.setTarget(false)" in DECK.split("onSuggestion = { text ->", 1)[1].split("internal fun EmptyHero", 1)[0]
    assert "input = TextFieldValue(text, selection = TextRange(text.length))" in callback
    assert "if (!voiceMode) fieldPending = true" in callback
    effect = UI.split("LaunchedEffect(fieldPending, keyboardUp)", 1)[1].split("val voiceHoldMod", 1)[0]
    assert "if (!fieldPending) return@LaunchedEffect" in effect
    assert effect.index("withFrameNanos { }") < effect.index("inputFocus.requestFocus()") < effect.index("keyboardController?.show()")
    assert "sendNow(" not in callback and "streamInto(" not in callback and "Api." not in callback
    assert "starterRotation.forScope(deckScope, now.get(java.util.Calendar.DAY_OF_WEEK))" in DECK
    assert "now.get(java.util.Calendar.DAY_OF_WEEK)" in DECK
    assert "key(deckScope)" in DECK and "deckScope.epoch)" in DECK
    pill = UI.split("internal fun FollowUpSuggestions(", 1)[1].split("/* ---------------- 待发送附件行", 1)[0]
    assert ".heightIn(min = 48.dp)" in pill

def assert_scoped_catalog_contract(source, catalog, state, chat=UI):
    """Kotlin catalog tests cover rotation; bind that tested selector to the real home."""
    host = source.split("internal fun HomeDeckHost(", 1)[1].split("internal fun EmptyHero(", 1)[0]
    assert "key(deckScope)" in host
    assert "homeRecommendations(" in host, "the visible deck must consume the rotating catalog"
    assert "starterRotation.forScope(deckScope, now.get(java.util.Calendar.DAY_OF_WEEK))" in host, "keep distinct compact starter selection"
    assert "val homeStarterRotation = remember(identityId, homeServer) { HomeStarterRotation() }" in chat
    assert "starterRotation = homeStarterRotation" in chat
    assert "val now = remember { java.util.Calendar.getInstance() }" in host
    assert "val recommendations = remember {" in host
    assert "val quickPrompts = remember {" in host
    assert host.count("deckScope.epoch)") == 1
    selector = host.split("val recommendations = remember {", 1)[1].split("fun publishBoundary()", 1)[0]
    for forbidden in ("sessions", "title", "Api.", "Prefs.", "localStartFollowUps"):
        assert forbidden not in selector
    hero = source.split("internal fun EmptyHero(", 1)[1].split("private fun CompactHomeRecommendation", 1)[0]
    assert "recommendations = recommendations" in host
    assert "recommendations.forEachIndexed" in hero
    assert "CompactHomeRecommendation(recommendations.first()" in hero
    assert "private val HOME_RECOMMENDATIONS" not in source
    assert "HOME_RECOMMENDATIONS" not in source, "do not bypass the rotating selector on screen"
    assert "internal fun homeRecommendations(" in catalog
    assert "internal enum class HomeRecommendationKind" in catalog
    assert catalog.count("HomeRecommendation(") >= 48
    prompts = state.split("internal val HOME_QUICK_PROMPT_GROUPS = listOf(", 1)[1].split("/** Exactly three", 1)[0]
    assert prompts.count('"') >= 160
    starter_selector = state.split("internal fun homeQuickPrompts(", 1)[1].split("internal fun homeStarterKind", 1)[0]
    assert "random: Random = Random.Default" in starter_selector
    assert ".shuffled(random).take(3)" in starter_selector
    assert ".random(random)" in starter_selector
    assert "if (scope == lastScope) return snapshot" in starter_selector
    assert "scope.owner != lastScope?.owner || scope.server != lastScope?.server" in starter_selector
    assert "seen.clear()" in starter_selector and "snapshot = emptyList()" in starter_selector
    assert "eligible.filterNot { it in previous }" in starter_selector
    for forbidden in ("Api.", "Prefs.", "java.net.", "android.content.", "localStartFollowUps"):
        assert forbidden not in starter_selector
    # This catalog must not query private account information or consume paid models.
    for forbidden in ("Api.", "Prefs.", "localStartFollowUps(", "java.net.", "android.content.", "sessionId"):
        assert forbidden not in catalog
    for generic in ("整理今天的任务", "读一份资料", "继续推进一个项目"):
        assert generic not in catalog


def test_upper_deck_rotates_independently_of_quick_suggestions():
    catalog = (DIR / "HomeRecommendationCatalog.kt").read_text()
    assert_scoped_catalog_contract(DECK, catalog, STATE)
    for before, after in (
        ("key(deckScope)", "key(Unit)"),
        ("homeRecommendations(", "fixedRecommendations("),
        ("starterRotation.forScope(", "reuseDeckPrompts("),
        ("val quickPrompts = remember {", "val quickPrompts = run {"),
        ("val recommendations = remember {", "val recommendations = run {"),
        ("recommendations.forEachIndexed", "fixedCards.forEachIndexed"),
        ("CompactHomeRecommendation(recommendations.first()", "CompactHomeRecommendation(fixed.first()"),
    ):
        assert before in DECK
        with pytest.raises(AssertionError):
            assert_scoped_catalog_contract(DECK.replace(before, after, 1), catalog, STATE)
    with pytest.raises(AssertionError):
        assert_scoped_catalog_contract(DECK, catalog + "\nval paid = Api.model()", STATE)
    for before, after in (
        (".shuffled(random).take(3)", ".take(3)"),
        ("(unused.ifEmpty { available }).random(random)", "available.first()"),
        ("if (scope == lastScope) return snapshot", "if (false) return snapshot"),
        ("eligible.filterNot { it in previous }", "eligible"),
    ):
        with pytest.raises(AssertionError):
            assert_scoped_catalog_contract(DECK, catalog, STATE.replace(before, after, 1))
    with pytest.raises(AssertionError):
        assert_scoped_catalog_contract(DECK, catalog, STATE, UI.replace(
            "remember(identityId, homeServer) { HomeStarterRotation() }", "remember { HomeStarterRotation() }", 1))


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
    assert hero.index("if (firstDelta == null) continue") < hero.index("if (!latestStart()) break") < hero.index("claimed = true")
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
    assert_full_home_viewport_drag(DECK)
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
        assert before in DECK
        with pytest.raises(AssertionError):
            prefix, hero = DECK.split("internal fun EmptyHero(", 1)
            assert_full_home_viewport_drag(prefix + "internal fun EmptyHero(" + hero.replace(before, after, 1))


def assert_light_home_frame_contract(chat, source, state):
    area = chat.split("HomeDeckHost(", 1)[1].split("// ---------- .composer", 1)[0]
    assert "HomeDeckScope(identityId, homeServer, card.sid, homeEpoch)" in area
    assert "validateBoundary = { card.sid == sessionId && homeStillCurrent() }" in area
    assert "card.sid == sessionId && chooseHomeSuggestion(text)" in area
    gate = chat.split("fun homeStillCurrent()", 1)[1].split("fun chooseHomeSuggestion", 1)[0]
    assert "currentHomeAllowed" in gate and "homeEpoch == sessionEpoch" in gate
    assert "identityId == Prefs.currentEntry()?.userId.orEmpty() && homeServer == Prefs.baseUrl" in gate
    assert not any(old in chat for old in ("homeProgress", "homeDragging", "homeExpanded"))
    host = source.split("internal fun HomeDeckHost(", 1)[1].split("internal fun EmptyHero(", 1)[0]
    assert "key(deckScope)" in host
    assert "val motion = remember { HomeDeckMotion() }" in host
    assert "val latestInteractive by rememberUpdatedState(interactive)" in host
    start = host.split("onDragStart = {", 1)[1].split("onDrag = {", 1)[0]
    delta = host.split("onDrag = {", 1)[1].split("onDragEnd = {", 1)[0]
    end = host.split("onDragEnd = {", 1)[1].split("onDragCancel = {", 1)[0]
    assert "motion.begin(latestInteractive && latestValidate())" in start
    assert "progress.floatValue = motion.move(progress.floatValue, delta, range, latestInteractive)" in delta
    assert "motion.finish(velocity, threshold, latestInteractive && latestValidate())" in end
    move = state.split("fun move(progress:", 1)[1].split("fun finish(", 1)[0]
    assert all(forbidden not in delta + move for forbidden in ("latestValidate()", "Prefs.", "Api.", "publishBoundary()", "homeStillCurrent()"))
    assert "if (!dragging || !allowed) return progress" in move
    assert "data class HomeDeckScope(val owner: String, val server: String, val session: String, val epoch: Int)" in state
    hero = source.split("internal fun EmptyHero(", 1)[1].split("private fun CompactHomeRecommendation", 1)[0]
    assert "if (!fullyReady)" not in hero and "if (interactive && !fullyReady" not in hero
    assert "if ((interactive || imeLayers.keepsStartersMounted) && quickHeight >= 48f)" in hero
    assert 'CustomAccessibilityAction("收起推荐")' in hero and "home-deck-close" not in hero
    quick = source.split("private fun HomeStarterRows(", 1)[1]
    assert "if (enabled) Modifier.verticalScroll(scroll) else Modifier.clearAndSetSemantics {}" in quick


def test_light_home_frame_keeps_identity_boundaries_and_stable_tree():
    assert_light_home_frame_contract(UI, DECK, STATE)
    for source, before, after in (
        ("chat", "validateBoundary = { card.sid == sessionId && homeStillCurrent() }", "validateBoundary = { true }"),
        ("deck", "key(deckScope)", "key(Unit)"),
        ("deck", "motion.move(progress.floatValue, delta, range, latestInteractive)", "motion.move(progress.floatValue, delta, range, latestValidate())"),
        ("deck", "motion.finish(velocity, threshold, latestInteractive && latestValidate())", "motion.finish(velocity, threshold, true)"),
        ("state", "if (!dragging || !allowed) return progress", "if (!dragging) return progress"),
        ("deck", "if ((interactive || imeLayers.keepsStartersMounted) && quickHeight >= 48f)",
         "if (interactive && !fullyReady && quickHeight >= 48f)"),
        ("deck", 'CustomAccessibilityAction("收起推荐")', 'CustomAccessibilityAction("其他")'),
        ("deck", "if (enabled) Modifier.verticalScroll(scroll) else Modifier.clearAndSetSemantics {}", "Modifier.verticalScroll(scroll, enabled = enabled)"),
    ):
        original = {"chat": UI, "deck": DECK, "state": STATE}[source]
        assert before in original
        c = UI.replace(before, after, 1) if source == "chat" else UI
        d = DECK.replace(before, after, 1) if source == "deck" else DECK
        st = STATE.replace(before, after, 1) if source == "state" else STATE
        with pytest.raises(AssertionError):
            assert_light_home_frame_contract(c, d, st)


def assert_short_home_swipe_contract(source, state):
    hero = source.split("internal fun EmptyHero(", 1)[1].split("private fun CompactHomeRecommendation", 1)[0]
    assert "100.dp.toPx()" in hero and "500.dp.toPx()" in hero
    settle = source.split("LaunchedEffect(expanded, dragging, animScaleOff)", 1)[1].split("BackHandler", 1)[0]
    assert "if (dragging) return@LaunchedEffect" in settle
    assert "if (animScaleOff) progress.floatValue = target" in settle
    assert "else if (start != target) animate(initialValue = start, targetValue = target" in settle
    assert "tween(durationMillis = homeDeckSettleDurationMs(start, target)" in settle
    assert "CubicBezierEasing(0.20f, 0f, 0.20f, 1f)" in settle and "spring(" not in settle
    assert "if (!motion.dragging) progress.floatValue = value.coerceIn(0f, 1f)" in settle
    assert "intent.start(expanded)" in state
    assert "intent.record(delta, range)" in state
    assert "if (dragging && allowed) expanded = homeDeckSettleExpanded(intent, velocity, threshold)" in state
    cancel = source.split("onDragCancel = {", 1)[1].split("onSuggestion", 1)[0]
    assert "motion.cancel()" in cancel and "setTarget" not in cancel
    assert "if (claimed) latestCancel()" in hero


def test_short_swipe_monotonic_settle_and_cancellation_contract():
    assert_short_home_swipe_contract(DECK, STATE)
    for where, before, after in (
        ("deck", "100.dp.toPx()", "180.dp.toPx()"),
        ("deck", "500.dp.toPx()", "850.dp.toPx()"),
        ("deck", "if (!motion.dragging) progress.floatValue = value.coerceIn", "progress.floatValue = value.coerceIn"),
        ("state", "intent.record(delta, range)", "Unit"),
        ("state", "intent.start(expanded)", "Unit"),
        ("deck", "CubicBezierEasing(0.20f, 0f, 0.20f, 1f)", "CubicBezierEasing(0.20f, -1f, 0.20f, 2f)"),
    ):
        original = DECK if where == "deck" else STATE
        assert before in original
        with pytest.raises(AssertionError):
            assert_short_home_swipe_contract(DECK.replace(before, after, 1) if where == "deck" else DECK,
                                             STATE.replace(before, after, 1) if where == "state" else STATE)


def assert_home_focus_contract(chat, source, lease):
    """Selected task draft is a scoped, local preview—not a send or an edit loss."""
    gate = chat.split("val homeContentReady =", 1)[1].split("val finalAssistant", 1)[0]
    assert "val focusScope = HomeDeckScope(identityId, homeServer, sessionId, homeEpoch)" in gate
    assert "remember(focusScope) { mutableStateOf<HomeRecommendationFocus?>(null) }" in gate
    assert "val renderHome = homeContentReady && (voice.listening || (!hasDraftAttachments() && replyDraft == null))" in gate
    assert "val homeHeadingOnly = !voice.listening && (hardwareTyping || input.text.isNotEmpty())" in gate
    assert "val homeDeckInteractive = showHome && !modelMenuOpen && settingsPage == null &&" in gate
    assert "selectedHomeRecommendation == null &&" in gate
    focusgate = gate.split("val homeFocusInteractive =", 1)[1].split("val currentHomeFocusAllowed", 1)[0]
    for predicate in ("homeContentReady && !preparingSend && selectedHomeRecommendation != null", "!hasDraftAttachments()",
                      "replyDraft == null", "!voice.listening", "!modelMenuOpen", "!attachOpen",
                      "settingsPage == null", "drawerState.currentValue == DrawerValue.Closed",
                      "drawerState.targetValue == DrawerValue.Closed"):
        assert predicate in focusgate
    invalidate = gate.split("LaunchedEffect(homeContentReady", 1)[1]
    assert "if (!homeContentReady || hasDraftAttachments() || replyDraft != null || voice.listening)" in invalidate
    assert "homeRecommendationFocus = null" in invalidate
    assert "input =" not in invalidate

    choose = chat.split("fun chooseHomeRecommendation(recommendation: HomeRecommendation, mode: HomeRecommendationMode)", 1)[1].split("fun sendFromComposer", 1)[0]
    assert "if (!homeStillCurrent() || preparingSend || attachOpen || homeRecommendationFocus != null) return false" in choose
    assert "if (voiceMode) setVoiceMode(false)" in choose
    assert "if (mode == HomeRecommendationMode.ACTION && !chooseHomeSuggestion(recommendation.prompt)) return false" in choose
    assert choose.index("chooseHomeSuggestion(recommendation.prompt)") < choose.index("homeRecommendationFocus = HomeRecommendationFocus(focusScope, recommendation, mode)") < choose.index("fieldPending = true")
    assert "sendNow(" not in choose and "sendComposer(" not in choose and "streamInto(" not in choose and "Api." not in choose
    assert "input =" not in choose
    dismiss = chat.split("fun dismissHomeRecommendation(expected: HomeRecommendationFocus)", 1)[1].split("BackHandler", 1)[0]
    assert "!currentHomeFocusAllowed || !hostCurrent()" in dismiss
    assert "focusScope != HomeDeckScope(identityId, Prefs.baseUrl, sessionId, sessionEpoch)" in dismiss
    assert "homeRecommendationFocus != expected) return" in dismiss
    assert "if (expected.canClearDraft(focusScope, input.text) && !hasDraftAttachments() && currentReply() == null)" in dismiss
    assert 'input = TextFieldValue("")' in dismiss
    assert "homeRecommendationFocus = null" in dismiss
    assert "stashIme()" in dismiss
    assert "sendNow(" not in dismiss and "Api." not in dismiss
    assert "BackHandler(enabled = homeFocusInteractive && !keyboardUp && !fieldPending)" in chat
    assert "homeRecommendationFocus?.let { dismissHomeRecommendation(it) }" in chat
    composer = chat.split("// ---------- .composer", 1)[1]
    assert "homeRecommendationFocus = homeRecommendationFocus?.recordEdit(input.text, edited.text)" in composer
    assert "mode == HomeRecommendationMode.ACTION && scope == current && !edited && text == recommendation.prompt" in lease
    assert "if (edited || before == after) this else copy(edited = true)" in lease

    host = source.split("internal fun HomeDeckHost(", 1)[1].split("internal fun EmptyHero(", 1)[0]
    cb = host.split("onRecommendation = { recommendation, mode ->", 1)[1].split("onSuggestion =", 1)[0]
    assert "latestInteractive && latestValidate()" in cb
    assert "latestRecommendation(recommendation, mode)" in cb
    assert "motion.setTarget" not in cb, "card preview must preserve expanded target and list scroll"
    assert "selectedRecommendationId = selectedRecommendation?.id" in host
    hero = source.split("internal fun EmptyHero(", 1)[1].split("private fun CompactHomeRecommendation", 1)[0]
    assert "if (selectedRecommendationId == recommendation.id) Modifier.graphicsLayer { alpha = 0f }" in hero
    assert "else Modifier), enabled = fullyReady && interactive" in hero
    assert "onBodyClick = { onRecommendation(recommendation, HomeRecommendationMode.BODY) }" in hero
    assert "onActionClick = { onRecommendation(recommendation, HomeRecommendationMode.ACTION) }" in hero
    assert "if (!expanded && scroll.value != 0) scroll.scrollTo(0)" in hero

    area = chat.split("HomeDeckHost(", 1)[1].split("// ---------- .composer", 1)[0]
    assert "selectedRecommendation = selectedHomeRecommendation" in area
    assert "card.sid == sessionId && chooseHomeRecommendation(recommendation, mode)" in area
    assert "if (focusAtRender != null && !voice.listening)" in area
    assert "HomeSuggestionFocusOverlay(focusAtRender.recommendation," in area
    assert "interactive = homeFocusInteractive" in area
    overlay = source.split("internal fun HomeSuggestionFocusOverlay(", 1)[1].split("/** Empty-chat starters", 1)[0]
    assert "Modifier.fillMaxSize().clipToBounds()" in overlay
    assert ".align(Alignment.Center)" in overlay
    assert "scheme.background.copy(alpha =" in overlay and "scheme.surface" in overlay
    assert ".blur(" not in overlay, "avoid expensive full-screen render effects through IME"
    assert 'onClickLabel = "返回推荐列表"' in overlay
    assert "latestDismiss()" in overlay
    assert "detectTapGestures(onTap = {})" in overlay
    assert "recommendation.title" in overlay and "recommendation.description" in overlay
    assert "sendNow(" not in overlay and "onSend" not in overlay and "Api." not in overlay


def test_home_focus_preserves_scope_untouched_draft_and_scroll():
    lease = (DIR / "HomeRecommendationFocus.kt").read_text()
    assert_home_focus_contract(UI, DECK, lease)
    for where, before, after in (
        ("chat", "remember(focusScope)", "remember(Unit)"),
        ("chat", "selectedHomeRecommendation == null &&", "true &&"),
        ("chat", "mode == HomeRecommendationMode.ACTION && !chooseHomeSuggestion(recommendation.prompt)", "!chooseHomeSuggestion(recommendation.prompt)"),
        ("chat", "chooseHomeSuggestion(recommendation.prompt)", "chooseHomeSuggestion(recommendation.title)"),
        ("chat", "focusScope != HomeDeckScope(identityId, Prefs.baseUrl, sessionId, sessionEpoch) ||\n            homeRecommendationFocus != expected", "false ||\n            homeRecommendationFocus != expected"),
        ("chat", "homeRecommendationFocus != expected", "false"),
        ("chat", "expected.canClearDraft(focusScope, input.text)", "true"),
        ("chat", "homeFocusInteractive && !keyboardUp && !fieldPending", "homeFocusInteractive"),
        ("chat", "recordEdit(input.text, edited.text)", "copy(edited = false)"),
        ("chat", "card.sid == sessionId && chooseHomeRecommendation(recommendation, mode)", "chooseHomeRecommendation(recommendation, mode)"),
        ("deck", "if (latestInteractive && latestValidate()) latestRecommendation(recommendation, mode)", "latestRecommendation(recommendation, mode)"),
        ("deck", "latestRecommendation(recommendation, mode)", "motion.setTarget(false); latestRecommendation(recommendation, mode)"),
        ("deck", "selectedRecommendationId == recommendation.id", "false"),
        ("lease", "mode == HomeRecommendationMode.ACTION && scope == current && !edited && text == recommendation.prompt", "text == recommendation.prompt"),
        ("lease", "copy(edited = true)", "copy(edited = false)"),
    ):
        original = {"chat": UI, "deck": DECK, "lease": lease}[where]
        assert before in original
        with pytest.raises(AssertionError):
            assert_home_focus_contract(UI.replace(before, after, 1) if where == "chat" else UI,
                                       DECK.replace(before, after, 1) if where == "deck" else DECK,
                                       lease.replace(before, after, 1) if where == "lease" else lease)

def assert_body_action_contract(chat, deck, lease):
    hero = deck.split("internal fun EmptyHero(", 1)[1].split("private fun CompactHomeRecommendation", 1)[0]
    assert "onBodyClick = { onRecommendation(recommendation, HomeRecommendationMode.BODY) }" in hero
    assert "onActionClick = { onRecommendation(recommendation, HomeRecommendationMode.ACTION) }" in hero
    # Parent body and nested action are separately clickable; compact tap still expands.
    card = deck.split("private fun HomeRecommendationCard(", 1)[1].split("internal fun HomeSuggestionFocusOverlay", 1)[0]
    assert 'onClickLabel = "围绕此内容展开对话", onClick = onBodyClick' in card
    assert 'onClickLabel = recommendation.action, onClick = onActionClick' in card
    assert card.count("Modifier.clickable(role = Role.Button") == 2
    assert "CompactHomeRecommendation(recommendations.first()" in hero
    assert "onOpen = { latestChange(true) }" in hero
    assert "bodyContext = focusAtRender.mode == HomeRecommendationMode.BODY" in chat
    assert 'if (bodyContext) Text("发送文字时将带上此主题"' in deck
    assert 'val inputPlaceholder = if (replying) "回复" else if (bodyRecommendationFocus) "围绕此内容展开对话" else "问问 Fenver"' in chat
    assert "bodyRecommendationFocus = composerFocusAtRender?.mode == HomeRecommendationMode.BODY" in chat

    wrapper = chat.split("fun sendFromComposer(", 1)[1].split("fun dismissHomeRecommendation", 1)[0]
    assert "!currentFocus.sameLease(focusAtRender)" in wrapper
    assert "currentFocus == null || currentFocus.mode != HomeRecommendationMode.BODY" in wrapper
    for predicate in ("origin != currentQuoteOrigin()", "!hostCurrent()", "!composerVm.reply.matches(rendered, origin)",
                      "!currentHomeFocusAllowed", "preparingSend", "historyWritesBlocked()", "messages.isNotEmpty()",
                      "voiceMode", "voice.listening", "attachOpen", "hasDraftAttachments()", "currentReply() != null",
                      "rendered != null", "text != input.text",
                      "focusScope != HomeDeckScope(identityId, Prefs.baseUrl, sessionId, sessionEpoch)"):
        assert predicate in wrapper
    assert "val contextualText = currentFocus.contextualBodyText(focusScope, text) ?: return" in wrapper
    # The existing actual draft-capture acceptance path sees exactly the message
    # that will be sent. A rejected preflight leaves a visible, retryable draft;
    # it never appends title again on retry or bypasses quote/stream protection.
    ordered = ("val contextualText", "input = TextFieldValue(contextualText", "homeRecommendationFocus = null", "sendComposer(input.text, rendered, origin)")
    assert all(item in wrapper for item in ordered)
    assert [wrapper.index(item) for item in ordered] == sorted(wrapper.index(item) for item in ordered)
    assert "sendNow(" not in wrapper and "Api." not in wrapper and "streamInto(" not in wrapper
    assert "composer.accepted(draftCapture, intent.text, intent.attachments)" in chat
    assert chat.count("sendFromComposer(input.text, renderedReply, quoteOriginAtRender, composerFocusAtRender)") == 2
    assert "if (!voiceMode) homeRecommendationFocus = null" in chat
    help_action = chat.split('EngineRow("用系统语音输入")', 1)[1].split("EngineRow(", 1)[0]
    assert "voiceCurrent(voiceOrigin)" in help_action and "homeRecommendationFocus = null" in help_action
    assert help_action.index("homeRecommendationFocus = null") < help_action.index("trySystemVoice()")
    assert "if (lease != null && voiceCurrent(lease.origin)) sendRecognized(t, lease)" in chat  # external voice still uses the original recognized-text lease
    assert "sendNow(item.text, reply = null, queuedDispatch = claim)" in chat
    assert "other != null && scope == other.scope && token === other.token" in lease
    context = lease.split("fun contextualBodyText(", 1)[1]
    assert "mode != HomeRecommendationMode.BODY || scope != current || clean.isEmpty()" in context
    assert "recommendation.title" in context and "recommendation.prompt" not in context and "recommendation.description" not in context
    assert "if (clean.startsWith(prefix)) clean else prefix + clean" in context


def test_body_tap_is_distinct_and_only_explicit_text_send_adds_visible_context():
    lease = (DIR / "HomeRecommendationFocus.kt").read_text()
    assert_body_action_contract(UI, DECK, lease)
    for where, before, after in (
        ("deck", "onBodyClick = { onRecommendation(recommendation, HomeRecommendationMode.BODY) }",
         "onBodyClick = { onRecommendation(recommendation, HomeRecommendationMode.ACTION) }"),
        ("deck", 'onClickLabel = recommendation.action, onClick = onActionClick',
         'onClickLabel = recommendation.action, onClick = onBodyClick'),
        ("chat", "!currentFocus.sameLease(focusAtRender)", "false"),
        ("chat", "input = TextFieldValue(contextualText, selection = TextRange(contextualText.length))", "Unit"),
        ("chat", "homeRecommendationFocus = null\n        sendComposer(input.text, rendered, origin)", "sendComposer(input.text, rendered, origin)"),
        ("chat", "sendComposer(input.text, rendered, origin)", "sendNow(contextualText)"),
        ("lease", "|| clean.isEmpty()", ""),
        ("lease", "token === other.token", "true"),
        ("lease", "recommendation.title", "recommendation.prompt"),
    ):
        original = {"chat": UI, "deck": DECK, "lease": lease}[where]
        assert before in original
        with pytest.raises(AssertionError):
            assert_body_action_contract(UI.replace(before, after, 1) if where == "chat" else UI,
                                        DECK.replace(before, after, 1) if where == "deck" else DECK,
                                        lease.replace(before, after, 1) if where == "lease" else lease)


def assert_starter_hit_area(source):
    quick = source.split("private fun HomeStarterRows(", 1)[1]
    assert "Column(modifier.widthIn(max = 440.dp).fillMaxWidth().heightIn(max = maxHeight)" in quick
    # The row itself must wrap its contents; only its non-clickable parent spans
    # the viewport. Preserve min touch height, padding and the actual callback.
    row = quick.split("Row(Modifier", 1)[1].split("verticalAlignment = Alignment.CenterVertically", 1)[0]
    assert ".heightIn(min = 48.dp)" in row
    assert "fillMaxWidth()" not in row and "weight(" not in row and "matchParentSize()" not in row
    assert 'if (enabled) Modifier.clickable(onClickLabel = "填入输入框") { onSuggestion(text) }' in row
    assert ".padding(horizontal = 8.dp, vertical = 5.dp)" in row
    assert quick.count(".clickable(") == 1


def test_starter_only_icon_and_label_respond_to_tap():
    assert_starter_hit_area(DECK)
    with pytest.raises(AssertionError):
        prefix, quick = DECK.split("private fun HomeStarterRows(", 1)
        assert_starter_hit_area(prefix + "private fun HomeStarterRows(" + quick.replace(
            "Row(Modifier.heightIn(min = 48.dp)", "Row(Modifier.fillMaxWidth().heightIn(min = 48.dp)", 1))


def test_compact_deck_reserves_wrapped_heading_and_rear_peeks_before_quick_rows():
    hero = DECK.split("internal fun EmptyHero(", 1)[1].split("private fun CompactHomeRecommendation", 1)[0]
    reserve = hero.split("val compactCardHeight =", 1)[1].split("val collapsedLift =", 1)[0]
    # At 2x linear scaling with a two-line title, even the front card ends at
    # 14 + 40 + 5 + 120 + 14 + 144 = 337dp, beyond the old 316dp budget.
    assert "val headingWidth = Constraints(maxWidth = constraints.maxWidth)" in reserve
    for label, style in (("weekdayGreeting", "bodyMedium"), ('"今天，想推进哪件事？"', "titleLarge")):
        assert f"Text({label}, style = MaterialTheme.typography.{style}" in hero
        assert f"measure({label}, MaterialTheme.typography.{style}," in reserve
    assert reserve.count("constraints = headingWidth).size.height") == 2
    assert "14.dp.roundToPx() * 2 + greetingPx + 5.dp.roundToPx() + titlePx" in reserve
    assert "compactCardHeight.roundToPx() + peekPx * (recommendations.size - 1)" in reserve
    assert "val compactSpace = maxOf(158f * fontScale, with(density) { requiredPx.toDp().value })" in reserve
    assert "maxHeight.value - compactSpace" in reserve
    assert "progress.floatValue" not in reserve
