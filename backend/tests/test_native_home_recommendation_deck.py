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


def test_home_deck_and_legacy_suggestions_share_weighted_scroll_not_composer():
    message_area = UI.split("val areaListState", 1)[1].split("// ---------- .composer", 1)[0]
    composer = UI.split("// ---------- .composer", 1)[1].split("InputCard(", 1)[0]
    assert 'if (card.loading) item {' in message_area
    assert '} else if (live && showHome) {' in message_area
    assert 'item(key = "home-recommendation-deck")' in message_area
    assert 'if (!homeExpanded) item(key = "home-quick-suggestions")' in message_area
    assert 'Column(Modifier.fillMaxWidth().padding(bottom = 8.dp)' in message_area
    assert 'SuggestionPill(text, Modifier.fillMaxWidth())' in message_area
    assert 'if (card.sid == sessionId) chooseHomeSuggestion(text)' in message_area
    assert 'CHAT_SUGGESTIONS' not in composer
    assert 'BackHandler(enabled = showHome && homeExpanded' in UI


def test_deck_drag_direction_threshold_cancel_and_accessibility():
    hero = UI.split("private fun EmptyHero(", 1)[1].split("/* ---------------- 待发送附件行", 1)[0]
    assert "36.dp.toPx()" in hero
    assert "detectVerticalDragGestures(" in hero
    assert "onDragCancel = { dy = 0f }" in hero
    assert "!expanded && dy <= -threshold" in hero
    assert "expanded && dy >= threshold" in hero
    assert "change.consume(); dy += amount" in hero
    assert 'clickable(onClickLabel = if (expanded) "收起推荐" else "展开推荐")' in hero
    assert '.semantics { stateDescription =' in hero
    assert hero.count("Modifier.matchParentSize()") == 2
    assert "if (!expanded)" in hero
    assert "HOME_RECOMMENDATIONS.first()" in hero
    assert "HOME_RECOMMENDATIONS.forEachIndexed" in hero
    assert "onSuggestion(first.prompt)" in hero
    assert "onSuggestion(recommendation.prompt)" in hero
    assert "CHAT_SUGGESTIONS.forEach" not in hero
    assert "textAlign = TextAlign.Center" in hero
    assert 'clickable(onClickLabel = "使用推荐", onClick = onClick)' in hero
    assert "recommendation.title" in hero and "recommendation.description" in hero


def test_suggestion_select_only_fills_existing_composer():
    callback = UI.split("fun chooseHomeSuggestion(text: String)", 1)[1].split("}", 1)[0]
    assert "if (!homeStillCurrent()) return" in callback
    assert "homeExpanded = false" in callback
    assert "input = TextFieldValue(text, selection = TextRange(text.length))" in callback
    assert "inputFocus.requestFocus()" in callback
    assert "sendNow(" not in callback and "streamInto(" not in callback and "Api." not in callback
    suggestions = UI.split("val CHAT_SUGGESTIONS = listOf(", 1)[1].split(")", 1)[0]
    assert suggestions.count('"') == 8
    pill = UI.split("private fun SuggestionPill(", 1)[1].split("/* ---------------- 消息行", 1)[0]
    assert ".heightIn(min = 48.dp)" in pill

def test_upper_recommendations_distinct_from_four_quick_suggestions():
    deck = UI.split("private val HOME_RECOMMENDATIONS = listOf(", 1)[1].split("/* v0.28", 1)[0]
    assert deck.count("HomeRecommendation(") == 3
    for title in ("整理今天的任务", "读一份资料", "继续推进一个项目"):
        assert title in deck
    quick = UI.split("val CHAT_SUGGESTIONS = listOf(", 1)[1].split(")", 1)[0]
    assert all(line.strip().strip(",").strip('"') not in deck
               for line in quick.splitlines() if line.strip().startswith('"'))
