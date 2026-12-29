package xyz.fenever.assistant.nativeapp.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import java.text.SimpleDateFormat
import java.util.Locale
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import xyz.fenever.assistant.nativeapp.Api
import xyz.fenever.assistant.nativeapp.ApiException
import xyz.fenever.assistant.nativeapp.Prefs
import xyz.fenever.assistant.nativeapp.ProposalDecision
import xyz.fenever.assistant.nativeapp.ProposalState
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import xyz.fenever.assistant.nativeapp.ScheduledAction
import xyz.fenever.assistant.nativeapp.nextTime
import xyz.fenever.assistant.nativeapp.planTime
import xyz.fenever.assistant.nativeapp.ScheduledActionRepository
import xyz.fenever.assistant.nativeapp.ScheduledAutomation
import xyz.fenever.assistant.nativeapp.ScheduledAutomationTarget
import xyz.fenever.assistant.nativeapp.ScheduledCardSnapshot
import xyz.fenever.assistant.nativeapp.ScheduledKind
import xyz.fenever.assistant.nativeapp.ScheduledRecurrence
import xyz.fenever.assistant.nativeapp.ScheduledEditCommand
import xyz.fenever.assistant.nativeapp.ScheduledEditTickets
import xyz.fenever.assistant.nativeapp.ScheduledManualRunTickets
import xyz.fenever.assistant.nativeapp.ScheduledProposal
import xyz.fenever.assistant.nativeapp.ScheduledProposalBook
import xyz.fenever.assistant.nativeapp.ScheduledSpec
import xyz.fenever.assistant.nativeapp.ScheduledWire
import xyz.fenever.assistant.nativeapp.ScheduledState
import xyz.fenever.assistant.nativeapp.scheduledCardPollMs
import xyz.fenever.assistant.nativeapp.scheduledPagePollMs

/** Chat cards are loaded from the dedicated authenticated endpoint, keyed to
 * the canonical assistant message id. No model text, URL, HTML or arbitrary
 * action descriptors reach this controller. */
internal class ScheduledChatCards(
    val sessionId: String,
    private val repository: ScheduledActionRepository,
    private val scope: CoroutineScope,
    private val current: () -> Boolean,
) {
    var snapshot by mutableStateOf(ScheduledCardSnapshot())
        private set
    private val book = ScheduledProposalBook(sessionId) { snapshot = it }
    var manualBusy by mutableStateOf(emptySet<String>())
        private set
    var manualNote by mutableStateOf(emptyMap<String, String>())
        private set
    private var alive = true
    private var reading = false
    private var refreshAgain = false
    var refreshFailed by mutableStateOf(false)
        private set
    fun current() = alive && current.invoke()

    suspend fun refresh() {
        if (!current()) return
        if (reading) { refreshAgain = true; return }
        do {
            refreshAgain = false
            val ticket = book.beginRead(current()) ?: return
            reading = true
            try {
                val rows = repository.proposals(sessionId, ::current)
                if (book.acceptRead(ticket, rows, current())) refreshFailed = false
                else if (book.readCurrent(ticket, current())) refreshFailed = true
            } catch (e: CancellationException) { throw e }
            catch (_: Exception) {
                // Keep only last verified cards for this scope, and make their
                // freshness visible rather than pretending the server is live.
                if (book.readCurrent(ticket, current())) refreshFailed = true
            } finally { reading = false }
        } while (refreshAgain && current())
    }

    fun canConfirm(proposal: ScheduledProposal): Boolean =
        !refreshFailed && book.canBegin(proposal, current())

    fun confirm(proposal: ScheduledProposal, decision: ProposalDecision) {
        if (!canConfirm(proposal)) return
        val command = book.begin(proposal, decision, current()) ?: return
        scope.launch {
            try {
                val receipt = repository.confirm(proposal, decision) { book.owns(command, current()) }
                book.settle(command, receipt, current())
            } catch (e: CancellationException) {
                book.fail(command, current())
                throw e
            }
            catch (_: Exception) { book.fail(command, current()) }
            finally { book.finish(command, current()) }
            // Do not replay a mutation. Read the authoritative result even
            // when the response was lost after a successful server commit.
            refresh()
        }
    }
    fun hasManualRetry(proposal: ScheduledProposal): Boolean =
        proposal.automationId?.let {
            scheduledManualTickets.pending(repository.identity, ScheduledAutomationTarget(it, proposal.sessionId))
        } != null
    fun canRun(proposal: ScheduledProposal): Boolean {
        val id = proposal.automationId ?: return false
        if (proposal.state != ProposalState.Confirmed || proposal.sessionId != sessionId || !current()) return false
        val target = ScheduledAutomationTarget(id, sessionId)
        return scheduledManualTickets.pending(repository.identity, target) != null ||
            (proposal.canRunNow == true && (proposal.automationRevision ?: 0) == 0)
    }
    fun runNow(proposal: ScheduledProposal) {
        val aid = proposal.automationId ?: return
        if (!canRun(proposal) || aid in manualBusy || snapshot.proposals.none { it == proposal }) return
        manualBusy = manualBusy + aid
        manualNote = manualNote - aid
        scope.launch {
            var requestedRow: ScheduledAutomation? = null
            var requestedId: String? = null
            try {
                val row = repository.detail(aid, sessionId, ::current)
                val previous = scheduledManualTickets.pending(repository.identity, row)
                if (previous == null && ((row.revision ?: 0) != 0 ||
                        !ScheduledWire.sameConfiguration(proposal.spec, row.spec))) {
                    if (current()) manualNote = manualNote + (aid to "计划设置已变更，请打开详情核对后运行。")
                    return@launch
                }
                val req = scheduledManualTickets.claim(repository.identity, row)
                if (req == null) {
                    if (current()) manualNote = manualNote + (aid to "当前任务不能立即运行。")
                    return@launch
                }
                requestedRow = row
                requestedId = req
                val captured = requireNotNull(scheduledManualTickets.captured(repository.identity, row, req))
                val updated = repository.transition(row, ScheduledAction.RunNow, req,
                    expectedRevision = captured.expectedRevision, expectedState = captured.expectedState,
                    current = ::current)
                val receipt = requireNotNull(updated.confirmedManualRun)
                if (current()) {
                    scheduledManualTickets.complete(repository.identity, row, req)
                    manualNote = manualNote + (aid to "本次运行：${scheduledRunLabel(receipt.status)}")
                }
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) {
                if (current()) {
                    val row = requestedRow
                    val req = requestedId
                    if (e is ApiException && e.status == 412 && row != null && req != null) {
                        // Server checked receipt first and found no prior run;
                        // a monotonic revision mismatch definitively refused it.
                        scheduledManualTickets.complete(repository.identity, row, req)
                        manualNote = manualNote + (aid to "旧请求未执行，计划已更新，请查看详情。")
                    } else manualNote = manualNote + (aid to "运行未核实，请查看任务详情。")
                }
            } finally {
                if (current()) manualBusy = manualBusy - aid
                refresh()
            }
        }
    }
    fun dispose() { alive = false; book.dispose() }
}

internal data class ScheduledForeground(val started: Boolean, val epoch: Int)

/** Explicit lifecycle epoch also covers STOP -> START coalescing before a frame. */
@Composable
internal fun rememberScheduledForeground(): ScheduledForeground {
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    var state by remember(lifecycle) {
        mutableStateOf(ScheduledForeground(lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED), 0))
    }
    DisposableEffect(lifecycle) {
        val observer = LifecycleEventObserver { _, _ ->
            val started = lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)
            if (started != state.started) state = ScheduledForeground(started, state.epoch + 1)
        }
        lifecycle.addObserver(observer)
        onDispose { lifecycle.removeObserver(observer) }
    }
    return state
}

@Composable
internal fun rememberScheduledChatCards(identity: RenewalIdentity, sessionId: String,
                                        epoch: Int, latestAssistantId: String?, enabled: Boolean,
                                        isCurrent: () -> Boolean): ScheduledChatCards = key(identity, sessionId, epoch) {
    val scope = rememberCoroutineScope()
    val current by rememberUpdatedState(isCurrent)
    val cards = remember(identity, sessionId, epoch) {
        ScheduledChatCards(sessionId, Api.scheduledActions(identity), scope) {
            Prefs.requestIdentity() == identity && current()
        }
    }
    DisposableEffect(cards) { onDispose { cards.dispose() } }
    val foreground = rememberScheduledForeground()
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(cards, latestAssistantId, enabled, foreground) {
        // One foreground poll per conversation, not per bubble or stream token.
        if (foreground.started && enabled && sessionId.isNotBlank() && latestAssistantId != null) {
            cards.refresh()
            while (cards.current() && lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) {
                val interval = scheduledCardPollMs(cards.snapshot) ?: break
                delay(interval)
                if (cards.current() && lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) cards.refresh()
            }
        }
    }
    cards
}

private fun readableStamp(value: String?): String {
    if (value == null) return ""
    return runCatching {
        val source = value.replace(Regex("\\.\\d+(?=Z|[+-]\\d{2}:\\d{2}$)"), "")
        val instant = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssXXX", Locale.US).parse(source)
        SimpleDateFormat("yyyy-MM-dd HH:mm XXX", Locale.getDefault()).format(requireNotNull(instant))
    }.getOrElse { value.replace('T', ' ') }
}

@Composable
internal fun ScheduledSpecSummary(spec: ScheduledSpec, expanded: Boolean) {
    val scheme = MaterialTheme.colorScheme
    Text(spec.kind.label, style = MaterialTheme.typography.labelMedium, color = scheme.primary)
    Text(spec.title, style = MaterialTheme.typography.titleMedium, color = scheme.onSurface)
    if (expanded) Text(spec.text, style = MaterialTheme.typography.bodyMedium, color = scheme.onSurface)
    Text("首次时间：${spec.planTime(spec.dueAt)}", style = MaterialTheme.typography.bodySmall,
        color = scheme.onSurfaceVariant)
    Text("${scheduledRecurrenceLabel(spec)} · 最多 ${spec.maxRuns} 次",
        style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant)
    if (spec.kind == ScheduledKind.SearchMonitor) {
        Text("搜索：${spec.query}\n匹配：${spec.matchText}\n来源：${spec.source}",
            style = MaterialTheme.typography.bodySmall, color = scheme.onSurface)
        if (spec.dailySearchCap != null && spec.globalDailySearchCap != null)
            Text("每日搜索额度：账号 ${spec.dailySearchCap} 次 · 服务端 ${spec.globalDailySearchCap} 次",
                color = scheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
        Text(if (spec.notificationEnabled == false) "间隔至少一小时的两次检查均出现新匹配链接才记为新结果；聊天通知已关闭。搜索结果不等于现实事件已确认。"
            else "间隔至少一小时的两次检查均出现新匹配链接时，在相关聊天中更新。搜索结果不等于现实事件已确认。",
            style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant)
    } else Text(if (spec.notificationEnabled == false) "到期运行并记录结果；聊天通知已关闭。"
        else "到期后在相关聊天中提醒。", style = MaterialTheme.typography.bodySmall,
        color = scheme.onSurfaceVariant)
    Text("需服务端在线运行，不发送系统推送。", style = MaterialTheme.typography.bodySmall,
        color = scheme.onSurfaceVariant)
}

@Composable
internal fun ScheduledCardsForMessage(cards: ScheduledChatCards, sessionId: String,
                                     role: String, messageId: String?, transient: Boolean,
                                     enabled: Boolean, onOpen: (ScheduledAutomationTarget) -> Unit) {
    val visible = cards.snapshot.proposals.filter { it.belongsTo(sessionId, role, messageId, transient) }
    if (!enabled || !cards.current() || visible.isEmpty()) return
    val scheme = MaterialTheme.colorScheme
    Column(Modifier.fillMaxWidth().padding(top = 6.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        for (proposal in visible) key(proposal.proposalId) {
            val pending = proposal.proposalId in cards.snapshot.pending
            FenverCard(Modifier.fillMaxWidth(), color = scheme.surfaceVariant,
                shape = RoundedCornerShape(16.dp), contentPadding = PaddingValues(12.dp)) {
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    ScheduledSpecSummary(proposal.spec, expanded = proposal.state == ProposalState.Pending)
                    if (cards.refreshFailed) Text("状态暂未刷新", style = MaterialTheme.typography.bodySmall,
                        color = scheme.onSurfaceVariant)
                    when (proposal.state) {
                        ProposalState.Pending -> {
                            Text(if (proposal.proposalId in cards.snapshot.awaitingVerification)
                                "确认结果待核对" else "待确认，尚未创建",
                                style = MaterialTheme.typography.labelMedium, color = scheme.onSurfaceVariant)
                            cards.snapshot.errors[proposal.proposalId]?.let {
                                Text(it, color = scheme.error, style = MaterialTheme.typography.bodySmall)
                            }
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                FenverButton("拒绝", { cards.confirm(proposal, ProposalDecision.Reject) },
                                    FenverButtonKind.Ghost, enabled = cards.canConfirm(proposal), modifier = Modifier.weight(1f))
                                FenverButton(if (pending) "确认中…" else "确认创建",
                                    { cards.confirm(proposal, ProposalDecision.Allow) }, enabled = cards.canConfirm(proposal),
                                    modifier = Modifier.weight(1f))
                            }
                        }
                        ProposalState.Confirmed -> {
                            Text(proposal.automationState?.label ?: "已创建", color = scheme.primary,
                                style = MaterialTheme.typography.labelLarge)
                            val id = proposal.automationId
                            if (id != null) {
                                Text("原确认方案，最新设置见任务详情。", style = MaterialTheme.typography.bodySmall,
                                    color = scheme.onSurfaceVariant)
                                proposal.nextTime()?.let { Text("下次：$it",
                                    style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant) }
                                cards.manualNote[id]?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
                                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                    FenverButton("查看定时任务",
                                        { if (cards.current()) onOpen(ScheduledAutomationTarget(id, proposal.sessionId)) },
                                        FenverButtonKind.Secondary, modifier = Modifier.weight(1f))
                                    if (cards.canRun(proposal)) FenverButton(
                                        if (id in cards.manualBusy) "运行中…" else if (cards.hasManualRetry(proposal))
                                            "重试上次运行" else "立即运行",
                                        { cards.runNow(proposal) }, FenverButtonKind.Ghost,
                                        enabled = id !in cards.manualBusy, modifier = Modifier.weight(1f))
                                }
                            }
                        }
                        ProposalState.Rejected -> Text("已拒绝", color = scheme.onSurfaceVariant)
                        ProposalState.Expired -> Text("确认已过期", color = scheme.onSurfaceVariant)
                    }
                }
            }
        }
    }
}

private enum class ScheduledListTab(val title: String) {
    Active("已开启"), Paused("已暂停"), Completed("已完成"), Other("未完成");
    fun contains(state: ScheduledState) = when (this) {
        Active -> state == ScheduledState.Active
        Paused -> state == ScheduledState.Paused
        Completed -> state == ScheduledState.Completed
        Other -> state == ScheduledState.Failed || state == ScheduledState.Cancelled
    }
}
private val scheduledManualTickets = ScheduledManualRunTickets()
private val scheduledEditTickets = ScheduledEditTickets()

private class AutomationPageHost {
    var active = true
    var epoch = 0L
    fun begin() = ++epoch
    fun current(value: Long) = active && value == epoch
    fun dispose() { active = false; ++epoch }
}

@Composable
internal fun ScheduledActionsPage(identity: RenewalIdentity, initial: ScheduledAutomationTarget? = null,
                                  onScrollTop: () -> Unit = {}, hostCurrent: () -> Boolean,
                                  onRequireAuth: (String) -> Unit,
                                  onOpenRelatedChat: ((String) -> Unit)?,
                                  createSessionId: String? = null) {
    key(identity, initial) {
        val latestCurrent by rememberUpdatedState(hostCurrent)
        val latestCreateSession by rememberUpdatedState(createSessionId)
        val lifecycle = LocalLifecycleOwner.current.lifecycle
        val foreground = rememberScheduledForeground()
        val scope = rememberCoroutineScope()
        val repository = remember(identity) { Api.scheduledActions(identity) }
        val host = remember { AutomationPageHost() }
        val scheme = MaterialTheme.colorScheme
        var rows by remember { mutableStateOf<List<ScheduledAutomation>?>(null) }
        var selected by remember { mutableStateOf(initial) }
        var detail by remember { mutableStateOf<ScheduledAutomation?>(null) }
        var tab by remember { mutableStateOf(ScheduledListTab.Active) }
        var search by remember { mutableStateOf("") }
        var loading by remember { mutableStateOf(false) }
        var readTicket by remember { mutableStateOf<Long?>(null) }
        var staleNotice by remember { mutableStateOf(false) }
        var busy by remember { mutableStateOf(false) }
        var manualOpen by remember { mutableStateOf(false) }
        var manualSessionId by remember { mutableStateOf<String?>(null) }
        var error by remember { mutableStateOf("") }
        var askCancel by remember { mutableStateOf<ScheduledAutomation?>(null) }
        var editing by remember { mutableStateOf(false) }
        // Lost responses must not result in a second run. Keep the explicit
        // manual id until the server returns its receipt or the user leaves.
        fun current() = host.active && latestCurrent() && Prefs.requestIdentity() == identity
        LaunchedEffect(createSessionId) {
            if (manualOpen && createSessionId != manualSessionId) {
                manualOpen = false
                manualSessionId = null
            }
        }
        DisposableEffect(host) { onDispose { host.dispose() } }
        fun report(e: Exception) {
            if (!current()) return
            if (e is ApiException && e.status == 401) {
                onRequireAuth("login")
            } else error = when {
                e is ApiException && e.status in setOf(404, 405) -> "任务不存在或当前服务端尚不支持定时任务。"
                e is ApiException && e.status in setOf(409, 412) -> "任务设置或状态已变化，请刷新后核对。"
                e is ApiException && e.status == 429 -> "当前运行受限，未确认新的运行。"
                else -> "没有收到有效结果，请刷新后核对。"
            }
        }
        suspend fun readState(silent: Boolean = false) {
            if (!current() || busy || editing || manualOpen || askCancel != null ||
                (readTicket != null && silent) ||
                !lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) return
            val target = selected
            val ticket = host.begin()
            readTicket = ticket
            fun readCurrent() = current() && host.current(ticket) && target == selected &&
                !manualOpen && !editing && askCancel == null &&
                lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)
            if (!silent) { loading = true; error = "" }
            try {
                val result = if (target == null) repository.list(::readCurrent) else null
                val row = if (target != null) repository.detail(target.automationId, target.sessionId, ::readCurrent) else null
                if (!readCurrent()) return
                if (staleNotice && silent) error = ""
                staleNotice = false
                if (result != null) rows = result
                if (row != null) {
                    // Preserve a real local manual-run receipt across detail polls.
                    detail = row.copy(confirmedManualRun = detail?.takeIf { it.automationId == row.automationId }
                        ?.confirmedManualRun)
                }
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) {
                if (readCurrent()) {
                    staleNotice = true
                    if (e is ApiException && e.status in setOf(404, 405)) {
                        if (target != null) detail = null else rows = null
                    }
                    if (!silent || (e is ApiException && e.status == 401)) report(e)
                }
            } finally {
                if (readTicket == ticket) { readTicket = null; loading = false }
            }
        }
        fun reload() { scope.launch { readState() } }
        LaunchedEffect(selected, manualOpen, foreground) {
            if (!manualOpen && foreground.started) {
                readState()
                while (current() && !manualOpen && lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) {
                    val interval = scheduledPagePollMs(rows, detail, selected != null) ?: break
                    delay(interval)
                    readState(silent = true)
                }
            }
        }
        fun closeDetail() {
            if (busy) return
            askCancel = null
            editing = false
            selected = null
            detail = null
            error = ""
            staleNotice = false
            onScrollTop()
        }
        BackHandler(enabled = selected != null && !busy) { if (editing) editing = false else closeDetail() }
        fun mutate(row: ScheduledAutomation, action: ScheduledAction) {
            val target = selected
            if (!current() || busy || loading || detail !== row || target != ScheduledAutomationTarget(
                    row.automationId, row.sessionId)) return
            val manualReplay = action == ScheduledAction.RunNow && scheduledManualTickets.pending(identity, row) != null
            if (!manualReplay && !row.permits(action)) return
            val ticket = host.begin()
            fun writeCurrent() = current() && host.current(ticket) && selected == target
            busy = true
            error = ""
            scope.launch {
                var requestedRow: ScheduledAutomation? = null
                var runRequest: String? = null
                try {
                    val latest = repository.detail(row, ::writeCurrent)
                    if (!writeCurrent()) return@launch
                    detail = latest
                    staleNotice = false
                    if (!manualReplay && (!row.sameMutationScope(latest) || !latest.permits(action))) {
                        error = "任务设置或状态已经变更，请核对新详情后操作。"
                        return@launch
                    }
                    val captured = if (action == ScheduledAction.RunNow) {
                        val req = scheduledManualTickets.claim(identity, latest)
                        if (req == null) {
                            error = "当前运行不可用，请核对计划或上次请求。"
                            return@launch
                        }
                        requestedRow = latest
                        runRequest = req
                        requireNotNull(scheduledManualTickets.captured(identity, latest, req))
                    } else null
                    val updated = if (captured == null) repository.transition(latest, action, current = ::writeCurrent)
                        else repository.transition(latest, action, captured.requestId,
                            expectedRevision = captured.expectedRevision, expectedState = captured.expectedState,
                            current = ::writeCurrent)
                    if (!writeCurrent()) return@launch
                    val req = runRequest
                    if (req != null) scheduledManualTickets.complete(identity, latest, req)
                    detail = updated
                } catch (e: CancellationException) { throw e }
                catch (e: Exception) {
                    if (writeCurrent()) {
                        val req = runRequest
                        val used = requestedRow
                        if (e is ApiException && e.status == 412 && req != null && used != null) {
                            scheduledManualTickets.complete(identity, used, req)
                            error = "计划设置已变更，旧的立即运行请求未执行。"
                        } else report(e)
                    }
                } finally { if (writeCurrent()) busy = false }
            }
        }

        fun submitEdit(row: ScheduledAutomation, command: ScheduledEditCommand) {
            if (!current() || busy || loading || detail !== row || selected != command.target ||
                scheduledEditTickets.pending(identity, row) !== command) return
            val ticket = host.begin()
            fun editCurrent() = current() && host.current(ticket) && selected == command.target
            busy = true; error = ""
            scope.launch {
                try {
                    val updated = repository.edit(command, ::editCurrent)
                    if (!editCurrent()) return@launch
                    scheduledEditTickets.complete(command)
                    detail = updated
                    editing = false
                } catch (e: CancellationException) { throw e }
                catch (e: Exception) {
                    if (editCurrent()) {
                        // An explicit server refusal is safe to re-edit. A lost
                        // response keeps the immutable command for a same-id retry.
                        if (e is ApiException && e.status in setOf(400, 404, 409, 422, 429))
                            scheduledEditTickets.complete(command)
                        editing = false
                        report(e)
                    }
                } finally { if (editCurrent()) busy = false }
            }
        }
        if (manualOpen && createSessionId != null && createSessionId == manualSessionId) {
            ManualScheduledPage(identity, createSessionId,
                hostCurrent = { current() && manualOpen && latestCreateSession == createSessionId },
                onRequireAuth = onRequireAuth,
                onClose = { manualOpen = false; manualSessionId = null; onScrollTop() },
                onCreated = { target ->
                    if (current() && manualOpen && latestCreateSession == createSessionId &&
                        target.sessionId == createSessionId) {
                        manualOpen = false
                        manualSessionId = null
                        selected = target
                        detail = null
                        staleNotice = false
                        tab = ScheduledListTab.Active
                        onScrollTop()
                    }
                })
        } else Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            if (selected != null) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    FenverButton(if (editing) "返回详情" else "返回列表", { if (editing) editing = false else closeDetail() }, FenverButtonKind.Ghost, enabled = !busy,
                        modifier = Modifier.width(100.dp))
                    Spacer(Modifier.weight(1f))
                    FenverButton("刷新", ::reload, FenverButtonKind.Ghost, enabled = !busy && !loading && !editing,
                        modifier = Modifier.width(76.dp))
                }
                if (loading && detail == null) Text("读取中…", color = scheme.onSurfaceVariant)
                if (error.isNotBlank()) Text(error, color = scheme.error)
                if (staleNotice && detail != null) Text("状态暂未刷新，显示上次核实结果。", color = scheme.onSurfaceVariant,
                    style = MaterialTheme.typography.bodySmall)
                val row = detail
                if (row != null) key(row.automationId) {
                    if (editing) {
                        ScheduledEditForm(row, busy, { current() && detail === row && editing && !busy },
                            onSave = { config ->
                                val command = scheduledEditTickets.claim(identity, row, config)
                                if (command == null) error = "请核对现有编辑结果后再保存。"
                                else submitEdit(row, command)
                            }, onCancel = { editing = false })
                    } else FenverCard(Modifier.fillMaxWidth(), color = scheme.surfaceVariant,
                        contentPadding = PaddingValues(14.dp)) {
                        Column(verticalArrangement = Arrangement.spacedBy(7.dp)) {
                            ScheduledSpecSummary(row.spec, expanded = true)
                            Text(row.state.label, color = scheme.primary)
                            Text("定时已开始 ${row.runsStarted} / ${row.spec.maxRuns} 次", color = scheme.onSurfaceVariant)
                            row.manualRunsStarted?.let {
                                val budget = row.maxManualRuns?.let { cap -> " / $cap" }.orEmpty()
                                Text("立即运行 ${it}$budget 次 · 不改变原定时",
                                    color = scheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
                            }
                            row.schedulerPollSeconds?.let { Text("服务端约每 ${it} 秒检查一次到期任务",
                                color = scheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall) }
                            val pendingEdit = scheduledEditTickets.pending(identity, row)
                            if (pendingEdit != null) FenverButton("核对上次保存",
                                { submitEdit(row, pendingEdit) }, FenverButtonKind.Secondary,
                                enabled = !busy && !loading, modifier = Modifier.fillMaxWidth())
                            else if (row.revision != null && row.revision in 0..29 && row.spec.notificationEnabled != null &&
                                row.lastRun?.status != "running" && row.state in setOf(ScheduledState.Active,ScheduledState.Paused) &&
                                ScheduleDatesAvailable(row.spec))
                                FenverButton("编辑计划", { editing = true }, FenverButtonKind.Secondary,
                                    enabled = !busy && !loading, modifier = Modifier.fillMaxWidth())
                            row.nextRunAt?.let { Text("下次：${row.spec.planTime(it)}", color = scheme.onSurfaceVariant) }
                            Text(when (row.confirmationDelivery.status) {
                                "published" -> "创建确认已回到相关聊天"
                                "pending" -> "创建确认等待写入聊天"
                                else -> "创建确认暂未回到聊天"
                            }, color = scheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
                            row.confirmedManualRun?.let { receipt ->
                                Text("本次请求：${scheduledRunLabel(receipt.status)}", color = scheme.onSurface)
                            }
                            row.lastRun?.let { run ->
                                val runLabel = when (run.manual) {
                                    true -> "最近手动运行"
                                    false -> "最近定时运行"
                                    null -> "最近一次"
                                }
                                Text("$runLabel：${scheduledRunLabel(run.status)}", color = scheme.onSurface)
                                run.finishedAt?.let { Text(readableStamp(it), color = scheme.onSurfaceVariant) }
                                run.reason?.takeIf { it.isNotBlank() }?.let {
                                    Text(scheduledReasonLabel(it), color = scheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
                                }
                                val deliveryLabel = if (run.notified) "结果已回到相关聊天"
                                    else scheduledRunDeliveryLabel(run.notificationStatus)
                                if (deliveryLabel != null) Text(deliveryLabel, color = scheme.onSurfaceVariant)
                            }
                            if (onOpenRelatedChat != null) FenverButton("打开相关聊天", {
                                if (current() && detail === row && !busy && !loading) onOpenRelatedChat(row.sessionId)
                            }, FenverButtonKind.Secondary, enabled = !busy && !loading,
                                modifier = Modifier.fillMaxWidth())
                            val manualPending = scheduledManualTickets.pending(identity, row) != null
                            if (row.permits(ScheduledAction.RunNow) || manualPending)
                                FenverButton(if (manualPending) "重试上次运行" else "立即运行",
                                { mutate(row, ScheduledAction.RunNow) }, enabled = !busy && !loading,
                                modifier = Modifier.fillMaxWidth())
                            if (row.permits(ScheduledAction.Pause)) FenverButton("暂停",
                                { mutate(row, ScheduledAction.Pause) }, FenverButtonKind.Secondary,
                                enabled = !busy && !loading, modifier = Modifier.fillMaxWidth())
                            if (row.permits(ScheduledAction.Resume)) FenverButton("恢复",
                                { mutate(row, ScheduledAction.Resume) }, FenverButtonKind.Secondary,
                                enabled = !busy && !loading, modifier = Modifier.fillMaxWidth())
                            if (row.permits(ScheduledAction.Cancel)) FenverButton("取消任务",
                                { askCancel = row }, FenverButtonKind.Ghost,
                                enabled = !busy && !loading, modifier = Modifier.fillMaxWidth())
                        }
                    }
                }
            } else {
                Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    ScheduledListTab.entries.filter { it != ScheduledListTab.Other ||
                        rows.orEmpty().any { row -> it.contains(row.state) } || tab == it }.forEach { item ->
                        val count = rows?.count { item.contains(it.state) }
                        FenverButton(if (count == null) item.title else "${item.title} $count", { tab = item },
                            if (tab == item) FenverButtonKind.Secondary else FenverButtonKind.Ghost,
                            modifier = Modifier.width(92.dp))
                    }
                }
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    FenverTextField(search, { search = it.take(160) }, "搜索任务", modifier = Modifier.weight(1f))
                    FenverButton("刷新", ::reload, FenverButtonKind.Ghost, enabled = !loading,
                        modifier = Modifier.width(76.dp))
                    IconButton(onClick = {
                        if (current() && !loading && createSessionId != null &&
                            latestCreateSession == createSessionId) {
                            manualSessionId = createSessionId
                            manualOpen = true; onScrollTop()
                        }
                    }, enabled = current() && !loading && createSessionId != null,
                        modifier = Modifier.size(48.dp).semantics { contentDescription = "新建定时任务" }) {
                        FenverIcon(FenverIcon.Plus, if (createSessionId != null) scheme.primary else scheme.onSurfaceVariant)
                    }
                }
                if (createSessionId == null) Text("打开聊天后可新建与该聊天关联的定时任务。",
                    color = scheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
                if (error.isNotBlank()) Text(error, color = scheme.error)
                if (staleNotice && rows != null) Text("状态暂未刷新，显示上次核实结果。", color = scheme.onSurfaceVariant,
                    style = MaterialTheme.typography.bodySmall)
                if (rows == null && loading) Text("读取中…", color = scheme.onSurfaceVariant)
                val results = rows?.filter { row -> tab.contains(row.state) &&
                    (search.isBlank() || listOf(row.spec.title, row.spec.text, row.spec.query.orEmpty(), row.spec.matchText.orEmpty()).any {
                        it.contains(search.trim(), ignoreCase = true)
                    })
                }
                if (results?.isEmpty() == true && !loading)
                    Text("这里没有任务。可以在聊天中提出提醒或监控需求。", color = scheme.onSurfaceVariant)
                for (row in results.orEmpty()) key(row.automationId) {
                    Row(Modifier.fillMaxWidth().heightIn(min = 64.dp)
                        .clip(RoundedCornerShape(12.dp)).clickable(enabled = current() && !loading) {
                            if (current() && !loading && rows?.any { it == row } == true) {
                                selected = ScheduledAutomationTarget(row.automationId, row.sessionId)
                                detail = null
                                onScrollTop()
                            }
                        }.padding(8.dp), verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        Box(Modifier.size(36.dp).background(scheme.surfaceVariant, RoundedCornerShape(10.dp)),
                            contentAlignment = Alignment.Center) {
                            FenverIcon(if (row.spec.kind == ScheduledKind.Reminder) FenverIcon.Reminder
                                else FenverIcon.Schedule, scheme.primary)
                        }
                        Column(Modifier.weight(1f)) {
                            Text(row.spec.title, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            val next = row.nextRunAt?.let { " · ${row.spec.planTime(it)}" }.orEmpty()
                            Text(row.state.label + next, maxLines = 2, overflow = TextOverflow.Ellipsis,
                                style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant)
                        }
                        FenverIcon(FenverIcon.ChevronRight, scheme.onSurfaceVariant)
                    }
                }
            }
        }
        askCancel?.let { row ->
            AlertDialog(onDismissRequest = { askCancel = null },
                title = { Text("取消定时任务？") },
                text = { Text("不会删除历史聊天结果；已完成的操作不会自动撤销。") },
                confirmButton = { FenverButton("取消任务", { askCancel = null; mutate(row, ScheduledAction.Cancel) },
                    enabled = !busy && !loading, modifier = Modifier.width(112.dp)) },
                dismissButton = { FenverButton("返回", { askCancel = null }, FenverButtonKind.Ghost,
                    modifier = Modifier.width(76.dp)) })
        }
    }
}

private fun scheduledRunLabel(status: String) = when (status) {
    "running" -> "运行中"
    "completed", "success", "succeeded" -> "已完成"
    "notified" -> "已通知"
    "failed" -> "失败"
    "baseline" -> "已建立基线"
    "no_match", "unchanged" -> "没有新匹配"
    "interrupted" -> "已中断"
    "discarded" -> "已放弃本次结果"
    else -> "状态待核对"
}

private fun scheduledReasonLabel(reason: String) = when (reason) {
    "baseline_recorded" -> "已建立搜索基线"
    "new_result_verified" -> "连续两次发现新匹配的搜索结果"
    "no_verified_change" -> "尚未两次确认新匹配"
    "search_unverified" -> "搜索结果未能核实"
    "owner_or_session_unavailable" -> "相关账号或聊天不可用"
    "user_state_changed" -> "任务状态已变化"
    else -> "暂无更多可核实的说明"
}


internal fun scheduledRecurrenceLabel(spec: ScheduledSpec): String = when (spec.recurrence) {
    ScheduledRecurrence.Once -> "从不重复"
    ScheduledRecurrence.Periodic -> when (spec.intervalMinutes) {
        60 -> "每小时一次"
        else -> "每 ${spec.intervalMinutes} 分钟"
    }
    ScheduledRecurrence.Daily -> "每天"
    ScheduledRecurrence.Weekdays -> "周一至周五"
    ScheduledRecurrence.Weekly -> "每周"
    ScheduledRecurrence.Monthly -> "按月"
}

private fun ScheduleDatesAvailable(spec: ScheduledSpec) =
    xyz.fenever.assistant.nativeapp.ScheduleDates.calendar(spec.dueAt, spec.timezone) != null


private fun scheduledRunDeliveryLabel(status: String?): String? = when (status) {
    null -> null
    "disabled" -> "聊天通知已关闭"
    "suppressed_by_user" -> "通知已按暂停或取消操作抑制"
    "session_missing", "owner_unavailable" -> "相关账号或聊天不可用，结果未写回"
    "conflict", "capacity" -> "结果暂未写回聊天"
    "pending" -> "结果等待写回聊天"
    else -> "通知状态待核对"
}
