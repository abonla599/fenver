"""Actual Android CTA transport entry points; mutation checks on stale run/ticket ownership."""
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
CHAT = (ROOT / "ui/ChatUi.kt").read_text()


def assert_contract(chat):
    stream = chat.split("fun streamInto(", 1)[1].split("fun stopNow()", 1)[0]
    assert "streamControls.begin(runScope, checkNotNull(streamJob), sidAtSend, epochAtSend)" in stream
    assert "if (runScope.identityCurrent()) streamControls.observeRun(control, it)" in stream
    assert "if (control.observeApproval(ev.ticketId)) streamApproval = ApprovalState(" in stream
    assert stream.rindex("streamControls.release(control)") < stream.rindex("streamJob = null")
    assert "!control.stopClaimed" in stream
    stop = chat.split("fun stopNow()", 1)[1].split("/* IME", 1)[0]
    assert "val owner = streamControls.active ?: return" in stop
    assert "val stoppingJob = owner.job" in stop
    assert stop.index("!owner.claimStop()") < stop.index("Api.cancelStreamRun(")
    assert "relayQueue.pause(queueKeyOf(owner.sessionId))" in stop
    assert "val rid = owner.runId" in stop
    assert "Api.cancelStreamRun(rid, owner.scope)" in stop
    assert "if (!hostCurrent() || !streamControls.current(owner) || !owner.scope.identityCurrent() || streamJob !== stoppingJob)" in stop
    assert stop.count("if (hostCurrent() && streamControls.current(owner) && owner.scope.identityCurrent() && streamJob === stoppingJob)") == 2
    assert "streamJob?.cancel()" not in stop
    approval = chat.split("val approvalAtRender = streamApproval", 1)[1].split("/*", 1)[0]
    assert "val ownerAtRender = streamControls.active" in approval
    assert "val cur = approvalAtRender ?: return@StreamingBubble" in approval
    assert "val owner = ownerAtRender ?: return@StreamingBubble" in approval
    assert "streamControls.current(owner) && streamJob === owner.job" in approval
    assert "owner.scope.identityCurrent() && hostCurrent()" in approval
    assert "owner.sessionId == sessionId && owner.epoch == sessionEpoch" in approval
    assert "owner.isApproval(cur.ticketId) && streamApproval === rendered" in approval
    assert "if (!stillOwns(cur) || cur.resolved || cur.submitting)" in approval
    assert "decision != \"allow\" && decision != \"reject\"" in approval
    assert "if (!owner.scope.current() || !owner.claimApproval(cur.ticketId))" in approval
    assert approval.index("streamApproval = submitting") < approval.index("scope.launch")
    assert "if (!stillOwns(submitting)) return@launch" in approval
    assert "if (!owner.scope.current() || owner.stopClaimed)" in approval
    assert "Api.confirmApproval(cur.ticketId, decision, owner.scope)" in approval
    assert "if (stillOwns(submitting))" in approval
    assert 'if (confirmed && owner.scope.current()) decision else "unknown"' in approval
    assert "val resolved = state.resolved || state.submitting" in chat
    assert "审批结果未确认，请勿重复提交" in chat
    forced = chat.split("fun sendQueuedNow(confirmation: QueueConfirmation)", 1)[1].split("afterStreamEnd = {", 1)[0]
    assert forced.index("if (streamJob == null || turn == null || !relayQueueVm.reserveInterrupt(item, origin, turn))") < forced.index("relayQueueVm.claim(item, origin, head = false)")


def test_exact_rendered_ticket_and_run_own_one_shot_writes():
    assert_contract(CHAT)
    for before, after in (
        ("streamControls.begin(runScope, checkNotNull(streamJob), sidAtSend, epochAtSend)", "streamControls.begin(runScope, checkNotNull(streamJob), sessionId, sessionEpoch)"),
        ("Api.cancelStreamRun(rid, owner.scope)", "Api.cancelStreamRun(rid)"),
        ("!owner.claimStop()", "false"),
        ("relayQueue.pause(queueKeyOf(owner.sessionId))", "relayQueue.pause(queueKeyOf(sessionId))"),
        ("val cur = approvalAtRender", "val cur = streamApproval"),
        ("owner.isApproval(cur.ticketId) && streamApproval === rendered", "true"),
        ("!owner.scope.current() || !owner.claimApproval(cur.ticketId)", "!owner.scope.current()"),
        ("Api.confirmApproval(cur.ticketId, decision, owner.scope)", "Api.confirmApproval(cur.ticketId, decision)"),
        ('if (confirmed && owner.scope.current()) decision else "unknown"', "decision"),
        ("if (streamJob == null || turn == null || !relayQueueVm.reserveInterrupt(item, origin, turn))", "if (false)"),
    ):
        assert before in CHAT
        with pytest.raises((AssertionError, ValueError)):
            assert_contract(CHAT.replace(before, after, 1))
