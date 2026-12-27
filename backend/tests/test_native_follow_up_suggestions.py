"""Native follow-ups: local inference, scoped opt-in, stable completed turn and non-sending compact UI."""
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
UI = (NATIVE / "ui/ChatUi.kt").read_text()
COORDINATOR = (NATIVE / "ui/TurnFollowUpCoordinator.kt").read_text()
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
    assert "remember(identityId, Prefs.baseUrl) { TurnFollowUpCoordinator() }" in UI
    assert "private val predictionAttempted = mutableSetOf<String>()" in COORDINATOR
    assert "private val predictionCache = mutableStateMapOf<String, List<String>>()" in COORDINATOR
    assert "followUps.requestPrediction<MessageScope>(key, sid, ref, modelSuggestionsOn," in UI
    assert "captureScope = { Api.messageScope(identityId, homeServer) }" in UI
    prediction = UI.split("LaunchedEffect(predictionRequestKey, identityId, homeServer)", 1)[1].split("val modelTurnPrompts", 1)[0]
    assert prediction.index("val predictionTicket = navigation.capture()") < prediction.index("followUps.requestPrediction<MessageScope>(")
    scope_guard = prediction.split("scopeCurrent = { requestScope ->", 1)[1].split("request = {", 1)[0]
    for guard in ("drawerCurrent()", "navigation.current(predictionTicket, ::identityCurrent)",
                  "predictionTicket.sessionId == sid", "requestScope.renewal?.identity == catalogIdentity",
                  "requestScope.current()", "followUps.modelKey(sid, predictionTicket.epoch,",
                  "followUps.finalAssistant(sid, predictionTicket.epoch, messages)) == key"):
        assert guard in scope_guard
    assert COORDINATOR.index("if (!scopeCurrent(requestScope)) return") < COORDINATOR.index("request(sid, ref, requestScope)")

    assert "currentPredictionKey = { currentPredictionKey }" in UI
    assert "modelEnabledNow = { Prefs.followUpModelEnabled(identityId, homeServer) }" in UI
    assert "!predictionAttempted.add(key)" in COORDINATOR
    assert "if (currentPredictionKey() != key || !scopeCurrent(requestScope) || !modelEnabledNow()) return" in COORDINATOR
    assert 'reply.source == "model" && clean.size >= 2' in COORDINATOR
    assert "safeFollowUpPhrases(reply.suggestions)" in COORDINATOR


def test_followups_only_for_canonical_completed_turn():
    assert "followUps.finalAssistant(sessionId, sessionEpoch, messages)" in UI
    assert "ready.local == Triple(sessionId, sessionEpoch, it.localId)" in COORDINATOR
    assert "completedAssistantForFollowUp(it.role, it.content, it.transient)" in COORDINATOR
    assert "if (mine() && normal && suggestionHistoryReady) {\n                    followUps.recordSettled" in UI
    assert "fun sameIdentity() = requestIdentity == Prefs.requestIdentity() && runScope.identityCurrent() && hostCurrent()" in UI
    assert "fun mine() = navigation.current(navigationAtSend, ::identityCurrent) && sameIdentity()" in UI
    opened = UI.split("fun openSession(id: String)", 1)[1].split("// 抽屉拉开", 1)[0]
    assert opened.index("navigation.load(ticket, repository, ::drawerCurrent)") < opened.index("SessionReadOutcome.Applied -> {") < opened.index("followUps.recordReopened(")
    assert "fun drawerCurrent() = hostCurrent() && catalogIdentity == Prefs.requestIdentity()" in UI
    assert "candidate.messageRef?.takeIf { it.isNotBlank() }" in COORDINATOR
    assert "followUps.modelKey(sessionId, sessionEpoch, finalAssistant)" in UI
    assert "if (ready.model != proof || ready.local != proof ||" in COORDINATOR
    assert "followUps.recordSettled(sidAtSend, epochAtSend, latestCanonical)" in UI
    assert "followUps.recordReopened(id, ticket.epoch, messages.lastOrNull())" in UI
    assert "ready = Ready(local = proof, model = proof)" in COORDINATOR
    assert "ready = ready.copy(local = last?.let" in COORDINATOR
    gate = UI.split("val showTurnFollowUps =", 1)[1].split("val currentTurnAllowed", 1)[0]
    for predicate in ("!sessionLoading", "!busy", "!streamVisible", "!awaitingReplySync",
                      "!historyWritesBlocked()", "!keyboardUp", "input.text.isEmpty()",
                      "!hasDraftAttachments()", "replyDraft == null", "!voice.listening",
                      "taskView?.visible != true", "relayQueue.items(queueKeyOf(sessionId)).isEmpty()"):
        assert predicate in gate


def test_reopened_server_events_cannot_become_ordinary_followup_context():
    # Reopen and conflict recovery pass the literal latest canonical row,
    # including task results and automation notices. The coordinator must
    # enforce ordinary-turn eligibility, not merely assistant role.
    assert "followUps.recordReopened(id, ticket.epoch, messages.lastOrNull())" in UI
    assert "followUps.recordReopened(sid, conflict.epoch, messages.lastOrNull())" in UI
    final = COORDINATOR.split("fun finalAssistant(", 1)[1].split("fun finalUser(", 1)[0]
    user = COORDINATOR.split("fun finalUser(", 1)[1].split("fun modelKey(", 1)[0]
    model = COORDINATOR.split("fun modelKey(", 1)[1].split("/**", 1)[0]
    assert "!it.isServerEvent" in final
    assert "!finalAssistant.isServerEvent" in user
    assert 'it.role == "user" && !it.transient && !it.isServerEvent' in user
    assert "candidate.isServerEvent" in model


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
    assert "followUps.requestPrediction<MessageScope>(key, sid, ref, modelSuggestionsOn," in prediction
    assert "Api.followUpSuggestions(session, messageRef," in prediction
    assert "java.util.Calendar.getInstance().get(java.util.Calendar.HOUR_OF_DAY), requestScope" in prediction
    assert "modelTurnPrompts ?: localTurnPrompts" in UI
    choose = UI.split("fun chooseTurnSuggestion(text: String)", 1)[1].split("}", 1)[0]
    for guard in ("!currentTurnAllowed", "homeEpoch != sessionEpoch", "input.text.isNotEmpty()",
                  "messages.lastOrNull()?.localId != finalAssistant?.localId"):
        assert guard in choose
    assert "input = TextFieldValue(text, selection = TextRange(text.length))" in choose
    assert "sendNow(" not in choose and "Api." not in choose
    component = UI.split("internal fun FollowUpSuggestions(", 1)[1].split("/* ---------------- 待发送附件行", 1)[0]
    assert 'Text(if (fromModel)' not in component
    # Preserve a nonvisual distinction without showing an intrusive heading.
    assert 'stateDescription = if (fromModel)' in component
    assert "prompts.take(3).forEach" in component
    assert "horizontalScroll(rememberScrollState(), enabled = enabled)" in component
    assert 'Modifier.clickable(onClickLabel = "填入输入框") { onSuggestion(text) }' in component
    assert "heightIn(min = 48.dp)" in component
