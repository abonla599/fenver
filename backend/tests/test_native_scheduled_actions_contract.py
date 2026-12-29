"""Native cards are authenticated, exact-session structured actions, never model text commands."""
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"


def test_automation_origin_and_chat_links_are_explicitly_scoped():
    api = (NATIVE / "Api.kt").read_text(encoding="utf-8")
    model = (NATIVE / "ScheduledActions.kt").read_text(encoding="utf-8")
    chat = (NATIVE / "ui/ChatUi.kt").read_text(encoding="utf-8")
    assert "internal fun scheduledActions(identity: RenewalIdentity) = ScheduledActionRepository(" in api
    assert "write = ::taskWrite," in api
    assert "role == \"assistant\" && !transient && sessionId == session" in model
    assert "assistantMessageId != null && assistantMessageId == messageId" in model
    assert 'ScheduledWire.id(proposal.proposalId) + "/confirm"' in model
    assert 'put("expected_user_id", identity.owner)' in model
    assert 'put("action", action.wire)' in model
    assert 'put("request_id", ScheduledWire.id(requestId))' in model
    assert 'ScheduledCardsForMessage(scheduledCards, card.sid, m.role, m.messageId, m.transient,' in chat
    assert 'val canonical = Api.getSession(targetSid, catalogIdentity)' in chat
    assert 'sameAutomationRoute() && canonical.session_id == targetSid' in chat
    assert 'openSession(targetSid)' in chat


def test_automation_page_is_separate_and_has_no_fabricated_push_or_model_command():
    ui = (NATIVE / "ui/ScheduledActionsUi.kt").read_text(encoding="utf-8")
    settings = (NATIVE / "ui/SettingsUi.kt").read_text(encoding="utf-8")
    assert '"automations" -> ScheduledActionsPage(' in settings
    assert '"schedule" -> SchedulePage(' in settings
    assert "打开相关聊天" in ui and "确认创建" in ui
    assert '不发送系统推送' in ui
    assert 'cards.confirm(proposal, ProposalDecision.Allow)' in ui
    assert 'cards.confirm(proposal, ProposalDecision.Reject)' in ui
    assert 'onOpenUrl(' not in ui and 'openUrl(' not in ui
    assert 'book.settle(command, receipt, current())' in ui
    assert 'scheduledManualTickets.claim(identity, latest)' in ui
    assert 'scheduledManualTickets.complete(identity, latest, req)' in ui
    assert 'row.sameMutationScope(latest)' in ui
    assert 'repository.detail(row, ::writeCurrent)' in ui
    assert '(proposal.automationRevision ?: 0) == 0' in ui
    assert 'expectedRevision = captured.expectedRevision' in ui
    assert 'expectedState = captured.expectedState' in ui


def test_edit_form_uses_real_recurrence_and_no_arbitrary_commands():
    ui = (NATIVE / "ui/ScheduledEditForm.kt").read_text(encoding="utf-8")
    model = (NATIVE / "ScheduledActions.kt").read_text(encoding="utf-8")
    page = (NATIVE / "ui/ScheduledActionsUi.kt").read_text(encoding="utf-8")
    assert "DatePickerDialog(" in ui and "TimePickerDialog(" in ui
    assert "Switch(checked = draft.notify" in ui
    assert "ScheduledRecurrence.Weekdays" in ui and "ScheduledRecurrence.Monthly" in ui
    assert "if (!monitor || draft.recurrence != ScheduledRecurrence.Periodic)" in ui
    assert "if (!monitor && ScheduledRecurrence.Once in supportedRules)" in ui
    assert 'put("expected_revision", command.expectedRevision)' in model
    assert 'put("request_id", ScheduledWire.id(command.requestId))' in model
    assert 'put("notification_enabled", requireNotNull(cfg.notificationEnabled))' in model
    assert 'ScheduledWire.id(command.target.automationId) + "/edit"' in model
    assert "scheduledEditTickets.pending(identity, row)" in page
    assert "manualRunsStarted" in page
    assert "不改变原定时" in page
    assert "不发送系统推送" in ui


def test_manual_proposal_creation_and_foreground_refresh_do_not_replay_writes():
    model = (NATIVE / "ScheduledActions.kt").read_text(encoding="utf-8")
    ui = (NATIVE / "ui/ScheduledActionsUi.kt").read_text(encoding="utf-8")
    manual = (NATIVE / "ui/ManualScheduledPage.kt").read_text(encoding="utf-8")
    activity = (NATIVE / "ui/TaskCenterUi.kt").read_text(encoding="utf-8")
    settings = (NATIVE / "ui/SettingsUi.kt").read_text(encoding="utf-8")
    assert '"/v1/automations/capabilities"' in model
    assert 'exchangeWrite("/v1/automations/proposals", payload, current)' in model
    assert 'result.assistantMessageId == null' in model
    assert 'proposal.assistantMessageId == null &&' in model
    assert 'proposal.assistantMessageId != null)' in model
    assert 'ScheduledWire.createdManualProposal(' in model
    assert 'manualProposalTickets.claim(identity, sessionId, config)' in manual
    assert 'repo.createManualProposal(command, ::writeCurrent)' in manual
    assert 'repo.confirmManual(proposal, sessionId, decision, ::writeCurrent)' in manual
    assert '确认创建' in manual and '待确认，尚未创建' in manual
    assert 'cap.searchSources.forEach' in manual
    assert 'createSessionId = taskSessionId' in settings
    assert '新建定时任务' in ui and 'latestCreateSession == createSessionId' in ui
    assert 'Lifecycle.State.STARTED' in ui and 'rememberScheduledForeground()' in manual
    assert 'scheduledCardPollMs(cards.snapshot)' in ui
    assert 'scheduledPagePollMs(rows, detail, selected != null)' in ui
    assert 'readStale && detail != null' in activity
    assert 'task.row.id in pending || readStale' in activity


def test_confirmation_notice_opens_related_detail_only_from_real_scoped_event():
    chat = (NATIVE / "ui/ChatUi.kt").read_text(encoding="utf-8")
    identity = (NATIVE / "ui/TaskResultIdentity.kt").read_text(encoding="utf-8")
    assert 'event != scopedRef(listOf("automation-confirmed", automation))' in identity
    assert 'row.messageRef != ref || row.messageId != ref' in identity
    assert 'row.role != "assistant" || row.transient || row.content.isBlank()' in identity
    assert 'return ScheduledAutomationTarget(automation, sessionId)' in identity
    assert '!m.isServerEvent && m.messageId in feedbackIds' in chat
    assert '!m.messageRef.isNullOrBlank() && m.createdAtMillis != null' in chat
    assert 'automationScope.confirmedAutomationTarget(m)' in chat
    assert 'automationScope.confirmedAutomationTarget(latest) == confirmedTarget' in chat
    assert 'confirmedTarget.sessionId == sessionId' in chat
    assert 'scheduledTarget = confirmedTarget' in chat
    assert 'openSettingsCenter("automations")' in chat


def test_chat_proposal_buttons_fail_closed_while_read_is_unverified():
    ui = (NATIVE / "ui/ScheduledActionsUi.kt").read_text(encoding="utf-8")
    controller = ui.split("internal class ScheduledChatCards(", 1)[1].split("internal data class ScheduledForeground", 1)[0]
    card = ui.split("internal fun ScheduledCardsForMessage(", 1)[1].split("private enum class ScheduledListTab", 1)[0]
    # Both the controller's click entry and both visible buttons enforce the same guard.
    assert "fun canConfirm(proposal: ScheduledProposal)" in controller
    assert "if (!canConfirm(proposal)) return" in controller.split("fun confirm(", 1)[1].split("scope.launch", 1)[0]
    assert "book.canBegin(proposal, current())" in controller
    assert "book.readCurrent(ticket, current())" in controller.split("catch (_: Exception)", 1)[1].split("} finally", 1)[0]
    assert card.count("enabled = cards.canConfirm(proposal)") == 2
    assert "确认结果待核对" in card


def test_plan_times_use_the_matching_spec_and_leave_run_history_local():
    ui = (NATIVE / "ui/ScheduledActionsUi.kt").read_text(encoding="utf-8")
    assert '首次时间：${spec.planTime(spec.dueAt)}' in ui
    assert 'proposal.nextTime()?.let { Text("下次：$it"' in ui
    assert ui.count("row.spec.planTime(it)") == 2
    assert "run.finishedAt?.let { Text(readableStamp(it)" in ui
