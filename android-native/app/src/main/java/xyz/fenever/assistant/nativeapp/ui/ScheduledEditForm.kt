package xyz.fenever.assistant.nativeapp.ui

import android.app.DatePickerDialog
import android.app.Dialog
import android.app.TimePickerDialog
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Locale
import xyz.fenever.assistant.nativeapp.ScheduleDates
import xyz.fenever.assistant.nativeapp.ScheduledAutomation
import xyz.fenever.assistant.nativeapp.ScheduledEditDraft
import xyz.fenever.assistant.nativeapp.ScheduledKind
import xyz.fenever.assistant.nativeapp.ScheduledRecurrence
import xyz.fenever.assistant.nativeapp.ScheduledSpec

@Composable
internal fun ScheduledEditForm(row: ScheduledAutomation, busy: Boolean, current: () -> Boolean,
                               onSave: (ScheduledSpec) -> Unit, onCancel: () -> Unit) {
    ScheduledConfigForm(row.spec, row.revision, row.runsStarted, creating = false,
        busy = busy, current = current, onSave = onSave, onCancel = onCancel)
}

@Composable
internal fun ScheduledConfigForm(original: ScheduledSpec, formKey: Any?, runsStarted: Int,
                                 creating: Boolean, busy: Boolean, current: () -> Boolean,
                                 onSave: (ScheduledSpec) -> Unit, onCancel: () -> Unit,
                                 supportedRules: Set<ScheduledRecurrence> = ScheduledRecurrence.entries.toSet(),
                                 maxRunsAllowed: Int = 30) {
    val context = LocalContext.current
    val live by rememberUpdatedState(current)
    val scheme = MaterialTheme.colorScheme
    val monitor = original.kind == ScheduledKind.SearchMonitor
    val minimumInterval = if (monitor) 60 else 5
    var draft by remember(formKey, original) { mutableStateOf(ScheduledEditDraft.from(original)) }
    var repeatMenu by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    var picker by remember { mutableStateOf<Dialog?>(null) }
    DisposableEffect(Unit) { onDispose { picker?.dismiss() } }
    fun pick(date: Boolean) {
        if (!live() || busy) return
        val calendar = ScheduleDates.calendar(draft.dueAt, draft.timezone) ?: return
        picker?.dismiss()
        val nextDialog = if (date) DatePickerDialog(context, { _, year, month, day ->
            if (live()) {
                val next = ScheduleDates.change(draft.dueAt, draft.timezone, year = year, month = month, day = day)
                if (next == null) error = "该时区不存在这个日期或时间。"
                else { draft = draft.copy(dueAt = next); error = "" }
            }
        }, calendar.get(Calendar.YEAR), calendar.get(Calendar.MONTH), calendar.get(Calendar.DAY_OF_MONTH))
        else TimePickerDialog(context, { _, hour, minute ->
            if (live()) {
                val next = ScheduleDates.change(draft.dueAt, draft.timezone, hour = hour, minute = minute)
                if (next == null) error = "该时区不存在这个日期或时间。"
                else { draft = draft.copy(dueAt = next); error = "" }
            }
        }, calendar.get(Calendar.HOUR_OF_DAY), calendar.get(Calendar.MINUTE), true)
        picker = nextDialog
        nextDialog.setOnDismissListener { if (picker === nextDialog) picker = null }
        nextDialog.show()
    }
    FenverCard(Modifier.fillMaxWidth(), color = scheme.surfaceVariant, shape = RoundedCornerShape(16.dp),
        contentPadding = PaddingValues(12.dp)) {
        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text("标题", style = MaterialTheme.typography.labelMedium, color = scheme.onSurfaceVariant)
            FenverTextField(draft.title, { draft = draft.copy(title = it.take(80)) },
                "任务标题", enabled = !busy, modifier = Modifier.fillMaxWidth())
            Text("指令", style = MaterialTheme.typography.labelMedium, color = scheme.onSurfaceVariant)
            FenverTextField(draft.text, { draft = draft.copy(text = it.take(800)) },
                "任务说明", singleLine = false, minHeight = 100.dp, enabled = !busy,
                modifier = Modifier.fillMaxWidth())
            if (monitor) {
                Text("实际监控条件由搜索词和匹配词决定；指令说明不是任意脚本。",
                    style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant)
                Text("搜索词", style = MaterialTheme.typography.labelMedium, color = scheme.onSurfaceVariant)
                FenverTextField(draft.query, { draft = draft.copy(query = it.take(160)) },
                    "搜索词", enabled = !busy, modifier = Modifier.fillMaxWidth())
                Text("匹配词", style = MaterialTheme.typography.labelMedium, color = scheme.onSurfaceVariant)
                FenverTextField(draft.matchText, { draft = draft.copy(matchText = it.take(80)) },
                    "匹配词", enabled = !busy, modifier = Modifier.fillMaxWidth())
                Text("来源：${original.source}", color = scheme.onSurfaceVariant,
                    style = MaterialTheme.typography.bodySmall)
            }

            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("完成后通知", style = MaterialTheme.typography.bodyLarge)
                    Text("写回相关聊天，不发送系统推送", style = MaterialTheme.typography.bodySmall,
                        color = scheme.onSurfaceVariant)
                }
                Switch(checked = draft.notify, onCheckedChange = { draft = draft.copy(notify = it) },
                    enabled = !busy)
            }
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text("重复", modifier = Modifier.weight(1f))
                val label = if (draft.recurrence == ScheduledRecurrence.Periodic)
                    if (draft.interval == "60") "每小时一次" else "自定义间隔"
                    else draft.recurrence.label
                Box {
                    FenverButton(label, { repeatMenu = true }, FenverButtonKind.Secondary, enabled = !busy,
                        modifier = Modifier.width(132.dp))
                    DropdownMenu(expanded = repeatMenu, onDismissRequest = { repeatMenu = false }) {
                        if (ScheduledRecurrence.Periodic in supportedRules)
                            DropdownMenuItem(text = { Text("每小时一次") }, onClick = {
                            draft = draft.choose(ScheduledRecurrence.Periodic, minimumInterval).copy(interval = "60")
                            repeatMenu = false
                        })
                        for (rule in listOf(ScheduledRecurrence.Daily, ScheduledRecurrence.Weekdays,
                            ScheduledRecurrence.Weekly, ScheduledRecurrence.Monthly).filter { it in supportedRules }) {
                            DropdownMenuItem(text = { Text(rule.label) }, onClick = {
                                draft = draft.choose(rule, minimumInterval)
                                repeatMenu = false
                            })
                        }
                        if (ScheduledRecurrence.Periodic in supportedRules)
                            DropdownMenuItem(text = { Text("自定义间隔") }, onClick = {
                            draft = draft.choose(ScheduledRecurrence.Periodic, minimumInterval)
                            repeatMenu = false
                        })
                        if (!monitor && ScheduledRecurrence.Once in supportedRules)
                            DropdownMenuItem(text = { Text("从不重复") }, onClick = {
                            draft = draft.choose(ScheduledRecurrence.Once, minimumInterval)
                            repeatMenu = false
                        })
                    }
                }
            }
            if (draft.recurrence == ScheduledRecurrence.Periodic) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("计划间隔（分钟）", modifier = Modifier.weight(1f))
                    FenverTextField(draft.interval, { draft = draft.copy(interval = it.filter(Char::isDigit).take(5)) },
                        "分钟", keyboardType = KeyboardType.Number, enabled = !busy,
                        modifier = Modifier.width(100.dp))
                }
                Text("允许 ${minimumInterval}–10080 分钟", style = MaterialTheme.typography.bodySmall,
                    color = scheme.onSurfaceVariant)
            }
            if (!monitor || draft.recurrence != ScheduledRecurrence.Periodic) {
                val calendar = ScheduleDates.calendar(draft.dueAt, draft.timezone)
                Text("时区：${draft.timezone}", style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant)
                if (calendar != null) {
                    val day = SimpleDateFormat("yyyy-MM-dd", Locale.getDefault()).also {
                        it.timeZone = calendar.timeZone
                    }.format(calendar.time)
                    val time = SimpleDateFormat("HH:mm XXX", Locale.getDefault()).also {
                        it.timeZone = calendar.timeZone
                    }.format(calendar.time)
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        Text(if (monitor) "首次检查日期" else "日期", modifier = Modifier.weight(1f))
                        FenverButton(day, { pick(true) }, FenverButtonKind.Ghost, enabled = !busy,
                            modifier = Modifier.width(136.dp))
                    }
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        Text(if (monitor) "当地检查时间" else "时间", modifier = Modifier.weight(1f))
                        FenverButton(time, { pick(false) }, FenverButtonKind.Ghost, enabled = !busy,
                            modifier = Modifier.width(144.dp))
                    }
                }
                Text("修改时间或重复规则需要未来起点；只改内容保留原定时。按月遇无对应日期时取月末。",
                    color = scheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
            } else Text("修改检查周期时从下一次间隔后开始；不使用特定日期或钟表时间。",
                color = scheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
            if (draft.recurrence != ScheduledRecurrence.Once) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("本计划最多运行次数（${if (monitor) 3 else 1}–$maxRunsAllowed）", modifier = Modifier.weight(1f))
                    FenverTextField(draft.maxRuns, { draft = draft.copy(maxRuns = it.filter(Char::isDigit).take(2)) },
                        "次数", keyboardType = KeyboardType.Number, enabled = !busy, modifier = Modifier.width(100.dp))
                }
            }
            if (error.isNotBlank()) Text(error, color = scheme.error, style = MaterialTheme.typography.bodySmall)
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                FenverButton("取消", onCancel, FenverButtonKind.Ghost, enabled = !busy,
                    modifier = Modifier.weight(1f))
                FenverButton(if (busy) "提交中…" else if (creating) "核对方案" else "保存修改", {
                    if (!live() || busy) return@FenverButton
                    val config = runCatching { draft.config(original, System.currentTimeMillis(), runsStarted,
                        creating = creating).also { require(it.maxRuns <= maxRunsAllowed && it.recurrence in supportedRules) } }.getOrNull()
                    if (config == null) error = "请核对标题、指令、周期、次数和未来时间。"
                    else onSave(config)
                }, enabled = !busy, modifier = Modifier.weight(1f))
            }
        }
    }
}
