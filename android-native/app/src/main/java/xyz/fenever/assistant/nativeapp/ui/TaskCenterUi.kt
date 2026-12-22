package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.draw.clip
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import java.text.DateFormat
import java.util.Date
import java.util.UUID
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

/** 只保存界面的读取位置。页面离开后取消刷新，已经提交的任务由服务端继续执行。 */
@Composable
internal fun TaskCenterPage(onRequireAuth: (String) -> Unit) {
    val owner = Prefs.currentEntry()?.userId.orEmpty()
    if (owner.isBlank()) {
        Text("请先登录，再查看任务。")
        return
    }
    val identity = Prefs.requestIdentity()
    if (identity.owner != owner) return
    val server = identity.server
    key(identity) { TaskCenterContent(owner, server, identity, onRequireAuth) }
}

@Composable
private fun TaskCenterContent(owner: String, server: String, identity: RenewalIdentity, onRequireAuth: (String) -> Unit) {
    val scope = rememberCoroutineScope()
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val reads = remember(identity, lifecycle) { TaskCenterReadCycle() }
    val repository = remember(identity) {
        TaskCenterReadRepository(owner, { offset, status -> Api.taskPage(offset, status) },
            { id -> Api.getTask(id) })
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
    var offset by remember { mutableIntStateOf(0) }
    var selected by remember { mutableStateOf("") }
    var page by remember { mutableStateOf<TaskCenter.Page?>(null) }
    var detail by remember { mutableStateOf<TaskCenter.Detail?>(null) }
    var refresh by remember { mutableIntStateOf(0) }
    var error by remember { mutableStateOf("") }
    var pending by remember { mutableStateOf(emptySet<String>()) }
    var goal by remember { mutableStateOf("") }
    var requestId by remember { mutableStateOf(UUID.randomUUID().toString()) }
    var creating by remember { mutableStateOf(false) }
    val scheme = MaterialTheme.colorScheme

    fun current() = reads.isMounted() && Prefs.requestIdentity() == identity
    fun report(e: Exception) {
        if (!current()) return
        if (e is ApiException && e.status == 401) {
            detail = null
            page = null
            goal = ""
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
        error = ""
        refresh++
    }

    fun readQuery(): TaskReadQuery? = if (foreground) TaskReadQuery(status, offset, selected, refresh) else null

    // 选择、筛选、刷新、前后台切换都会取消上次读取。写请求独立于读取生命周期。
    LaunchedEffect(foreground, lifecycleEpoch, status, offset, selected, refresh, reads) {
        val query = readQuery() ?: return@LaunchedEffect
        val ticket = reads.begin(query) ?: return@LaunchedEffect
        fun readCurrent() = reads.current(ticket, readQuery(), ::current)
        try {
            while (readCurrent()) {
                val rows = repository.page(query, ::readCurrent) ?: return@LaunchedEffect
                if (!readCurrent()) return@LaunchedEffect
                val back = TaskCenterReadPolicy.previousOffset(rows, query.offset)
                if (back != null) {
                    changePage(query.status, back)
                    return@LaunchedEffect
                }
                page = rows
                val id = TaskCenterReadPolicy.selectedId(rows, query, detail?.row?.id.orEmpty())
                if (detail?.row?.id != id) detail = null
                if (id.isNotEmpty()) {
                    val latest = repository.detail(id, ::readCurrent) ?: return@LaunchedEffect
                    if (!readCurrent()) return@LaunchedEffect
                    detail = latest
                }
                val interval = TaskCenterReadPolicy.refreshInterval(rows, detail) ?: break
                delay(interval)
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            if (!readCurrent()) return@LaunchedEffect
            if (e is ApiException && e.status == 404) selected = ""
            detail = null
            report(e)
        }
    }

    fun create() {
        val target = goal.trim()
        if (creating || target.isEmpty() || !current()) return
        val provider = Prefs.currentEntry()?.providerId.orEmpty()
        val before = selected
        creating = true
        error = ""
        scope.launch {
            try {
                val id = TaskCenter.acceptedId(Api.startTask(target, requestId, provider, owner, server))
                if (!current()) return@launch
                goal = ""
                requestId = UUID.randomUUID().toString()
                if (selected == before) changePage("", 0, id) else refresh++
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
        fun sameTarget(): Boolean {
            val latest = detail
            return latest === task || (answering && task.sameAnswerQuestion(latest))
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

    Column(Modifier.fillMaxWidth().imePadding(), verticalArrangement = Arrangement.spacedBy(16.dp)) {
        // Intake is one work surface; the queue below remains independent of the form.
        FenverCard(Modifier.fillMaxWidth(), shape = RoundedCornerShape(24.dp)) {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                FenverTextField(goal, { input ->
                    if (goal.trim() != input.trim()) requestId = UUID.randomUUID().toString()
                    goal = input.take(32000)
                }, "想让助手分几步做什么？", singleLine = false, minHeight = 96.dp,
                    enabled = !creating, modifier = Modifier.fillMaxWidth())
                Text("离开后继续执行，会消耗模型额度", style = MaterialTheme.typography.bodySmall,
                    color = scheme.onSurfaceVariant)
                FenverButton(if (creating) "提交中…" else "后台执行", ::create,
                    enabled = !creating && goal.isNotBlank(), modifier = Modifier.fillMaxWidth())
            }
        }
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            for ((value, label) in taskFilters) {
                val count = page?.waiting ?: 0
                val title = if (value == "waiting_user" && count > 0) "$label $count" else label
                FenverButton(title, { changePage(value, 0) },
                    if (value == status) FenverButtonKind.Secondary else FenverButtonKind.Ghost)
            }
        }
        if (error.isNotBlank()) Text(error, color = scheme.error, style = MaterialTheme.typography.bodySmall)
        val rows = page
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            val count = if (rows == null) (if (error.isBlank()) "读取中…" else "")
                else if (rows.rows.isEmpty()) "这里暂时没有任务"
                else "${offset + 1}–${offset + rows.rows.size} / ${rows.total}"
            Text(count, style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant,
                modifier = Modifier.weight(1f))
            FenverButton("刷新", { error = ""; refresh++ }, FenverButtonKind.Ghost,
                modifier = Modifier.width(80.dp))
        }
        if (rows != null) {
            key(offset, status) {
                Column(Modifier.fillMaxWidth().heightIn(max = 272.dp).verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    for (row in rows.rows) {
                        val chosen = detail?.row?.id == row.id
                        val shape = RoundedCornerShape(14.dp)
                        Row(Modifier.fillMaxWidth().heightIn(min = 56.dp)
                            .clip(shape)
                            .background(if (chosen) scheme.surfaceVariant else scheme.background, shape)
                            .border(1.dp, if (chosen) scheme.primary else scheme.outline, shape)
                            .clickable {
                                if (!chosen) {
                                    selected = row.id
                                    detail = null
                                    error = ""
                                    refresh++
                                }
                            }.padding(horizontal = 12.dp, vertical = 10.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            Box(Modifier.width(4.dp).height(24.dp)
                                .background(if (chosen || row.waiting || row.running) scheme.primary
                                    else scheme.outline, RoundedCornerShape(4.dp)))
                            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Text(row.goal, maxLines = 2, overflow = TextOverflow.Ellipsis,
                                    style = MaterialTheme.typography.titleMedium, color = scheme.onSurface)
                                Text(listOf(row.label, row.progress).filter { it.isNotEmpty() }.joinToString(" · "),
                                    color = if (chosen) scheme.primary else scheme.onSurfaceVariant,
                                    style = MaterialTheme.typography.bodySmall)
                            }
                        }
                    }
                }
            }
            if (rows.total > TaskCenter.PAGE_SIZE) Row(Modifier.fillMaxWidth()) {
                FenverButton("上一页", { changePage(status, offset - TaskCenter.PAGE_SIZE) },
                    FenverButtonKind.Ghost, enabled = offset > 0, modifier = Modifier.weight(1f))
                FenverButton("下一页", { changePage(status, offset + TaskCenter.PAGE_SIZE) },
                    FenverButtonKind.Ghost, enabled = offset + rows.rows.size < rows.total,
                    modifier = Modifier.weight(1f))
            }
        }
        val task = detail
        if (task != null) key(task.row.id) {
            TaskDetailCard(task, task.row.id in pending,
                onStop = { submit(task) { Api.stopTask(task.row.id, owner, server) } },
                onResume = { submit(task) { Api.resumeTask(task.row.id, task.checkpoint, owner, server) } },
                onDecision = { allow ->
                    if (task.canDecide) submit(task) {
                        Api.decideTask(task.row.id, task.card.waitingSince, allow, owner, server)
                    }
                },
                onAnswer = { text ->
                    submit(task, answering = true) { Api.answerTask(task.card.goal, task.row.id, text,
                        task.card.waitingSince, owner, server, task.row.background) }
                })
        }
    }
}

@Composable
private fun TaskDetailCard(task: TaskCenter.Detail, busy: Boolean, onStop: () -> Unit,
                           onResume: () -> Unit, onDecision: (Boolean) -> Unit,
                           onAnswer: (String) -> Unit) {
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
