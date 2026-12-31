package xyz.fenever.assistant.nativeapp.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.draw.clip
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import java.text.DateFormat
import java.util.Date
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import xyz.fenever.assistant.core.TaskCard
import xyz.fenever.assistant.core.TaskCenter
import xyz.fenever.assistant.nativeapp.Api
import xyz.fenever.assistant.nativeapp.ApiException
import xyz.fenever.assistant.nativeapp.Prefs
import xyz.fenever.assistant.nativeapp.RenewalIdentity

private val taskFilters = listOf("" to "全部", "waiting_user" to "待回复", "running" to "执行中",
    "interrupted" to "已中断", "completed" to "已完成", "failed" to "未完成", "cancelled" to "已停止")

internal data class TaskReceiptScope(val identity: RenewalIdentity, val sent: List<TaskCenter.Followup>)
internal val LocalTaskReceipts = compositionLocalOf<TaskReceiptScope?> { null }

/** 只保存界面的读取位置。页面离开后取消刷新，已经提交的任务由服务端继续执行。 */
@Composable
internal fun TaskCenterPage(onRequireAuth: (String) -> Unit, onScrollTop: () -> Unit = {},
                            taskSessionId: String? = null, onSupplement: ((String) -> Unit)? = null) {
    val owner = Prefs.currentEntry()?.userId.orEmpty()
    if (owner.isBlank()) {
        Text("请先登录，再查看任务。")
        return
    }
    val identity = Prefs.requestIdentity()
    if (identity.owner != owner) return
    key(identity, taskSessionId) { TaskCenterContent(identity, onRequireAuth, onScrollTop, taskSessionId, onSupplement) }
}

@Composable
private fun TaskCenterContent(identity: RenewalIdentity, onRequireAuth: (String) -> Unit,
                              onScrollTop: () -> Unit, taskSessionId: String?,
                              onSupplement: ((String) -> Unit)?) {
    val scope = rememberCoroutineScope()
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val reads = remember(identity, lifecycle) { TaskCenterReadCycle() }
    val tasks = remember(identity) { Api.tasks(identity) }
    val repository = remember(tasks) {
        TaskCenterReadRepository(identity.owner, tasks::taskPage, tasks::getTask, tasks::taskActivityPage)
    }
    var foreground by remember(lifecycle) { mutableStateOf(lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) }
    // STOP -> START may coalesce into the same foreground value before a frame.
    // Advancing this key still starts a fresh read cycle after invalidation.
    var lifecycleEpoch by remember(lifecycle) { mutableIntStateOf(0) }
    DisposableEffect(lifecycle, reads) {
        val observer = LifecycleEventObserver { _, _ ->
            val started = lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)
            if (foreground != started) {
                reads.invalidate()
                lifecycleEpoch++
            }
            foreground = started
        }
        lifecycle.addObserver(observer)
        onDispose {
            reads.dispose()
            lifecycle.removeObserver(observer)
        }
    }
    var status by remember { mutableStateOf("") }
    var activitySort by remember { mutableStateOf("status") }
    var sortMenu by remember { mutableStateOf(false) }
    var intakeOpen by remember { mutableStateOf(false) }
    var offset by remember { mutableIntStateOf(0) }
    var selected by remember { mutableStateOf("") }
    var page by remember { mutableStateOf<TaskCenter.Page?>(null) }
    var detail by remember { mutableStateOf<TaskCenter.Detail?>(null) }
    var refresh by remember { mutableIntStateOf(0) }
    var error by remember { mutableStateOf("") }
    var readStale by remember { mutableStateOf(false) }
    var pending by remember { mutableStateOf(emptySet<String>()) }
    var goal by remember { mutableStateOf("") }
    val creation = remember(identity) { TaskCreationDraft() }
    var creating by remember { mutableStateOf(false) }
    val scheme = MaterialTheme.colorScheme

    fun current() = reads.isMounted() && Prefs.requestIdentity() == identity
    fun report(e: Exception) {
        if (!current()) return
        if (e is ApiException && e.status == 401) {
            detail = null
            page = null
            goal = ""
            creation.clear()
            Prefs.forgetCurrent()
            onRequireAuth("login")
            return
        }
        error = when (e) {
            is ApiException -> if (e.status == 405) "服务端尚不支持后台任务，请先更新服务端。"
                else TaskCard.readError(e.status, e.message.orEmpty())
            is IllegalArgumentException -> "没有读到有效的任务信息，请刷新。"
            else -> TaskCard.NETWORK_ERROR_TEXT
        }
    }

    fun changePage(filter: String, start: Int, id: String = "") {
        status = filter
        offset = start.coerceAtLeast(0)
        selected = id
        page = null
        detail = null
        readStale = false
        error = ""
        refresh++
    }

    fun readQuery(): TaskReadQuery? = if (foreground) TaskReadQuery(status, offset, selected, refresh, activitySort) else null

    // 选择、筛选、刷新、前后台切换都会取消上次读取。写请求独立于读取生命周期。
    LaunchedEffect(foreground, lifecycleEpoch, status, offset, selected, refresh, reads) {
        val query = readQuery() ?: return@LaunchedEffect
        val ticket = reads.begin(query) ?: return@LaunchedEffect
        fun readCurrent() = reads.current(ticket, readQuery(), ::current)
        while (readCurrent()) {
            try {
                val rows = repository.page(query, ::readCurrent) ?: return@LaunchedEffect
                if (!readCurrent()) return@LaunchedEffect
                val back = TaskCenterReadPolicy.previousOffset(rows, query.offset)
                if (back != null) {
                    changePage(query.status, back, query.selected)
                    return@LaunchedEffect
                }
                page = rows
                // Opening an activity is explicit; never replace its detail with a neighboring task.
                val id = query.selected
                if (detail?.row?.id != id) detail = null
                if (id.isNotEmpty()) {
                    val latest = repository.detail(id, ::readCurrent) ?: return@LaunchedEffect
                    if (!readCurrent()) return@LaunchedEffect
                    detail = latest
                }
                if (readStale) error = ""
                readStale = false
                // Other clients can start or resume work while an otherwise
                // settled list is open. Bound idle refresh to once/30s.
                val interval = TaskCenterReadPolicy.refreshInterval(rows, detail)
                    ?: if (id.isEmpty()) 30_000L else break
                delay(interval)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                if (!readCurrent()) return@LaunchedEffect
                if (e is ApiException && (e.status == 401 || e.status == 404 || e.status == 405)) {
                    if (e.status == 404) selected = ""
                    detail = null
                    page = null
                    report(e)
                    return@LaunchedEffect
                }
                // Preserve already verified rows/results, but don't authorize
                // writes from a stale detail snapshot.
                readStale = true
                report(e)
                delay(30_000L)
            }
        }
    }

    fun create() {
        val target = goal.trim()
        if (creating || target.isEmpty() || !current()) return
        val request = creation.prepare(target, Prefs.currentEntry()?.providerId.orEmpty(), taskSessionId)
        val before = selected
        creating = true
        error = ""
        scope.launch {
            try {
                if (!current()) return@launch
                val id = TaskCenter.acceptedId(tasks.startTask(request.goal, request.requestId, request.provider, request.sessionId))
                if (!current()) return@launch
                goal = ""
                creation.clear()
                intakeOpen = false
                if (selected == before) {
                    changePage("", 0, id)
                    onScrollTop()
                } else refresh++
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                report(e) // 断网后原目标重试沿用同一编号。
            } finally {
                creating = false
            }
        }
    }

    fun submit(task: TaskCenter.Detail, answering: Boolean = false, operation: suspend () -> String) {
        val id = task.row.id
        if (!current() || id in pending) return
        if (readStale) { refresh++; return }
        fun sameTarget(): Boolean {
            val latest = detail
            return !readStale && (latest === task || (answering && task.sameAnswerQuestion(latest)))
        }
        if (!sameTarget()) {
            error = "任务状态已更新，请核对后重试。"
            refresh++
            return
        }
        pending = pending + id
        error = ""
        scope.launch {
            try {
                if (!current()) return@launch
                if (!sameTarget()) {
                    error = "任务状态已更新，请核对后重试。"
                    return@launch
                }
                val response = operation()
                if (current() && detail?.row?.id == id && TaskCard.answerRefused(response))
                    error = "回答未采用，请查看最新任务状态。"
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                if (detail?.row?.id == id || (e is ApiException && e.status == 401)) report(e)
            } finally {
                pending = pending - id
                if (current()) refresh++
            }
        }
    }

    fun closeDetail() {
        selected = ""
        detail = null
        error = ""
        refresh++
        onScrollTop()
    }

    BackHandler(enabled = selected.isNotEmpty()) { closeDetail() }

    // Browsing a task or closing it only changes reads. It never stops the
    // server-side worker; stop remains the explicit confirmed detail action.
    Column(Modifier.fillMaxWidth().imePadding(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        if (selected.isNotEmpty()) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClick = ::closeDetail,
                    modifier = Modifier.size(48.dp).semantics { contentDescription = "返回活动列表" }) {
                    FenverIcon(FenverIcon.ChevronLeft, scheme.onSurface)
                }
                Text("活动详情", style = MaterialTheme.typography.titleMedium,
                    modifier = Modifier.weight(1f))
                ActivityRefresh { error = ""; refresh++ }
            }
            if (error.isNotBlank()) Text(error, color = scheme.error, style = MaterialTheme.typography.bodySmall)
            if (readStale && detail != null) Text("状态暂未刷新，显示上次核实结果。", color = scheme.onSurfaceVariant,
                style = MaterialTheme.typography.bodySmall)
            val task = detail
            if (task == null && error.isBlank()) TaskLoadingRows()
            if (task != null) key(task.row.id) {
                val taskReceipts = LocalTaskReceipts.current?.takeIf { it.identity == identity }?.sent.orEmpty()
                var receiptLine by remember(task, taskReceipts) { mutableStateOf("") }
                LaunchedEffect(task, taskReceipts) {
                    if (current() && detail === task && taskSessionId == task.steeringSessionId)
                        receiptLine = task.followupLine(taskReceipts)
                }
                TaskDetailCard(task, task.row.id in pending || readStale, receiptLine,
                    onStop = { submit(task) { tasks.stopTask(task.row.id) } },
                    onResume = { submit(task) { tasks.resumeTask(task.row.id, task.checkpoint) } },
                    onDecision = { allow ->
                        if (task.canDecide) submit(task) {
                            tasks.decideTask(task.row.id, task.card.waitingSince, allow)
                        }
                    },
                    onAnswer = { text ->
                        submit(task, answering = true) { tasks.answerTask(task.card.goal, task.row.id, text,
                            task.card.waitingSince, task.row.background) }
                    },
                    onSupplement = onSupplement?.takeIf {
                        task.canSupplement && taskSessionId == task.steeringSessionId
                    }?.let { callback ->
                        { if (current() && !readStale && detail === task && task.row.id !in pending) callback(task.row.id) }
                    })
            }
        } else {
            // Keep creation reachable without taking up the first screen of
            // the activity list. Hiding the form doesn't discard its draft.
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                FenverButton(if (intakeOpen) "收起新建" else "新建任务",
                    { intakeOpen = !intakeOpen }, FenverButtonKind.Secondary,
                    enabled = !creating, modifier = Modifier.weight(1f))
                Box {
                    FenverButton("排序", { sortMenu = true }, FenverButtonKind.Ghost,
                        modifier = Modifier.width(68.dp))
                    DropdownMenu(expanded = sortMenu, onDismissRequest = { sortMenu = false }) {
                        listOf("status" to "状态", "updated" to "最近更新").forEach { (value, title) ->
                            DropdownMenuItem(text = { Text(title) },
                                leadingIcon = {
                                    if (activitySort == value) FenverIcon(FenverIcon.Check, scheme.primary)
                                    else Spacer(Modifier.size(20.dp))
                                },
                                onClick = {
                                    sortMenu = false
                                    if (activitySort != value) {
                                        activitySort = value
                                        changePage(status, 0)
                                        onScrollTop()
                                    }
                                })
                        }
                    }
                }
                ActivityRefresh { error = ""; refresh++ }
            }
            if (intakeOpen) FenverCard(Modifier.fillMaxWidth(), shape = RoundedCornerShape(20.dp)) {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    FenverTextField(goal, { input ->
                        if (!creating && current()) {
                            goal = input.take(32000)
                            creation.edit(goal)
                        }
                    }, "想让助手分几步做什么？", singleLine = false, minHeight = 96.dp,
                        enabled = !creating, modifier = Modifier.fillMaxWidth())
                    Text("离开后继续执行，会消耗模型额度", style = MaterialTheme.typography.bodySmall,
                        color = scheme.onSurfaceVariant)
                    FenverButton(if (creating) "提交中…" else "后台执行", ::create,
                        enabled = !creating && goal.isNotBlank(), modifier = Modifier.fillMaxWidth())
                }
            }
            Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                for ((value, label) in taskFilters) {
                    val count = page?.waiting ?: 0
                    val title = if (value == "waiting_user" && count > 0) "$label $count" else label
                    FenverButton(title, { changePage(value, 0); onScrollTop() },
                        if (value == status) FenverButtonKind.Secondary else FenverButtonKind.Ghost)
                }
            }
            if (error.isNotBlank()) Text(error, color = scheme.error, style = MaterialTheme.typography.bodySmall)
            val rows = page
            if (readStale && rows != null) Text("状态暂未刷新，显示上次核实结果。",
                color = scheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
            if (rows == null) {
                if (error.isBlank()) TaskLoadingRows()
            } else {
                if (!rows.activitySortApplied)
                    Text("当前服务端不支持此排序，保留原有顺序。", style = MaterialTheme.typography.bodySmall,
                        color = scheme.onSurfaceVariant)
                else if (activitySort == "updated" && rows.rows.any { it.updatedAt.isBlank() })
                    Text("旧记录缺少更新时间，按创建时间排列。", style = MaterialTheme.typography.bodySmall,
                        color = scheme.onSurfaceVariant)
                if (rows.rows.isEmpty()) Text("这里暂时没有任务", color = scheme.onSurfaceVariant,
                    modifier = Modifier.padding(vertical = 20.dp))
                key(offset, status, activitySort) {
                    var previousSection = ""
                    for (row in rows.rows) {
                        if (activitySort == "status" && rows.activitySortApplied) {
                            val section = row.activitySection()
                            if (section != previousSection) {
                                Text(section, color = scheme.onSurfaceVariant,
                                    style = MaterialTheme.typography.titleSmall,
                                    modifier = Modifier.padding(top = 12.dp, bottom = 4.dp))
                                previousSection = section
                            }
                        }
                        TaskActivityRow(row, activitySort == "updated") {
                            selected = row.id
                            detail = null
                            error = ""
                            refresh++
                            onScrollTop()
                        }
                    }
                }
                if (rows.total > TaskCenter.PAGE_SIZE) Row(Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically) {
                    FenverButton("上一页", { changePage(status, offset - TaskCenter.PAGE_SIZE); onScrollTop() },
                        FenverButtonKind.Ghost, enabled = offset > 0, modifier = Modifier.weight(1f))
                    Text("${offset + 1}–${offset + rows.rows.size} / ${rows.total}",
                        style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant)
                    FenverButton("下一页", { changePage(status, offset + TaskCenter.PAGE_SIZE); onScrollTop() },
                        FenverButtonKind.Ghost, enabled = offset + rows.rows.size < rows.total,
                        modifier = Modifier.weight(1f))
                }
            }
        }
    }
}

@Composable
private fun ActivityRefresh(onClick: () -> Unit) {
    IconButton(onClick, modifier = Modifier.size(48.dp).semantics { contentDescription = "刷新活动" }) {
        FenverIcon(FenverIcon.Refresh, MaterialTheme.colorScheme.onSurface)
    }
}

@Composable
private fun TaskLoadingRows() {
    val scheme = MaterialTheme.colorScheme
    Column(Modifier.fillMaxWidth().semantics { contentDescription = "读取中" },
        verticalArrangement = Arrangement.spacedBy(14.dp)) {
        repeat(4) {
            Row(Modifier.fillMaxWidth().padding(vertical = 8.dp),
                horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.size(36.dp).background(scheme.surfaceVariant, RoundedCornerShape(10.dp)))
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Box(Modifier.fillMaxWidth(.65f).height(12.dp)
                        .background(scheme.surfaceVariant, RoundedCornerShape(6.dp)))
                    Box(Modifier.fillMaxWidth(.9f).height(10.dp)
                        .background(scheme.surfaceVariant, RoundedCornerShape(5.dp)))
                }
            }
        }
    }
}

@Composable
private fun TaskActivityRow(row: TaskCenter.Row, showTime: Boolean, onClick: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val group = row.activitySection()
    val icon = when {
        row.approval || row.waiting -> FenverIcon.Schedule
        group == "已完成" -> FenverIcon.StepDone
        group == "未完成" -> FenverIcon.StepFailed
        row.running || row.stopping -> FenverIcon.StepBusy
        else -> FenverIcon.Info
    }
    Row(Modifier.fillMaxWidth().heightIn(min = 56.dp)
        .clip(RoundedCornerShape(12.dp)).clickable(onClick = onClick)
        .padding(horizontal = 6.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(row.goal, maxLines = 2, overflow = TextOverflow.Ellipsis,
                style = MaterialTheme.typography.titleMedium, color = scheme.onSurface)
            val parts = mutableListOf(row.label, row.progress)
            if (showTime && row.updatedAt.isNotBlank()) parts.add(row.updatedAt.replace('T', ' ').take(16))
            else if (showTime && row.createdAt.isNotBlank()) parts.add("创建 " + row.createdAt.replace('T', ' ').take(16))
            if (row.summary.isNotBlank()) Text(row.summary, maxLines = 2, overflow = TextOverflow.Ellipsis,
                style = MaterialTheme.typography.bodyMedium, color = scheme.onSurfaceVariant)
            Text(parts.filter { it.isNotBlank() }.joinToString(" · "),
                color = scheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis,
                style = MaterialTheme.typography.bodySmall)
        }
        Box(Modifier.size(36.dp).background(scheme.surfaceVariant, RoundedCornerShape(10.dp)),
            contentAlignment = Alignment.Center) {
            FenverIcon(icon, if (row.waiting || row.running) scheme.primary else scheme.onSurfaceVariant)
        }
        FenverIcon(FenverIcon.ChevronRight, scheme.onSurfaceVariant, Modifier.size(16.dp))
    }
}

@Composable
private fun TaskDetailCard(task: TaskCenter.Detail, busy: Boolean, receiptLine: String, onStop: () -> Unit,
                           onResume: () -> Unit, onDecision: (Boolean) -> Unit,
                           onAnswer: (String) -> Unit, onSupplement: (() -> Unit)? = null) {
    val scheme = MaterialTheme.colorScheme
    var confirmStop by remember(task.card.waitingSince) { mutableStateOf(false) }
    var confirmAllow by remember(task.card.waitingSince, task.approvalPlan) { mutableStateOf(false) }
    FenverCard(Modifier.fillMaxWidth(), shape = RoundedCornerShape(24.dp)) {
        Text(task.row.goal, style = MaterialTheme.typography.titleLarge, color = scheme.onSurface)
        Spacer(Modifier.height(8.dp))
        Text(task.statusLine, color = scheme.primary, style = MaterialTheme.typography.labelMedium)
        if (task.steps.isNotEmpty()) {
            Spacer(Modifier.height(14.dp))
            Box(Modifier.fillMaxWidth().height(1.dp).background(scheme.outline))
        }
        for ((index, step) in task.steps.withIndex()) {
            var expanded by remember(index) { mutableStateOf(false) }
            val result = task.results.getOrNull(index).orEmpty()
            val label = when {
                task.done < 0 -> "步骤状态未确认"
                index < task.done -> "已完成"
                index == task.done && (task.row.running || task.row.waiting) -> task.row.label
                else -> "未完成"
            }
            val suffix = if (result.isBlank()) "" else if (expanded) " · 收起结果" else " · 查看结果"
            Row(Modifier.fillMaxWidth().heightIn(min = 48.dp)
                .clip(RoundedCornerShape(12.dp))
                .clickable(enabled = result.isNotBlank()) { expanded = !expanded }
                .padding(vertical = 10.dp),
                verticalAlignment = Alignment.Top,
                horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Box(Modifier.size(28.dp)
                    .background(if (index < task.done) scheme.primaryContainer else scheme.surfaceVariant,
                        RoundedCornerShape(10.dp)),
                    contentAlignment = Alignment.Center) {
                    Text("${index + 1}", style = MaterialTheme.typography.labelMedium,
                        color = if (index < task.done) scheme.primary else scheme.onSurfaceVariant)
                }
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(step, style = MaterialTheme.typography.bodyLarge, color = scheme.onSurface)
                    Text(label + suffix, style = MaterialTheme.typography.bodySmall,
                        color = if (index < task.done) scheme.primary else scheme.onSurfaceVariant)
                }
            }
            if (expanded) SelectionContainer {
                Text(result, color = scheme.onSurfaceVariant,
                    modifier = Modifier.padding(start = 40.dp, bottom = 12.dp))
            }
        }
        if (task.outcome.isNotBlank()) {
            Spacer(Modifier.height(12.dp))
            FenverSurface(modifier = Modifier.fillMaxWidth(), color = scheme.background,
                contentPadding = PaddingValues(14.dp)) {
                SelectionContainer { Text(task.outcome, color = scheme.onSurface,
                    style = MaterialTheme.typography.bodyLarge) }
            }
        }
        if (task.publicationLine.isNotBlank()) Text(task.publicationLine,
            style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant)
        if (receiptLine.isNotBlank()) Text(receiptLine,
            style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant)
        if (task.issue.isNotBlank()) Text(task.issue, color = scheme.error)
        if (task.usage.isNotBlank()) Text(task.usage, style = MaterialTheme.typography.bodySmall,
            color = scheme.onSurfaceVariant)
        if (task.row.approval) {
            Spacer(Modifier.height(14.dp))
            Box(Modifier.fillMaxWidth().height(1.dp).background(scheme.outline))
            Spacer(Modifier.height(12.dp))
            Text(task.approvalPlan, style = MaterialTheme.typography.bodyLarge, color = scheme.onSurface)
            if (task.canDecide) {
                val until = DateFormat.getTimeInstance().format(Date(task.approvalDeadline))
                Text("仅授权这一次操作，截止 $until", style = MaterialTheme.typography.bodySmall)
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FenverButton("拒绝", { onDecision(false) }, FenverButtonKind.Ghost,
                        enabled = !busy, modifier = Modifier.weight(1f))
                    FenverButton("允许", { confirmAllow = true },
                        enabled = !busy, modifier = Modifier.weight(1f))
                }
            } else Text("此次授权已失效，不会自动执行。请停止任务后重新发起。", color = scheme.error)
        }
        if (task.checkpoint.isNotEmpty()) {
            Text("只重试未完成的部分，可能产生新的模型用量。", style = MaterialTheme.typography.bodySmall)
            FenverButton("从断点继续", onResume, enabled = !busy)
        }
        if (task.canSupplement && onSupplement != null)
            FenverButton("补充任务", onSupplement, FenverButtonKind.Secondary, enabled = !busy)
        if (task.canStop) FenverButton("停止任务", { confirmStop = true }, FenverButtonKind.Ghost,
            enabled = !busy)
    }
    val view = task.card
    if (view.visible && view.canAnswer) {
        var draft by remember(view.owner, view.taskId, view.waitingSince, view.question) { mutableStateOf("") }
        TaskWaitingCard(view, draft, busy, "", { draft = it.take(32000) }) {
            if (!busy && draft.isNotBlank()) {
                // Keep the draft until the server changes or removes this question.
                onAnswer(draft.trim())
            }
        }
    }
    if (confirmAllow && task.canDecide) AlertDialog(onDismissRequest = { confirmAllow = false },
        title = { Text("仅允许本次操作？") },
        text = { Text(task.approvalPlan) },
        confirmButton = { FenverButton("允许", { confirmAllow = false; onDecision(true) },
            enabled = !busy, modifier = Modifier.width(84.dp)) },
        dismissButton = { FenverButton("返回", { confirmAllow = false }, FenverButtonKind.Ghost,
            modifier = Modifier.width(84.dp)) })
    if (confirmStop) AlertDialog(onDismissRequest = { confirmStop = false },
        title = { Text("停止这条任务？") },
        text = { Text("已完成的步骤会保留，正在执行的步骤可能仍会完成。") },
        confirmButton = { FenverButton("停止", { confirmStop = false; onStop() },
            enabled = task.canStop && !busy, modifier = Modifier.width(84.dp)) },
        dismissButton = { FenverButton("返回", { confirmStop = false }, FenverButtonKind.Ghost,
            modifier = Modifier.width(84.dp)) })
}
