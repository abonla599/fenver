"""Native home recommendation interaction source wiring; real touch/IME needs a device."""
from pathlib import Path

UI = (Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui/ChatUi.kt").read_text()


def test_home_requires_current_empty_and_unobstructed_chat():
    gate = UI.split("val showHome =", 1)[1].split("fun chooseHomeSuggestion", 1)[0]
    for check in ("messages.isEmpty()", "!sessionLoading", "!busy", "!streamVisible",
                  "!keyboardUp", "input.text.isEmpty()", "pending.isEmpty()", "replyDraft == null",
                  "!voice.listening", "!historyWritesBlocked()", "taskView?.visible != true"):
        assert check in gate
    assert "remember(identityId, homeServer, sessionId, homeEpoch, showHome)" in gate
    assert "rememberUpdatedState(showHome)" in gate
    assert "homeEpoch == sessionEpoch" in gate
    assert "identityId == Prefs.currentEntry()?.userId.orEmpty()" in gate
    assert "homeServer == Prefs.baseUrl" in gate


def test_home_deck_scrolls_and_quick_suggestions_live_above_composer():
    message_area = UI.split("val areaListState", 1)[1].split("// ---------- .composer", 1)[0]
    composer = UI.split("// ---------- .composer", 1)[1].split("InputCard(", 1)[0]
    assert 'if (card.loading) item {' in message_area
    assert '} else if (live && showHome) {' in message_area
    assert 'item(key = "home-recommendation-deck")' in message_area
    assert 'home-quick-suggestions' not in message_area
    assert 'QuickHomeSuggestions(quickPrompts, homeProgress,' in composer
    assert 'allowSelection = !homeDragging && !homeExpanded' in composer
    assert 'if (card.sid == sessionId) chooseHomeSuggestion(text)' in message_area
    assert 'BackHandler(enabled = showHome && (homeExpanded || homeDeckVisible)' in UI
    quick = UI.split("private fun QuickHomeSuggestions(", 1)[1].split("/* ---------------- 待发送附件行", 1)[0]
    assert "if (p >= 0.999f) return" in quick
    assert "LocalConfiguration.current.screenHeightDp" in quick
    assert ".heightIn(max = maxHeight * fraction)" in quick
    assert ".graphicsLayer { alpha = fraction }" in quick
    assert ".verticalScroll(rememberScrollState())" in quick
    assert "SuggestionPill(text, Modifier.fillMaxWidth(), enabled = enabled)" in quick


def test_deck_continuous_drag_velocity_cancel_and_equal_expanded_cards():
    hero = UI.split("private fun EmptyHero(", 1)[1].split("private fun QuickHomeSuggestions", 1)[0]
    assert "detectVerticalDragGestures(" in hero
    assert "onDragCancel = { latestCancel() }" in hero
    assert "latestDrag(amount, dragRange)" in hero
    assert "tracker.calculateVelocity().y" in hero
    assert "change.consume()" in hero
    assert 'clickable(onClickLabel = if (expanded) "收起推荐" else "展开推荐")' in hero
    assert '.semantics { stateDescription =' in hero
    assert "SubcomposeLayout(" in hero
    assert "val cardHeight = sample.maxOf { it.height }" in hero
    assert "it.measure(Constraints.fixed(width, cardHeight))" in hero
    assert "val p = progress.floatValue.coerceIn(0f, 1f)" in hero
    assert "collapsedHeight + (expandedHeight - collapsedHeight) * p" in hero
    assert "(cardHeight + gap) * index * p" in hero
    assert "scaleX = 1f - index * 0.055f * (1f - p)" in hero
    assert "scaleY = 1f - index * 0.035f * (1f - p)" in hero
    assert "alpha = 1f - index * 0.07f * (1f - p)" in hero
    assert "card.placeRelativeWithLayer(0, y" in hero
    assert "onSuggestion(recommendation.prompt)" in hero
    assert "textAlign = TextAlign.Center" in hero
    assert 'if (enabled) Modifier.clickable(onClickLabel = "使用推荐", onClick = onClick)' in hero
    assert "else Modifier.clearAndSetSemantics {}" in hero
    assert "recommendation.title" in hero and "recommendation.description" in hero
    assert 'Text("填入输入框"' in hero
    assert "homeProgress.floatValue = homeDeckDragProgress" in UI
    assert "homeExpanded = homeDeckSettleExpanded" in UI
    assert "animationSpec = spring(" in UI
    assert "if (animScaleOff) homeProgress.floatValue = target" in UI
    assert "if (!showHome || homeDragging) return@LaunchedEffect" in UI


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
    pill = UI.split("private fun SuggestionPill(", 1)[1].split("/* ---------------- 消息行", 1)[0]
    assert ".heightIn(min = 48.dp)" in pill

def test_upper_recommendations_distinct_from_four_quick_suggestions():
    deck = UI.split("private val HOME_RECOMMENDATIONS = listOf(", 1)[1].split("/* v0.28", 1)[0]
    assert deck.count("HomeRecommendation(") == 3
    for title in ("整理今天的任务", "读一份资料", "继续推进一个项目"):
        assert title in deck
    pool = (Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui/HomeDeckState.kt").read_text()
    prompts = pool.split("internal val HOME_QUICK_PROMPT_GROUPS = listOf(", 1)[1].split("/** Uses local calendar", 1)[0]
    assert prompts.count('"') >= 48
    assert all(title not in prompts for title in ("整理今天的任务", "读一份资料", "继续推进一个项目"))
