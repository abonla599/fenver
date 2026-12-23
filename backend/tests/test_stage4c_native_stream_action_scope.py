"""Actual Android CTA transport entry points; exact run/ticket ownership."""
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
CHAT = (ROOT / "ui/ChatUi.kt").read_text()
PRESENTATION = (ROOT / "ui/ConversationPresentation.kt").read_text()
ACTIONS = (ROOT / "ui/StreamExecutionActions.kt").read_text()
SLOT = (ROOT / "ui/StreamControlSlot.kt").read_text()


def assert_contract(chat, actions=ACTIONS, slot=SLOT, presentation=PRESENTATION):
    stream = chat.split("fun streamInto(", 1)[1].split("fun stopNow()", 1)[0]
    assert "actions.begin(runScope, ownJob, sidAtSend, epochAtSend)" in stream
    assert "if (runScope.identityCurrent()) actions.observeRun(control, it)" in stream
    assert "actions.observeApproval(control, ApprovalState(" in stream
    assert stream.rindex("actions.end(control)") < stream.rindex("streamUi.finish()")
    assert "!control.detachRequested && !control.stopClaimed" in stream
    assert "streamJob" not in chat and "stopRequested" not in chat and "var streamApproval" not in chat
    stop = chat.split("fun stopNow()", 1)[1].split("/* IME", 1)[0]
    assert "val owner = actions.active ?: return" in stop
    assert stop.index("!actions.claimStop(owner)") < stop.index("Api.cancelStreamRun(")
    assert "relayQueue.pause(queueKeyOf(owner.sessionId))" in stop
    assert "val rid = owner.runId" in stop
    assert "Api.cancelStreamRun(rid, owner.scope)" in stop
    assert "if (!hostCurrent() || !actions.current(owner) || !owner.scope.identityCurrent())" in stop
    assert stop.count("if (hostCurrent() && owner.scope.identityCurrent())") == 2
    assert stop.count("actions.detach(owner)?.cancel()") == 2
    assert "active === owner && owner.claimDetach()" in slot
    assert "active === owner && owner.claimStop()" in slot
    approval = chat.split("val approvalAtRender = streamApproval", 1)[1].split("/*", 1)[0]
    assert "val ownerAtRender = actions.active" in approval
    assert "val cur = approvalAtRender ?: return@StreamingBubble" in approval
    assert "val owner = ownerAtRender ?: return@StreamingBubble" in approval
    assert "actions.current(owner) && owner.scope.identityCurrent()" in approval
    assert "hostCurrent() && owner.sessionId == sessionId && owner.epoch == sessionEpoch" in approval
    assert "actions.claimApproval(owner, cur, decision," in approval
    assert approval.index("actions.claimApproval(owner, cur, decision,") < approval.index("scope.launch")
    assert "if (!stillHere() || !actions.owns(command)) return@launch" in approval
    assert "if (!owner.scope.current() || owner.stopClaimed)" in approval
    assert "Api.confirmApproval(command.rendered.ticketId, command.decision, owner.scope)" in approval
    assert "actions.completeApproval(command, confirmed && owner.scope.current())" in approval
    assert "owner.isApproval(rendered.ticketId) && approval === rendered" in actions
    assert "!owns(owner, rendered) || rendered.resolved || rendered.submitting" in actions
    assert 'decision != "allow" && decision != "reject"' in actions
    assert "!scopeCurrent || !owner.claimApproval(rendered.ticketId)" in actions
    assert "present(submitting)" in actions
    assert 'if (confirmed) command.decision else "unknown"' in actions
    assert "val resolved = state.resolved || state.submitting" in presentation
    assert "审批结果未确认，请勿重复提交" in presentation
    forced = chat.split("fun sendQueuedNow(confirmation: QueueConfirmation)", 1)[1].split("afterStreamEnd = {", 1)[0]
    assert "val activeRun = actions.active" in forced
    guard = "!canReserveRelayInterrupt(turn, turnScope(),\n                    activeRun.sessionId, activeRun.epoch, activeRun.scope.identityCurrent())"
    reserve = "if (activeRun == null || turn == null || !relayQueueVm.reserveInterrupt(item, origin, turn))"
    assert forced.index(guard) < forced.index(reserve) < forced.index("stopNow()") < forced.index("relayQueueVm.claim(item, origin, head = false)")
    assert "return" in forced[forced.index(guard):forced.index(reserve)]
    terminal = (ROOT / "ui/RelayTerminalCoordinator.kt").read_text()
    assert "runIdentityCurrent && turn.scope == current &&" in terminal
    assert "runSessionId == current.sessionId && runEpoch == current.epoch" in terminal


def test_exact_rendered_ticket_and_run_own_one_shot_writes():
    assert_contract(CHAT)
    for before, after in (
        ("actions.begin(runScope, ownJob, sidAtSend, epochAtSend)", "actions.begin(runScope, ownJob, sessionId, sessionEpoch)"),
        ("Api.cancelStreamRun(rid, owner.scope)", "Api.cancelStreamRun(rid)"),
        ("!actions.claimStop(owner)", "false"),
        ("relayQueue.pause(queueKeyOf(owner.sessionId))", "relayQueue.pause(queueKeyOf(sessionId))"),
        ("val cur = approvalAtRender", "val cur = streamApproval"),
        ("Api.confirmApproval(command.rendered.ticketId, command.decision, owner.scope)", "Api.confirmApproval(command.rendered.ticketId, command.decision)"),
        ("actions.completeApproval(command, confirmed && owner.scope.current())", "actions.completeApproval(command, true)"),
        ("if (activeRun == null || turn == null || !relayQueueVm.reserveInterrupt(item, origin, turn))", "if (false)"),
        ("!canReserveRelayInterrupt(turn, turnScope(),\n                    activeRun.sessionId, activeRun.epoch, activeRun.scope.identityCurrent())", "false"),
    ):
        assert before in CHAT
        with pytest.raises((AssertionError, ValueError)):
            assert_contract(CHAT.replace(before, after, 1))
    for before, after in (
        ("owner.isApproval(rendered.ticketId) && approval === rendered", "true"),
        ("!scopeCurrent || !owner.claimApproval(rendered.ticketId)", "!scopeCurrent"),
        ('if (confirmed) command.decision else "unknown"', "command.decision"),
    ):
        with pytest.raises(AssertionError):
            assert_contract(CHAT, ACTIONS.replace(before, after, 1))
