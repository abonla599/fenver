"""Actual ChatUi terminal gate: missing terminal does not authorize replay or PUT."""
from pathlib import Path
import pytest

UI = (Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui/ChatUi.kt").read_text()


PROJECTION = (Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui/StreamTerminalProjection.kt").read_text()


RELAY_TERMINAL = (Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui/RelayTerminalCoordinator.kt").read_text()


def assert_terminal_gate(chat, projection=PROJECTION, relay_terminal=RELAY_TERMINAL):
    stream = chat.split("fun streamInto(", 1)[1].split("/* app.js stop()", 1)[0]
    assert 'var doneStatus: String? = null' in stream
    assert "doneStatus = ev.status" in stream
    assert "is ChatEvent.Cancelled -> { sawCancelled = true }" in stream
    assert "is ChatEvent.CannotResume -> { sawCannotResume = true }" in stream
    assert "classifyStreamTerminal(doneStatus, sawCancelled, sawCannotResume, failed)" in stream
    assert "needHistory = requiresCanonicalHistory(outcome)" in stream
    cancelled = stream.split("catch (e: StreamNeedHistoryException)", 1)[0].rsplit("catch (e: CancellationException)", 1)[1]
    assert "needHistory = true" in cancelled
    assert "stopped = true" not in cancelled and "已停止生成" not in cancelled
    assert "val retainedBeforeNetwork = needHistory && !sawServerFrame && queuedDispatch != null &&" in stream
    assert "sameIdentity() && relayQueueVm.restoreBeforeNetwork(queuedDispatch)" in stream
    assert "if (retainedBeforeNetwork && mine())" in stream
    unknown = stream.split("if (needHistory && !retainedBeforeNetwork && mine()) {", 1)[1].split("withContext(NonCancellable)", 1)[0]
    assert "metadataRefreshBlocked = true" in unknown and "relayQueue.pause(queueKeyOf(sidAtSend))" in unknown
    assert "pullFromHistory(" not in stream and "lastAssistant" not in stream
    assert stream.index("if (!needHistory && mine())") < stream.index("persist(messages, settledScope)")
    assert "normal = suggestionHistoryReady && thisTurnInHistory && !failed && !stopped && !needHistory" in stream
    assert "val latestCanonical = messages.lastOrNull { !it.transient && !it.isServerEvent }" in stream
    assert "val thisTurnInHistory = canonicalHistoryMatchesThisTurn(doneId,\n                    latestCanonical?.role, latestCanonical?.messageId)" in stream
    proof = projection.split("internal fun canonicalHistoryMatchesThisTurn(", 1)[1]
    assert '!doneId.isNullOrBlank() && latestRole == "assistant" && latestId == doneId' in proof
    assert "verifiedTerminal = !needHistory && suggestionHistoryReady && thisTurnInHistory && !historyWritesBlocked()" in stream
    assert stream.index("withContext(NonCancellable)") < stream.index("outgoingPreflight.releaseAfterLegacyReconciliation(operation)") < stream.index("afterStreamEnd(sidAtSend")
    assert stream.count("outgoingPreflight.releaseAfterLegacyReconciliation(operation)") == 1
    forced = chat.split("afterStreamEnd = {", 1)[1].split("/* ---------------- 按住说话", 1)[0]
    assert "resolveRelayTerminal(sid, epoch, verifiedTerminal, operation," in forced
    assert "navigationCurrent = { origin -> navigation.current(origin.ticket, ::identityCurrent) }" in forced
    assert "historyWritesBlocked = ::historyWritesBlocked" in forced
    assert "navigationCurrent(origin) && !historyWritesBlocked() && verifiedTerminal" in relay_terminal
    assert "relayQueue.retain(origin.key, claim.item)" in relay_terminal
    assert "is RelayTerminalAction.Send -> sendNow(result.claim.item.text, reply = null, queuedDispatch = result.claim)" in forced
    stop = chat.split("fun stopNow()", 1)[1].split("/* IME", 1)[0]
    assert "val owner = actions.active ?: return" in stop
    assert "actions.detach(owner)?.cancel()" in stop
    assert stop.index("Api.cancelStreamRun(rid, owner.scope)") < stop.index("actions.detach(owner)?.cancel()")
    assert stop.count("if (hostCurrent() && owner.scope.identityCurrent())") == 2
    assert "actions.detach(owner)?.cancel()" in stop and "streamJob?.cancel()" not in stop


def test_unknown_has_no_write_relay_or_false_stop_claim():
    assert_terminal_gate(UI)
    for before, after in (
        ('var doneStatus: String? = null', 'var doneStatus = ""'),
        ("needHistory = requiresCanonicalHistory(outcome)", "needHistory = false"),
        ("needHistory && !sawServerFrame && queuedDispatch != null &&", "needHistory && queuedDispatch != null &&"),
        ("sameIdentity() && relayQueueVm.restoreBeforeNetwork(queuedDispatch)", "relayQueueVm.restoreBeforeNetwork(queuedDispatch)"),
        ("if (retainedBeforeNetwork && mine())", "if (retainedBeforeNetwork)"),
        ("if (!needHistory && mine())", "if (mine())"),
        ("metadataRefreshBlocked = true", "metadataRefreshBlocked = false"),
        ("verifiedTerminal = !needHistory && suggestionHistoryReady && thisTurnInHistory && !historyWritesBlocked()", "verifiedTerminal = true"),
        ("val latestCanonical = messages.lastOrNull { !it.transient && !it.isServerEvent }", "val latestCanonical = messages.lastOrNull()"),
        ("canonicalHistoryMatchesThisTurn(doneId,", "canonicalHistoryMatchesThisTurn(null,"),
        ("historyWritesBlocked = ::historyWritesBlocked", "historyWritesBlocked = { false }"),
        ("if (hostCurrent() && owner.scope.identityCurrent())", "if (true)"),
    ):
        assert before in UI
        # Target actual terminal gate, not an earlier unrelated metadata lock.
        candidate = UI.replace(before, after, 1)
        if before == "metadataRefreshBlocked = true":
            candidate = UI.replace("if (needHistory && !retainedBeforeNetwork && mine()) {\n                metadataRefreshBlocked = true", "if (needHistory && !retainedBeforeNetwork && mine()) {\n                metadataRefreshBlocked = false", 1)
        with pytest.raises((AssertionError, ValueError)):
            assert_terminal_gate(candidate)

    for before, after in (
        ('!doneId.isNullOrBlank() && latestRole', 'latestRole'),
        ('latestRole == "assistant" && ', ''),
        ('latestId == doneId', 'true'),
    ):
        assert before in PROJECTION
        with pytest.raises(AssertionError):
            assert_terminal_gate(UI, PROJECTION.replace(before, after, 1))

    for before, after in (
        ("!historyWritesBlocked() && verifiedTerminal", "!historyWritesBlocked()"),
        ("navigationCurrent(origin) && !historyWritesBlocked()", "!historyWritesBlocked()"),
        ("relayQueue.retain(origin.key, claim.item)", "Unit"),
    ):
        assert before in RELAY_TERMINAL
        with pytest.raises(AssertionError):
            assert_terminal_gate(UI, relay_terminal=RELAY_TERMINAL.replace(before, after))
