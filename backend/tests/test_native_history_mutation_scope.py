from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
CHAT = (ROOT / "ui/ChatUi.kt").read_text()
API = (ROOT / "Api.kt").read_text()
SESSION_API = (ROOT / "SessionApi.kt").read_text()
LIFE = (ROOT / "ui/StreamTurnLifecycle.kt").read_text()


def test_manual_history_write_uses_existing_preparation_and_scoped_transport():
    mutation = CHAT.split("suspend fun applyHistoryMutation(", 1)[1].split("/* app.js stop()", 1)[0]
    assert "runScope.renewal?.identity != requestIdentity" in mutation
    assert mutation.index("outgoingPreflight.reserve(turnScope()") < mutation.index("persist(next, runScope)")
    assert mutation.index("persist(next, runScope)") < mutation.index("outgoingPreflight.canPublish", mutation.index("persist(next, runScope)")) < mutation.index("publish()")
    # Editing via destructive PUT-then-ordinary-send is no longer admissible.
    # Manual deletion keeps the exact scoped reservation; v2 uses its own
    # atomic server replacement path and never rewrites/truncates history.
    assert "streamInto(" not in mutation
    v2 = CHAT.split("fun replaceAnswered(", 1)[1].split("suspend fun applyHistoryMutation(", 1)[0]
    assert v2.index("outgoingPreflight.reserve(route") < v2.index("history.consumeReplacement(")
    assert v2.index("history.consumeReplacement(") < v2.index("Api.answerReplacement.prepare(")
    assert v2.index("lockHistoryAfterMutation(ticket)") < v2.index("call.readTerminal")
    assert v2.index("call.readTerminal") < v2.index("Api.getMessageMetadata(sid, fixed)") < v2.index("confirmedAnswerReplacementRows(") < v2.index("messages = rows")
    assert "persist(" not in v2 and "streamInto(" not in v2 and "sendNow(" not in v2
    assert v2.index("outgoingPreflight.abandonPreparation(ticket)") < v2.index("outgoingPreflight.resolveHistory(")
    assert "verifiedSettled = true" in v2 and "confirmed?.let" in v2
    assert "if (attempted && !published && outgoingPreflight.lockHistoryAfterMutation(operation))" in mutation
    assert mutation.index("lockHistoryAfterMutation(operation)") < mutation.index("outgoingPreflight.abandonPreparation(operation)")
    assert "relayQueue.pause(queueKeyOf(operation.scope.sessionId))" in mutation
    assert "persist(next)" not in CHAT
    facade = API.split("internal suspend fun replaceMessages(", 1)[1].split("/* 导出", 1)[0]
    assert "sessionApi.replaceMessages(id, messages, scope)" in facade
    assert "messageRequest = ::messageRequest" in API
    put = SESSION_API.split("suspend fun replaceMessages(", 1)[1].split("/* 导出", 1)[0]
    assert "scope: MessageScope)" in put and 'messageRequest(path, body, "PUT", scope)' in put
    assert 'call(path, "PUT", body)' not in put


def test_explicit_canonical_reload_only_after_mutation_release():
    reopen = CHAT.split("fun openSession(id: String)", 1)[1].split("// 抽屉拉开", 1)[0]
    assert reopen.index("val mayResolveMutationLock = !busy && !preparingSend") < reopen.index("navigation.beginRead(id)")
    assert "Api.getSession(request.sessionId, catalogIdentity)" in reopen
    assert "navigation.load(ticket, repository, ::drawerCurrent)" in reopen
    assert reopen.index("SessionReadOutcome.Applied") < reopen.index("if (mayResolveMutationLock && drawerCurrent()") < reopen.index("outgoingPreflight.resolveHistory")
    assert "outgoingPreflight.historyLocked(turnScope())" in CHAT
    lock = LIFE.split("fun lockHistoryAfterMutation(", 1)[1].split("fun abandonPreparation", 1)[0]
    assert "owned(ticket) ?: return false" in lock
    assert "blockedHistory.add(ticket.scope.sessionId)" in lock
