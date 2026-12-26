package xyz.fenever.assistant.nativeapp.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import java.util.TimeZone
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import xyz.fenever.assistant.nativeapp.Api
import xyz.fenever.assistant.nativeapp.ApiException
import xyz.fenever.assistant.nativeapp.ManualScheduledProposalCommand
import xyz.fenever.assistant.nativeapp.ManualScheduledProposalTickets
import xyz.fenever.assistant.nativeapp.Prefs
import xyz.fenever.assistant.nativeapp.ProposalDecision
import xyz.fenever.assistant.nativeapp.ProposalState
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import xyz.fenever.assistant.nativeapp.ScheduledAutomationTarget
import xyz.fenever.assistant.nativeapp.ScheduledCapabilities
import xyz.fenever.assistant.nativeapp.ScheduledKind
import xyz.fenever.assistant.nativeapp.ScheduledProposal
import xyz.fenever.assistant.nativeapp.ScheduledWire
import xyz.fenever.assistant.nativeapp.newScheduledConfig

private val manualProposalTickets = ManualScheduledProposalTickets()

/** Manually authored plans use the same two-step server contract as chat
 * proposals. Drafting never confirms, executes, or sends a model request. */
@Composable
internal fun ManualScheduledPage(identity: RenewalIdentity, sessionId: String,
                                 hostCurrent: () -> Boolean, onRequireAuth: (String) -> Unit,
                                 onClose: () -> Unit, onCreated: (ScheduledAutomationTarget) -> Unit) {
    key(identity, sessionId) {
        val routeCurrent by rememberUpdatedState(hostCurrent)
        val scope = rememberCoroutineScope()
        val lifecycle = LocalLifecycleOwner.current.lifecycle
        val foreground = rememberScheduledForeground()
        val repo = remember(identity) { Api.scheduledActions(identity) }
        val scheme = MaterialTheme.colorScheme
        var alive by remember { mutableStateOf(true) }
        var serial by remember { mutableStateOf(0L) }
        var capabilities by remember { mutableStateOf<ScheduledCapabilities?>(null) }
        var proposals by remember { mutableStateOf(emptyList<ScheduledProposal>()) }
        var chosenId by remember { mutableStateOf<String?>(null) }
        var configuring by remember { mutableStateOf(false) }
        var busy by remember { mutableStateOf(false) }
        var loading by remember { mutableStateOf(false) }
        var error by remember { mutableStateOf("") }
        var kind by remember { mutableStateOf(ScheduledKind.Reminder) }
        var source by remember { mutableStateOf<String?>(null) }
        val zone = remember {
            TimeZone.getDefault().id.takeIf {
                Regex("[A-Za-z][A-Za-z0-9_+.-]*(?:/[A-Za-z0-9_+.-]+)*").matches(it) &&
                    ".." !in it && it in TimeZone.getAvailableIDs()
            } ?: "UTC"
        }
        DisposableEffect(Unit) {
            onDispose { alive = false; serial++ }
        }
        fun current() = alive && routeCurrent() && Prefs.requestIdentity() == identity
        fun report(e: Exception) {
            if (!current()) return
            if (e is ApiException && e.status == 401) onRequireAuth("login")
            else error = when {
                e is ApiException && e.status in setOf(404, 405) -> "当前服务端或相关聊天不支持这项操作。"
                e is ApiException && e.status == 409 -> "状态或可用能力已变更，请刷新后核对。"
                e is ApiException && e.status == 422 -> "请核对计划设置和未来时间。"
                e is ApiException && e.status == 429 -> "当前计划数量或请求额度已达上限。"
                else -> "结果未核实，可用原编号核对。"
            }
        }
        suspend fun readState() {
            if (!current() || busy || loading || configuring) return
            val ticket = ++serial
            fun readCurrent() = current() && ticket == serial &&
                lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)
            loading = true
            error = ""
            try {
                try {
                    val cap = repo.capabilities(::readCurrent)
                    if (!readCurrent()) return
                    capabilities = cap
                    if (!cap.reminder && cap.canMonitor) kind = ScheduledKind.SearchMonitor
                    else if (!cap.canMonitor) kind = ScheduledKind.Reminder
                    source = source?.takeIf { it in cap.searchSources } ?: cap.searchSources.firstOrNull()
                } catch (e: CancellationException) { throw e }
                catch (e: Exception) {
                    if (!readCurrent()) return
                    capabilities = null
                    if (e is ApiException && e.status == 401) { report(e); return }
                    error = "新建能力暂不可核实，不能提交新方案；可核对已有提议。"
                }
                val latest = repo.proposals(sessionId, ::readCurrent).filter { it.assistantMessageId == null }
                if (readCurrent()) {
                    proposals = latest
                    if (chosenId != null && latest.none { it.proposalId == chosenId }) chosenId = null
                }
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) { if (readCurrent()) report(e) }
            finally { if (current() && ticket == serial) loading = false }
        }
        LaunchedEffect(foreground) {
            if (foreground.started) readState()
        }
        fun refresh() { scope.launch { readState() } }
        fun submitProposal(command: ManualScheduledProposalCommand) {
            if (!current() || loading || busy ||
                manualProposalTickets.pending(identity, sessionId) !== command) return
            val ticket = ++serial
            fun writeCurrent() = current() && ticket == serial
            busy = true; error = ""
            scope.launch {
                try {
                    val proposal = repo.createManualProposal(command, ::writeCurrent)
                    if (!writeCurrent()) return@launch
                    manualProposalTickets.complete(command)
                    proposals = proposals.filterNot { it.proposalId == proposal.proposalId } + proposal
                    chosenId = proposal.proposalId
                    configuring = false
                } catch (e: CancellationException) { throw e }
                catch (e: Exception) {
                    if (writeCurrent()) {
                        // Rejections before a durable write are not uncertain
                        // success. Lost responses keep the exact original id.
                        if (e is ApiException && e.status in setOf(400, 404, 409, 422, 429))
                            manualProposalTickets.complete(command)
                        configuring = false
                        report(e)
                    }
                } finally { if (writeCurrent()) busy = false }
            }
        }
        fun confirm(proposal: ScheduledProposal, decision: ProposalDecision) {
            if (!current() || busy || loading || chosenId != proposal.proposalId ||
                proposals.none { it == proposal } || proposal.state != ProposalState.Pending) return
            val ticket = ++serial
            fun writeCurrent() = current() && ticket == serial
            busy = true; error = ""
            scope.launch {
                try {
                    val receipt = repo.confirmManual(proposal, sessionId, decision, ::writeCurrent)
                    if (!writeCurrent()) return@launch
                    proposals = proposals.map {
                        if (it.proposalId == receipt.proposalId)
                            it.copy(state = receipt.state, automationId = receipt.automationId) else it
                    }
                    if (receipt.state == ProposalState.Confirmed && receipt.automationId != null)
                        onCreated(ScheduledAutomationTarget(receipt.automationId, sessionId))
                } catch (e: CancellationException) { throw e }
                catch (e: Exception) {
                    if (writeCurrent()) report(e)
                } finally { if (writeCurrent()) busy = false }
                // Never replay the confirmation automatically. Read authentic
                // state after a lost receipt; user can knowingly retry.
                if (writeCurrent()) readState()
            }
        }
        BackHandler(enabled = !busy) {
            when {
                chosenId != null -> chosenId = null
                configuring -> configuring = false
                else -> onClose()
            }
        }
        Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                FenverButton(if (chosenId != null || configuring) "返回" else "返回列表", {
                    if (chosenId != null) chosenId = null
                    else if (configuring) configuring = false
                    else onClose()
                }, FenverButtonKind.Ghost, enabled = !busy, modifier = Modifier.width(100.dp))
                Spacer(Modifier.weight(1f))
                FenverButton("刷新", ::refresh, FenverButtonKind.Ghost, enabled = !loading && !busy && !configuring,
                    modifier = Modifier.width(76.dp))
            }
            if (error.isNotBlank()) Text(error, color = scheme.error)
            if (loading) Text("读取中…", color = scheme.onSurfaceVariant)
            val chosen = proposals.firstOrNull { it.proposalId == chosenId }
            val uncertain = manualProposalTickets.pending(identity, sessionId)
            when {
                chosen != null -> FenverCard(Modifier.fillMaxWidth(), color = scheme.surfaceVariant,
                    shape = RoundedCornerShape(16.dp), contentPadding = PaddingValues(14.dp)) {
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        ScheduledSpecSummary(chosen.spec, expanded = true)
                        when (chosen.state) {
                            ProposalState.Pending -> {
                                Text("待确认，尚未创建", color = scheme.onSurfaceVariant)
                                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    FenverButton("拒绝", { confirm(chosen, ProposalDecision.Reject) },
                                        FenverButtonKind.Ghost, enabled = !busy && !loading, modifier = Modifier.weight(1f))
                                    FenverButton(if (busy) "确认中…" else "确认创建",
                                        { confirm(chosen, ProposalDecision.Allow) }, enabled = !busy && !loading,
                                        modifier = Modifier.weight(1f))
                                }
                            }
                            ProposalState.Confirmed -> {
                                Text("已创建", color = scheme.primary)
                                chosen.automationId?.let { id -> FenverButton("查看定时任务",
                                    { if (current()) onCreated(ScheduledAutomationTarget(id, sessionId)) },
                                    FenverButtonKind.Secondary, modifier = Modifier.fillMaxWidth()) }
                            }
                            ProposalState.Expired -> Text("确认已过期")
                            ProposalState.Rejected -> Text("已拒绝")
                        }
                    }
                }
                uncertain != null -> FenverCard(Modifier.fillMaxWidth(), color = scheme.surfaceVariant) {
                    ScheduledSpecSummary(uncertain.config, expanded = true)
                    Text("上次方案提交未核实。用原编号核对，不会重复创建。",
                        color = scheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
                    FenverButton("核对上次方案", { submitProposal(uncertain) },
                        enabled = !busy && !loading, modifier = Modifier.fillMaxWidth())
                }
                configuring -> {
                    val cap = capabilities
                    if (cap != null) {
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            if (cap.reminder) FenverButton("提醒", { kind = ScheduledKind.Reminder },
                                if (kind == ScheduledKind.Reminder) FenverButtonKind.Secondary else FenverButtonKind.Ghost,
                                enabled = !busy, modifier = Modifier.weight(1f))
                            if (cap.canMonitor) FenverButton("搜索监控", { kind = ScheduledKind.SearchMonitor },
                                if (kind == ScheduledKind.SearchMonitor) FenverButtonKind.Secondary else FenverButtonKind.Ghost,
                                enabled = !busy, modifier = Modifier.weight(1f))
                        }
                        if (!cap.canMonitor) Text("当前部署没有可用的后台搜索来源。", style = MaterialTheme.typography.bodySmall)
                        if (kind == ScheduledKind.SearchMonitor)
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                cap.searchSources.forEach { name -> FenverButton(name,
                                    { source = name }, if (source == name) FenverButtonKind.Secondary else FenverButtonKind.Ghost,
                                    enabled = !busy, modifier = Modifier.weight(1f)) }
                            }
                        val initial = remember(cap, kind, source, zone) {
                            newScheduledConfig(cap, kind, source, zone, System.currentTimeMillis())
                        }
                        if (initial != null) ScheduledConfigForm(initial, kind to source, 0, creating = true,
                            busy = busy || loading, current = ::current,
                            onSave = { config ->
                                if (current() && !busy && !loading) {
                                    val command = manualProposalTickets.claim(identity, sessionId, config)
                                    if (command == null) error = "请先核对已有方案。"
                                    else submitProposal(command)
                                }
                            },
                            onCancel = { configuring = false }, supportedRules = cap.recurrences,
                            maxRunsAllowed = cap.maxRuns)
                    }
                }
                else -> {
                    val pending = proposals.filter { it.state == ProposalState.Pending }
                    if (pending.isNotEmpty()) Text("本聊天待确认", style = MaterialTheme.typography.titleMedium)
                    for (proposal in pending) key(proposal.proposalId) {
                        FenverCard(Modifier.fillMaxWidth(), color = scheme.surfaceVariant) {
                            Text(proposal.spec.title, style = MaterialTheme.typography.titleMedium)
                            Text(proposal.spec.kind.label + " · 待确认", color = scheme.onSurfaceVariant)
                            FenverButton("查看方案", { chosenId = proposal.proposalId },
                                FenverButtonKind.Secondary, enabled = !loading && !busy,
                                modifier = Modifier.fillMaxWidth())
                        }
                    }
                    if (capabilities?.let { it.reminder || it.canMonitor } == true)
                        FenverButton("新建方案", { configuring = true }, enabled = !loading && !busy,
                            modifier = Modifier.fillMaxWidth())
                    else if (!loading) Text("尚没有可用的新建能力。", color = scheme.onSurfaceVariant)
                    Text("新建计划与当前聊天关联；生成方案后仍须明确确认。",
                        style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant)
                }
            }
        }
    }
}
