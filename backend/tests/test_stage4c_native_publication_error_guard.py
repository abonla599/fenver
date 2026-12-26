"""Upstream IO publication, canonical error uncertainty and delayed queue generation."""
from pathlib import Path
import pytest

REPO = Path(__file__).resolve().parents[2]
UI = REPO / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
CHAT = (UI / "ChatUi.kt").read_text()
SLOT = (UI / "StreamControlSlot.kt").read_text()
STATE = (UI / "StreamTurnLifecycle.kt").read_text()
MAIN = (REPO / "backend/app/main.py").read_text()
PROJECTION = (UI / "StreamTerminalProjection.kt").read_text()


def assert_guard(chat, slot, state, projection=PROJECTION):
    stream = chat.split("fun streamInto(", 1)[1].split("fun stopNow()", 1)[0]
    run_callback = stream.split("onRun = {", 1)[1].split(").collect", 1)[0]
    assert "runScope.identityCurrent()) actions.observeRun(control, it)" in run_callback
    assert "mine()" not in run_callback and "sameIdentity()" not in run_callback and "hostCurrent()" not in run_callback
    assert "scope.launch { if (actions.current(control) && mine()) setStatus(statusText) }" in stream
    assert "@Volatile\n        var runId" in slot
    assert "@Volatile\n    var active" in slot
    for fn in ("begin(", "release(", "observeRun(owner:"):
        assert "@Synchronized\n    fun " + fn in slot
    assert "active === owner && owner.observeRun(id)" in slot
    assert "@Synchronized\n        fun observeRun(id:" in slot
    start = stream.split("is ChatEvent.Start -> {", 1)[1].split("is ChatEvent.Content", 1)[0]
    assert start.index("actions.observeRun(control, ev.runId)") < start.index("supplementLatch.take(ev.runId, ev.userMessageRef)")
    assert start.index("scope.launch {") < start.index("taskFollowupRepository.deliver(supplement)")
    assert "needHistory = requiresCanonicalHistory(outcome)" in stream
    helper = state.split("internal fun requiresCanonicalHistory(", 1)[1].split("internal data class TurnCompletion", 1)[0]
    assert "outcome == TurnOutcome.HISTORY_REQUIRED || outcome == TurnOutcome.SERVER_ERROR" in helper
    assert stream.index("if (mine()) {", stream.index("needHistory = requiresCanonicalHistory(outcome)")) < stream.index("projectStreamTerminal(outcome, acc.toString(), doneFullText,")
    assert stream.count("transient = row.transient, trace = settledTrace()") == 2
    error = projection.split("TurnOutcome.SERVER_ERROR ->", 1)[1].split("TurnOutcome.SERVER_CANCELLED ->", 1)[0]
    assert "row = transientStreamFailure(partialText, failureReason)" in error
    failure = projection.split("internal fun transientStreamFailure(", 1)[1].split("internal fun projectStreamTerminal(", 1)[0]
    assert "transient = true" in failure
    assert 'TurnOutcome.NOT_STARTED, TurnOutcome.HISTORY_REQUIRED -> StreamTerminalProjection()' in projection
    assert "val retainedBeforeNetwork = needHistory && !sawServerFrame && queuedDispatch != null &&" in stream
    assert "sameIdentity() && relayQueueVm.restoreBeforeNetwork(queuedDispatch)" in stream
    assert "if (retainedBeforeNetwork && mine())" in stream
    unknown = stream.split("if (needHistory && !retainedBeforeNetwork && mine()) {", 1)[1].split("withContext(NonCancellable)", 1)[0]
    assert "metadataRefreshBlocked = true" in unknown and "relayQueue.pause(queueKeyOf(sidAtSend))" in unknown
    assert stream.index("if (!needHistory && mine())") < stream.index("persist(messages, settledScope)")
    assert "verifiedTerminal = !needHistory && suggestionHistoryReady" in stream
    relay = chat.split("fun maybeRelay(", 1)[1].split("// Only the exact finished turn", 1)[0]
    assert relay.index("if (!hostCurrent()) return") < relay.index("val key = queueKeyOf(sidAtSend)")
    assert relay.index("val relayIdentity = Prefs.requestIdentity()") < relay.index("scope.launchRelayHandoff {")
    assert relay.index("scope.launchRelayHandoff {") < relay.index("if (relayIdentity != Prefs.requestIdentity() || !hostCurrent()) return@launchRelayHandoff") < relay.index("val fresh = relayQueue.items(key)")
    handoff = (UI / "RelayDispatchSlot.kt").read_text().split("internal fun CoroutineScope.launchRelayHandoff", 1)[1]
    assert "action: () -> Unit" in handoff
    assert handoff.index("CoroutineStart.UNDISPATCHED") < handoff.index("coroutineContext.ensureActive()") < handoff.index("action()")
    assert relay.index("val fresh = relayQueue.items(key)") < relay.index("relayQueueVm.claim(item, QueueOrigin(relayIdentity, navigation.capture(), key), head = true)")
    before_claim = relay.split("relayQueueVm.claim(", 1)[0]
    assert "delay(" not in before_claim and "yield()" not in before_claim


def test_actual_producer_can_save_assistant_before_done_then_error():
    producer = MAIN.split("def _produce_stream(", 1)[1].split('@app.post("/v1/chat/stream")', 1)[0]
    assert producer.index('run.claim_message_save()') < producer.index("run.append({**se.done_frame(")
    last_error = producer.rindex("except Exception as e:")
    assert producer.index("run.append({**se.done_frame(") < last_error < producer.index("run.append(se.error_frame(", last_error)


def test_io_publication_and_unknown_error_and_relay_generation_are_fail_closed():
    assert_guard(CHAT, SLOT, STATE)
    for old, new in (
        ("if (runScope.identityCurrent()) actions.observeRun(control, it)", "if (sameIdentity()) actions.observeRun(control, it)"),
        ("scope.launch { if (actions.current(control) && mine()) setStatus(statusText) }", "if (mine()) setStatus(statusText)"),
        ("needHistory = requiresCanonicalHistory(outcome)", "needHistory = false"),
        ("needHistory && !sawServerFrame && queuedDispatch != null &&", "needHistory && queuedDispatch != null &&"),
        ("sameIdentity() && relayQueueVm.restoreBeforeNetwork(queuedDispatch)", "relayQueueVm.restoreBeforeNetwork(queuedDispatch)"),
        ("if (retainedBeforeNetwork && mine())", "if (retainedBeforeNetwork)"),
        ("transient = row.transient, trace = settledTrace()", "transient = false, trace = settledTrace()"),
        ("if (!needHistory && mine())", "if (mine())"),
        ("if (relayIdentity != Prefs.requestIdentity() || !hostCurrent()) return@launchRelayHandoff", "if (!hostCurrent()) return@launchRelayHandoff"),
    ):
        assert old in CHAT
        with pytest.raises((AssertionError, ValueError)):
            assert_guard(CHAT.replace(old, new, 1), SLOT, STATE)
    for old, new in (
        ("@Volatile\n        var runId", "var runId"),
        ("@Volatile\n    var active", "var active"),
        ("@Synchronized\n    fun observeRun(owner:", "fun observeRun(owner:"),
        ("active === owner && owner.observeRun(id)", "owner.observeRun(id)"),
    ):
        with pytest.raises(AssertionError):
            assert_guard(CHAT, SLOT.replace(old, new, 1), STATE)
    with pytest.raises(AssertionError):
        assert_guard(CHAT, SLOT, STATE.replace(" || outcome == TurnOutcome.SERVER_ERROR", "", 1))

    with pytest.raises(AssertionError):
        assert_guard(CHAT, SLOT, STATE, PROJECTION.replace("transient = true", "transient = false", 1))
