"""Native follow-ups: local inference, scoped opt-in, stable completed turn and non-sending compact UI."""
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
UI = (NATIVE / "ui/ChatUi.kt").read_text()
DECK = (NATIVE / "ui/HomeDeckUi.kt").read_text()
API = (NATIVE / "Api.kt").read_text()
SESSION_API = (NATIVE / "SessionApi.kt").read_text()
PREFS = (NATIVE / "Prefs.kt").read_text()
SETTINGS = (NATIVE / "ui/SettingsUi.kt").read_text()


def test_prediction_opt_in_and_scoped_request_contract():
    assert 'sp.getBoolean(followUpModelKey(owner, server), false)' in PREFS
    assert 'currentEntry()?.userId == owner && baseUrl == server' in PREFS
    assert "智能追问建议" in SETTINGS and "可能额外消耗少量模型额度" in SETTINGS
    facade = API.split("internal suspend fun followUpSuggestions(", 1)[1].split("internal suspend fun reactToMessage(", 1)[0]
    assert "sessionApi.followUpSuggestions(sessionId, messageRef, localHour, scope)" in facade
    assert "messageRequest = ::messageRequest" in API
    method = SESSION_API.split("suspend fun followUpSuggestions(", 1)[1].split("suspend fun reactToMessage(", 1)[0]
    assert 'put("session_id", JsonPrimitive(sessionId))' in method
    assert "require(sessionId.isNotBlank() && messageRef.isNotBlank())" in method
    assert 'put("message_ref", JsonPrimitive(messageRef))' in method
    assert 'put("local_hour", JsonPrimitive(localHour.coerceIn(0, 23)))' in method
    assert 'messageRequest("/v1/chat/suggestions", body, "POST", scope)' in method
    assert "callJson" not in method and "clientHistory" not in method
    assert "modelSuggestionsOn && foreground" in UI
    assert "remember(identityId, homeServer) { mutableSetOf<String>() }" in UI
    assert "!predictionAttempted.add(key)" in UI
    assert "if (currentPredictionKey != key || !requestScope.current()" in UI
    assert "!Prefs.followUpModelEnabled(identityId, homeServer)" in UI
    assert 'reply.source == "model" && clean.size >= 2' in UI


def test_followups_only_for_canonical_completed_turn():
    assert "suggestionReady == Triple(sessionId, sessionEpoch, it.localId)" in UI
    assert "completedAssistantForFollowUp(it.role, it.content, it.transient)" in UI
    assert "mine() && normal && suggestionHistoryReady" in UI
    assert "finalAssistant?.messageRef?.takeIf { it.isNotBlank() }" in UI
    assert "if (suggestionModelReady == suggestionReady)" in UI
    assert "suggestionModelReady = suggestionReady" in UI
    gate = UI.split("val showTurnFollowUps =", 1)[1].split("val currentTurnAllowed", 1)[0]
    for predicate in ("!sessionLoading", "!busy", "!streamVisible", "!awaitingReplySync",
                      "!historyWritesBlocked()", "!keyboardUp", "input.text.isEmpty()",
                      "pending.isEmpty()", "replyDraft == null", "!voice.listening",
                      "taskView?.visible != true", "relayQueue.items(queueKeyOf(sessionId)).isEmpty()"):
        assert predicate in gate


def test_local_suggestions_are_contextual_and_compact_taps_only_fill():
    assert "localTurnFollowUps(finalUser.content, finalAssistant.content, finalAssistant.localId)" in UI
    starters = DECK.split("val quickPrompts = remember", 1)[1].split("fun publishBoundary()", 1)[0]
    assert "starterRotation.forScope(deckScope, now.get(java.util.Calendar.DAY_OF_WEEK))" in starters
    assert "val homeStarterRotation = remember(identityId, homeServer) { HomeStarterRotation() }" in UI
    assert "starterRotation = homeStarterRotation" in UI
    for forbidden in ("sessions", "title", "Api.", "localStartFollowUps"):
        assert forbidden not in starters
    prediction = UI.split("val predictionRequestKey", 1)[1].split("val modelTurnPrompts", 1)[0]
    assert "if (showTurnFollowUps) turnPredictionKey else null" in prediction
    assert "showHome" not in prediction and "startPredictionKey" not in UI
    assert "sid, ref, java.util.Calendar" in prediction
    assert "modelTurnPrompts ?: localTurnPrompts" in UI
    choose = UI.split("fun chooseTurnSuggestion(text: String)", 1)[1].split("}", 1)[0]
    for guard in ("!currentTurnAllowed", "homeEpoch != sessionEpoch", "input.text.isNotEmpty()",
                  "messages.lastOrNull()?.localId != finalAssistant?.localId"):
        assert guard in choose
    assert "input = TextFieldValue(text, selection = TextRange(text.length))" in choose
    assert "sendNow(" not in choose and "Api." not in choose
    component = UI.split("internal fun FollowUpSuggestions(", 1)[1].split("/* ---------------- 待发送附件行", 1)[0]
    assert 'if (fromModel) "智能建议" else "本地建议"' in component
    assert "prompts.take(3).forEach" in component
    assert "horizontalScroll(rememberScrollState(), enabled = enabled)" in component
    assert 'Modifier.clickable(onClickLabel = "填入输入框") { onSuggestion(text) }' in component
    assert "heightIn(min = 48.dp)" in component
