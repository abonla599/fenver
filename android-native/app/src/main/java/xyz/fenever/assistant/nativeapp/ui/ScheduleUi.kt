package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.focusable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.key
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusEvent
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlin.math.roundToInt
import xyz.fenever.assistant.core.ScheduleBoard
import xyz.fenever.assistant.nativeapp.Api
import xyz.fenever.assistant.nativeapp.ApiException
import xyz.fenever.assistant.nativeapp.ScheduleItemDto
import xyz.fenever.assistant.nativeapp.Prefs
import xyz.fenever.assistant.nativeapp.theme.text3Color

/* 日程页（v0.23 R3 · T2.7）= 网页 backend/app/web/static/{index.html#paneSchedule,
 * style.css 的日程块, app.js 的 sched 模块} 的原生化，规格与文案的唯一来源是
 * docs/v0.23-阶段0/T0.1-日程设计稿-双端同构.html。
 *
 * 三条验收口径与网页逐字同构（判据本身在纯 JVM 的 ScheduleBoard 里，台架直接跑）：
 *  · 「今天」取服务端 GET 回来的 day，不读设备时钟（R3-AC-3）；
 *  · 400 把服务端 detail 原文放进错误条，并且**不**渲染空态（R3-AC-2）；
 *  · 客户端不做内容校验，保存的写回点只有「保存」这一颗（整天 PUT，幂等）。
 *
 * 唯一允许的两处平台差异（设计稿评审记录里点名的那两条）：
 *  · 操作按钮常显（网页 hover 才显形 —— 手机没有 hover）；
 *  · 进场动效：网页 CSS nth-child delay 逐行 stagger，这里用 LaunchedEffect + delay 做同一件事。
 */

/** Same authenticated scope may retain an unsaved draft across page re-entry. */
private class ScheduleScreenState(val scope: ScheduleScopeKey) {
    var snapshot by mutableStateOf(ScheduleDraftSnapshot())
        private set
    val draft = ScheduleDraftController(scope, { snapshot }, { snapshot = it })
    var editing by mutableStateOf(-1)
    var isNew by mutableStateOf(false)
    var viewYear by mutableStateOf(0)
    var viewMonth by mutableStateOf(0)
    var askDay by mutableStateOf<ScheduleSwitchTicket?>(null)
    // One entrance animation per retained scope, not per composition.
    var animated = false
}

internal fun currentScheduleScope(): ScheduleScopeKey? =
    Prefs.requestIdentity().takeIf { it.owner.isNotBlank() }?.let {
        ScheduleScopeKey(it.owner, it.server, it.generation)
    }

private val scheduleScreens = ScheduleScopeSlot(::ScheduleScreenState)
internal fun cachedScheduleValue(scope: ScheduleScopeKey?): String =
    scheduleScreens.peek(scope)?.snapshot?.label.orEmpty()

/** 换一天看之前的那句确认：与网页 loadSchedule 里同一串字（原生没有 window.confirm）。 */
private const val SWITCH_DAY_ASK = "有未保存的修改：换到别的日子就不会保存它们。确定切换？"

private fun toDto(items: List<SchedItem>): List<ScheduleItemDto> =
    items.map { ScheduleItemDto(text = it.text, at = it.at, done = it.done) }
private val scheduleRepository = ScheduleDraftRepository(
    { day -> Api.getSchedule(day).let { d ->
        ScheduleReadData(d.day, d.items.map { SchedItem(it.text, it.at, it.done) }, d.days)
    } },
    { day, payload -> Api.putSchedule(day, toDto(payload)).let { d ->
        ScheduleSaveData(d.day, d.items.map { SchedItem(it.text, it.at, it.done) }, d.count)
    } },
)

/** Select the credential-free scoped draft before any UI is rendered, not after an effect. */
@Composable
fun SchedulePage(onNote: (String, Boolean) -> Unit, onRequireAuth: (String) -> Unit,
                 onValChanged: (String) -> Unit) {
    val identity = currentScheduleScope()
    val state = scheduleScreens.adopt(identity)
    if (state == null) {
        Text("还没有登录：登录后可查看日程", color = MaterialTheme.colorScheme.error)
        return
    }
    key(state.scope) { ScheduleContent(state, onNote, onRequireAuth, onValChanged) }
}

@Composable
private fun ScheduleContent(state: ScheduleScreenState, onNote: (String, Boolean) -> Unit,
                            onRequireAuth: (String) -> Unit, onValChanged: (String) -> Unit) {
    val scope = rememberCoroutineScope()
    val host = remember(state) { ScheduleHost(state.scope) }
    val draft = state.draft
    DisposableEffect(host) {
        draft.mount(host)
        state.askDay = null
        onDispose {
            if (draft.mounted(host, currentScheduleScope())) state.askDay = null
            draft.unmount(host)
        }
    }
    fun mounted() = draft.mounted(host, currentScheduleScope())
    fun reportValue() {
        if (mounted()) onValChanged(state.snapshot.label)
    }

    // A started read already captured its target day and draft revision.
    fun fetch(ticket: ScheduleReadTicket) {
        state.editing = -1; state.isNew = false; state.askDay = null
        scope.launch {
            fun current() = draft.readCurrent(ticket, currentScheduleScope())
            try {
                val data = scheduleRepository.read(ticket, ::current) ?: return@launch
                if (draft.applyRead(ticket, currentScheduleScope(), data)) {
                    val month = ScheduleBoard.monthOf(data.day)
                    if (month != null) { state.viewYear = month[0]; state.viewMonth = month[1] }
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                val unauthorized = e is ApiException && e.status == 401
                val detail = if (unauthorized) "还没有登录：登录后可查看日程" else e.message ?: ""
                if (draft.failRead(ticket, currentScheduleScope(), detail) && unauthorized) {
                    onNote(detail, true); onRequireAuth("login")
                }
            } finally {
                if (draft.finishRead(ticket, currentScheduleScope())) reportValue()
            }
        }
    }

    fun followNavigation(action: ScheduleNavigation) {
        when (action) {
            ScheduleNavigation.Keep -> Unit
            is ScheduleNavigation.Confirm -> state.askDay = action.ticket
            is ScheduleNavigation.Read -> fetch(action.ticket)
        }
    }

    fun load(target: String?) {
        followNavigation(draft.navigate(host, currentScheduleScope(), target))
    }

    /** 翻月 / 翻年（delta 以月为单位，±12 就是年）。只导航、不写服务端。 */
    fun moveMonth(delta: Int) {
        if (!mounted()) return
        val anchor = ScheduleBoard.monthOf(state.snapshot.today) ?: return
        val m = ScheduleBoard.shiftMonth(state.viewYear, state.viewMonth, delta)
        if (ScheduleBoard.monthIndex(m[0], m[1])
            < ScheduleBoard.monthIndex(anchor[0], anchor[1])) return
        state.viewYear = m[0]
        state.viewMonth = m[1]
    }

    fun save(day: String, structure: Long) {
        // The rendered day/structure must still match; the payload is the current live draft.
        val ticket = draft.beginSave(host, currentScheduleScope(), day, structure) ?: return
        scope.launch {
            fun current() = draft.saveCurrent(ticket, currentScheduleScope())
            try {
                val data = scheduleRepository.save(ticket, ::current) ?: return@launch
                val applied = draft.applySave(ticket, currentScheduleScope(), data)
                if (applied?.replacedDraft == true) {
                    // A server normalized replacement invalidates old editor callbacks.
                    state.editing = -1; state.isNew = false
                }
            } catch (e: CancellationException) {
                draft.failSave(ticket, currentScheduleScope(), SCHEDULE_UNKNOWN_SAVE)
                throw e
            } catch (e: Exception) {
                val unauthorized = e is ApiException && e.status == 401
                val detail = if (unauthorized) "还没有登录：登录后可保存日程" else e.message ?: ""
                if (draft.failSave(ticket, currentScheduleScope(), detail) && unauthorized) {
                    onNote(detail, true); onRequireAuth("login")
                }
            } finally {
                if (draft.finishSave(ticket, currentScheduleScope())) reportValue()
            }
        }
    }

    LaunchedEffect(host) {
        if (mounted()) {
            if (state.snapshot.day.isEmpty()) load(null)
            else reportValue()
        }
    }

    val snapshot = state.snapshot
    val dirty = snapshot.dirty
    val today = snapshot.today
    val day = snapshot.day
    val structure = snapshot.structure

    fun canEdit() = draft.canEdit(host, currentScheduleScope(), day, structure)
    fun edit(structural: Boolean = false, change: (List<SchedItem>) -> List<SchedItem>): Boolean =
        draft.edit(host, currentScheduleScope(), day, structure, structural, change)
    fun canEditRow(index: Int) = canEdit() && index in state.snapshot.items.indices

    val firstReveal = !state.animated && snapshot.items.isNotEmpty()
    LaunchedEffect(host, firstReveal) {
        if (!firstReveal || !mounted()) return@LaunchedEffect
        delay((state.snapshot.items.size * 40).coerceAtMost(200).toLong() + 120)
        if (mounted()) state.animated = true
    }

    // 换天确认也绑定原来的日子和草稿版本：答复后有新修改，不静默丢掉。
    state.askDay?.let { pending ->
        AlertDialog(
            onDismissRequest = { if (mounted()) state.askDay = null },
            text = { Text(SWITCH_DAY_ASK) },
            confirmButton = {
                TextButton(onClick = {
                    if (mounted() && state.askDay === pending) {
                        state.askDay = null
                        followNavigation(draft.confirm(host, currentScheduleScope(), pending))
                    }
                }) { Text("确定切换") }
            },
            dismissButton = {
                TextButton(onClick = { if (mounted()) state.askDay = null }) { Text("留下保存") }
            },
        )
    }

    SchedPanel(
        head = {
            Row(verticalAlignment = Alignment.Bottom,
                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("日程", style = MaterialTheme.typography.titleMedium,
                    color = MaterialTheme.colorScheme.onSurface)
                if (day.isNotEmpty()) {
                    Text(ScheduleBoard.dayLabel(day, today),
                        style = MaterialTheme.typography.bodySmall,
                        color = text3Color(),
                        modifier = Modifier.padding(bottom = 2.dp))
                }
            }
            Spacer(Modifier.height(2.dp))
            Text("「今天」取服务端日期", style = MaterialTheme.typography.bodySmall,
                color = text3Color())
        },
        calendar = {
            val floor = if (today.isEmpty()) -1 else (ScheduleBoard.monthOf(today)
                ?.let { ScheduleBoard.monthIndex(it[0], it[1]) } ?: -1)
            val at = ScheduleBoard.monthIndex(state.viewYear, state.viewMonth)
            Row(Modifier.fillMaxWidth().padding(start = 8.dp, end = 8.dp, top = 6.dp, bottom = 6.dp),
                verticalAlignment = Alignment.CenterVertically) {
                CalNav(FenverIcon.ChevronDoubleLeft, "上一年", floor < 0 || at - 12 < floor) { moveMonth(-12) }
                CalNav(FenverIcon.ChevronLeft, "上个月", floor < 0 || at <= floor) { moveMonth(-1) }
                Text(if (floor < 0) "" else ScheduleBoard.monthTitle(
                    state.viewYear, state.viewMonth),
                    style = MaterialTheme.typography.titleMedium,
                    color = MaterialTheme.colorScheme.onSurface,
                    textAlign = TextAlign.Center, modifier = Modifier.weight(1f))
                CalNav(FenverIcon.ChevronRight, "下个月", floor < 0) { moveMonth(1) }
                CalNav(FenverIcon.ChevronDoubleRight, "下一年", floor < 0) { moveMonth(12) }
            }
            Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp)) {
                for (w in ScheduleBoard.WEEK_HEAD) {
                    Text(w, style = MaterialTheme.typography.labelSmall, color = text3Color(),
                        textAlign = TextAlign.Center, modifier = Modifier.weight(1f))
                }
            }
            // 锚点还没回来（或返回了坏日期）时整片格子不渲染 —— 与网页 `if (sched.today)` 同一件事。
            if (floor >= 0) {
                for (week in ScheduleBoard.monthCells(state.viewYear, state.viewMonth)
                        .toList().chunked(7)) {
                    Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp)) {
                        for (iso in week) {
                            if (iso.isEmpty()) Spacer(Modifier.weight(1f).height(44.dp))
                            else CalCell(iso = iso, today = today,
                                has = snapshot.days.contains(iso), sel = iso == day,
                                enabled = !snapshot.loading && !snapshot.saving,
                                retrySelected = snapshot.error.isNotEmpty(),
                                modifier = Modifier.weight(1f),
                                onClick = { if (iso != day || snapshot.error.isNotEmpty()) load(iso) })
                        }
                    }
                }
            }
        },
        error = snapshot.error,
        body = {
            if (snapshot.error.isNotEmpty()) {
                // 错误态与空态严格互斥：有 detail 就只给错误条，清单区整块收起（R3-AC-2）。
            } else if (snapshot.items.isEmpty() && snapshot.day.isEmpty()) {
                // 首屏连锚点都没有时才留白，包含 GET 尚未启动的第一帧：还没见过任何一天，
                // 说什么都算瞎猜。换天不在这里——上一天也是空的时候，藏掉空态就是
                // 用户看到的"先闪一帧空白"（2026-09-28 真机反馈），所以下面空态在途时置灰留着。
                Spacer(Modifier.height(28.dp))
            } else if (snapshot.items.isEmpty()) {
                Column(Modifier.fillMaxWidth().alpha(if (snapshot.loading) 0.55f else 1f)
                    .padding(horizontal = 16.dp, vertical = 34.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    FenverIcon(FenverIcon.Schedule, text3Color(),
                        Modifier.size(24.dp).alpha(0.8f))
                    Text("这天还没有安排", style = MaterialTheme.typography.bodyMedium,
                        color = text3Color(), textAlign = TextAlign.Center)
                    Text("点下面「添加一项」记下第一件",
                        style = MaterialTheme.typography.bodyMedium,
                        color = text3Color(), textAlign = TextAlign.Center)
                }
            } else {
                // 换天在途时清单不再整块消失：旧内容置灰禁点地留着，新数据回来整体替换
                //（以前这里就是"闪一下"的那一帧空面板；网页 .busy 同一口径）。
                val busy = snapshot.loading
                Column(Modifier.fillMaxWidth().alpha(if (busy) 0.55f else 1f)) {
                    Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 16.dp,
                        top = 22.dp, bottom = 8.dp),
                        horizontalArrangement = Arrangement.SpaceBetween) {
                        Text(ScheduleBoard.groupTitle(day, today),
                            style = MaterialTheme.typography.bodySmall, color = text3Color())
                        Text(ScheduleBoard.countText(snapshot.items.size,
                            snapshot.items.count { it.done }),
                            style = MaterialTheme.typography.bodySmall, color = text3Color(),
                            modifier = Modifier.alpha(0.75f))
                    }
                    snapshot.items.forEachIndexed { index, item ->
                        Staggered(index, animate = firstReveal) {
                            key(day, structure, index) {
                                ItemRow(item = item,
                                    editing = state.editing == index,
                                    interactive = !busy,
                                    onLive = { t, a ->
                                        if (canEditRow(index) && state.editing == index) edit {
                                            it.toMutableList().also { rows ->
                                                rows[index] = rows[index].copy(text = t, at = a)
                                            }
                                        }
                                    },
                                    onToggle = {
                                        if (canEditRow(index)) edit {
                                            it.toMutableList().also { rows ->
                                                rows[index] = rows[index].copy(done = !rows[index].done)
                                            }
                                        }
                                    },
                                    onStartEdit = {
                                        if (canEditRow(index)) {
                                            state.editing = index; state.isNew = false
                                        }
                                    },
                                    onDelete = {
                                        if (canEditRow(index) && edit(structural = true) {
                                                it.filterIndexed { i, _ -> i != index }
                                            }) {
                                            if (state.editing == index) {
                                                state.editing = -1; state.isNew = false
                                            } else if (state.editing > index) {
                                                state.editing--
                                            }
                                        }
                                    },
                                    onCommit = { text, at ->
                                        if (canEditRow(index) && state.editing == index) {
                                            if (text.isBlank()) {
                                                if (state.isNew) edit(structural = true) {
                                                    it.filterIndexed { i, _ -> i != index }
                                                }
                                            } else edit {
                                                it.toMutableList().also { rows ->
                                                    rows[index] = rows[index].copy(text = text.trim(), at = at.trim())
                                                }
                                            }
                                            state.editing = -1; state.isNew = false
                                        }
                                    },
                                    onCancel = {
                                        if (canEditRow(index) && state.editing == index) {
                                            if (state.isNew) edit(structural = true) {
                                                it.filterIndexed { i, _ -> i != index }
                                            }
                                            state.editing = -1; state.isNew = false
                                        }
                                    })
                            }
                        }
                    }
                }
            }
        },
        addLabel = "添加一项",
        onAdd = {
            if (edit(structural = true) { it + SchedItem("", "", false) }) {
                state.editing = state.snapshot.items.size - 1
                state.isNew = true
            }
        },
        dirty = dirty,
        saving = snapshot.saving,
        canSave = !snapshot.loading && day.isNotEmpty(),
        savedTick = snapshot.savedTick,
        onSave = { save(day, structure) },
    )
}

/** 面板外壳：surface 底 + 1px 发丝线 + 16 圆角，不再有玻璃底、模糊与阴影。 */
@Composable
private fun SchedPanel(head: @Composable () -> Unit, calendar: @Composable () -> Unit,
                       error: String, body: @Composable () -> Unit, addLabel: String,
                       onAdd: () -> Unit, dirty: Boolean, saving: Boolean, canSave: Boolean,
                       savedTick: Int, onSave: () -> Unit) {
    FenverSurface(
        modifier = Modifier.fillMaxWidth(),
        color = MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
        shape = RoundedCornerShape(16.dp),
    ) {
        Column(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(start = 16.dp, end = 16.dp, top = 16.dp, bottom = 10.dp)) {
                head()
            }
            calendar()
            if (error.isNotEmpty()) {
                Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 16.dp, bottom = 14.dp)
                    .clip(RoundedCornerShape(12.dp))
                    .background(MaterialTheme.colorScheme.error.copy(alpha = 0.08f))
                    .border(1.dp, MaterialTheme.colorScheme.error.copy(alpha = 0.25f),
                        RoundedCornerShape(12.dp))
                    .padding(horizontal = 12.dp, vertical = 10.dp)) {
                    Text("⚠ " + error, style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.error)
                }
            }
            body()
            Box(Modifier.fillMaxWidth().height(1.dp).background(MaterialTheme.colorScheme.outline))
            Row(Modifier.fillMaxWidth().heightIn(min = 54.dp)
                .clickable(onClick = onAdd)
                .padding(horizontal = 16.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                // 「＋」字形换进图标语言：加号一枚 + 原样文案（双端同值判据不动）。
                FenverIcon(FenverIcon.Plus, MaterialTheme.colorScheme.primary,
                    Modifier.size(17.dp))
                Text(addLabel, style = MaterialTheme.typography.bodyMedium,
                    color = text3Color())
            }
            SchedFoot(dirty = dirty, saving = saving, canSave = canSave, savedTick = savedTick, onSave = onSave)
        }
    }
}

/** .cal-nav：翻月/翻年那一排。不可用时只降透明度，位置不动 —— 钮会跳位比看不见更难用。
 *  v0.36.1 图标批：«‹›» 字形换成 FenverIcon 的单/双人字（同一枚也做设置行尾）。 */
@Composable
private fun CalNav(icon: FenverIcon, label: String, enabled: Boolean, onClick: () -> Unit) {
    Box(Modifier.size(width = 34.dp, height = 30.dp).clip(RoundedCornerShape(10.dp))
        .alpha(if (enabled) 1f else 0.3f)
        .then(if (enabled) Modifier.clickable(onClick = onClick) else Modifier.focusable())
        .semantics { contentDescription = label },
        contentAlignment = Alignment.Center) {
        FenverIcon(icon, MaterialTheme.colorScheme.onSurfaceVariant, Modifier.size(16.dp))
    }
}

/** .calcell：月历里的一格。今天填主色，选中描主色 + 软底，有安排带一颗点；
 *  今天以前的日子 disabled —— 日程是"往后的事"，把已经过去的一天点开编辑没有意义。
 */
@Composable
private fun CalCell(iso: String, today: String, has: Boolean, sel: Boolean,
                    enabled: Boolean, retrySelected: Boolean, modifier: Modifier = Modifier, onClick: () -> Unit) {
    val past = ScheduleBoard.isBefore(iso, today)
    val clickable = enabled && !past && (!sel || retrySelected)
    val isToday = ScheduleBoard.isToday(iso, today)
    Column(modifier.height(44.dp)
        .clip(RoundedCornerShape(12.dp))
        .background(if (sel) MaterialTheme.colorScheme.primaryContainer else Color.Transparent,
            RoundedCornerShape(12.dp))
        .border(1.dp, if (sel) MaterialTheme.colorScheme.primary else Color.Transparent,
            RoundedCornerShape(12.dp))
        .then(if (clickable) Modifier.clickable(onClick = onClick) else Modifier.focusable())
        .alpha(if (past) 0.45f else 1f)
        .semantics { contentDescription = ScheduleBoard.cellLabel(iso, has) },
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center) {
        Box(Modifier.size(26.dp).clip(CircleShape)
            .background(if (isToday) MaterialTheme.colorScheme.primary else Color.Transparent,
                CircleShape),
            contentAlignment = Alignment.Center) {
            Text(ScheduleBoard.dayNumber(iso), fontSize = 14.sp,
                fontWeight = FontWeight.SemiBold,
                color = if (isToday) MaterialTheme.colorScheme.onPrimary
                else MaterialTheme.colorScheme.onSurfaceVariant)
        }
        Box(Modifier.padding(top = 3.dp).size(4.dp).clip(CircleShape)
            .background(when {
                !has -> Color.Transparent
                else -> MaterialTheme.colorScheme.primary
            }, CircleShape))
    }
}

/** 条目行：勾选 + 正文 + 时间角标 + 操作（.op 在触摸端常显）。`interactive=false` = 在途加载，全部禁点。 */
@Composable
private fun ItemRow(item: SchedItem, editing: Boolean, interactive: Boolean,
                    onLive: (String, String) -> Unit, onToggle: () -> Unit,
                    onStartEdit: () -> Unit, onDelete: () -> Unit,
                    onCommit: (String, String) -> Unit, onCancel: () -> Unit) {
    Column(Modifier.fillMaxWidth()) {
        // 网页 `.item { border-top: 1px solid var(--line) }`：Compose 没有单边边框，
        // 用一条 1dp 的线做同一件事（清单区第一行也带线，与网页一致）。
        Box(Modifier.fillMaxWidth().height(1.dp).background(MaterialTheme.colorScheme.outline))
        if (editing) {
            EditRow(item = item, onLive = onLive, onCommit = onCommit, onCancel = onCancel)
        } else {
            Row(Modifier.fillMaxWidth().heightIn(min = 54.dp)
                .padding(horizontal = 16.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Box(Modifier.size(20.dp).clip(RoundedCornerShape(6.dp))
                    .border(1.5.dp, if (item.done) MaterialTheme.colorScheme.primary
                    else text3Color(), RoundedCornerShape(6.dp))
                    .background(if (item.done) MaterialTheme.colorScheme.primary
                    else androidx.compose.ui.graphics.Color.Transparent,
                        RoundedCornerShape(6.dp))
                    .clickable(enabled = interactive, onClick = onToggle),
                    contentAlignment = Alignment.Center) {
                    if (item.done) FenverIcon(FenverIcon.Check,
                        MaterialTheme.colorScheme.onPrimary, Modifier.size(14.dp))
                }
                Text(item.text, style = MaterialTheme.typography.bodyMedium,
                    color = if (item.done) text3Color()
                    else MaterialTheme.colorScheme.onSurface,
                    textDecoration = if (item.done) androidx.compose.ui.text.style.TextDecoration.LineThrough
                    else null,
                    modifier = Modifier.weight(1f))
                Text(if (item.at.isEmpty()) ScheduleBoard.NO_TIME else item.at,
                    fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant,
                    fontFamily = FontFamily.Monospace,
                    modifier = Modifier.alpha(if (item.at.isEmpty()) 0f else 1f)
                        .border(1.dp, MaterialTheme.colorScheme.outline, RoundedCornerShape(999.dp))
                        .background(MaterialTheme.colorScheme.surfaceVariant,
                            RoundedCornerShape(999.dp))
                        .padding(horizontal = 10.dp, vertical = 3.dp))
                Box(Modifier.clip(CircleShape).clickable(enabled = interactive,
                        onClick = onStartEdit)
                        .padding(horizontal = 6.dp, vertical = 4.dp)) {
                    FenverIcon(FenverIcon.Edit, text3Color(), Modifier.size(16.dp))
                }
                Box(Modifier.clip(CircleShape).clickable(enabled = interactive,
                        onClick = onDelete)
                        .padding(horizontal = 6.dp, vertical = 4.dp)) {
                    FenverIcon(FenverIcon.Trash, text3Color(), Modifier.size(16.dp))
                }
            }
        }
    }
}

/** "HH:MM" → (时, 分)；坏值一律回落到 09:00，与网页 input[type=time] 的空值起点同一思路。 */
private fun parseHm(s: String): Pair<Int, Int> {
    val m = Regex("^(\\d{1,2}):(\\d{2})$").find(s) ?: return 9 to 0
    val h = m.groupValues[1].toIntOrNull() ?: return 9 to 0
    val mi = m.groupValues[2].toIntOrNull() ?: return 9 to 0
    return if (h in 0..23 && mi in 0..59) h to mi else 9 to 0
}

/** .edit-box 两格：正文手输且**实时写回草稿**；时间不手输，点开上下滚轮
 *  （时/分两列，拖动选数），写回的一律是 HH:MM 或空
 *  （2026-09-28 真机反馈第 3 条：M3 表盘在手机上难用，换成滚轮更顺手）。 */
@Composable
private fun EditRow(item: SchedItem, onLive: (String, String) -> Unit,
                    onCommit: (String, String) -> Unit, onCancel: () -> Unit) {
    var text by remember { mutableStateOf(item.text) }
    var at by remember { mutableStateOf(item.at) }
    var textFocused by remember { mutableStateOf(false) }
    var picking by remember { mutableStateOf(false) }
    val keyboard = LocalSoftwareKeyboardController.current
    val focusReq = remember { FocusRequester() }
    LaunchedEffect(Unit) { runCatching { focusReq.requestFocus() } }
    fun commit() {
        keyboard?.hide()
        onCommit(text, at)
    }
    fun esc(e: androidx.compose.ui.input.key.KeyEvent): Boolean {
        if (e.type == KeyEventType.KeyDown && e.key == Key.Escape) { onCancel(); return true }
        return false
    }
    fun setTime(v: String) { at = v; onLive(text, v) }
    // 走开才收：弹窗会抢焦点，但行不能先关——关了选出来的时间就没地方落了，
    // 所以 picking 在途时这一路闸住（网页那一份是 activeElement 判焦点，同一件事）。
    LaunchedEffect(textFocused, picking) {
        if (textFocused || picking) return@LaunchedEffect
        delay(120)
        if (!textFocused && !picking) commit()
    }
    Row(Modifier.fillMaxWidth().heightIn(min = 54.dp)
        .padding(horizontal = 16.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        BasicTextField(
            value = text, onValueChange = { text = it; onLive(it, at) },
            singleLine = true,
            textStyle = TextStyle(fontSize = 15.sp, color = MaterialTheme.colorScheme.onSurface),
            cursorBrush = SolidColor(MaterialTheme.colorScheme.primary),
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
            keyboardActions = KeyboardActions(onDone = { commit() }),
            modifier = Modifier.weight(1f).focusRequester(focusReq)
                .onPreviewKeyEvent { esc(it) }
                .onFocusEvent { textFocused = it.isFocused }
                .border(1.dp, MaterialTheme.colorScheme.primary, RoundedCornerShape(10.dp))
                .background(MaterialTheme.colorScheme.surface, RoundedCornerShape(10.dp)),
            decorationBox = { inner ->
                Box(Modifier.padding(horizontal = 12.dp, vertical = 9.dp)) {
                    if (text.isEmpty()) Text("要做什么", fontSize = 15.sp, color = text3Color())
                    inner()
                }
            }
        )
        Box(Modifier.width(74.dp).heightIn(min = 38.dp)
            .clip(RoundedCornerShape(10.dp))
            .border(1.dp, MaterialTheme.colorScheme.primary, RoundedCornerShape(10.dp))
            .background(MaterialTheme.colorScheme.surface, RoundedCornerShape(10.dp))
            .clickable { picking = true }
            .semantics { contentDescription = "选择时间" },
            contentAlignment = Alignment.Center) {
            Text(if (at.isEmpty()) ScheduleBoard.TIME_PLACEHOLDER else at,
                fontSize = 15.sp, fontFamily = FontFamily.Monospace, letterSpacing = 0.4.sp,
                color = if (at.isEmpty()) text3Color() else MaterialTheme.colorScheme.onSurface)
        }
    }
    if (picking) {
        val (h0, m0) = parseHm(at)
        var wh by remember { mutableStateOf(h0) }
        var wm by remember { mutableStateOf(m0) }
        AlertDialog(onDismissRequest = { picking = false },
            confirmButton = {
                TextButton(onClick = {
                    picking = false
                    setTime("%02d:%02d".format(wh, wm))
                }) { Text("确定") }
            },
            dismissButton = {
                TextButton(onClick = { picking = false; setTime("") }) { Text("清除") }
            },
            text = {
                Row(Modifier.fillMaxWidth().padding(vertical = 4.dp),
                    horizontalArrangement = Arrangement.Center,
                    verticalAlignment = Alignment.CenterVertically) {
                    WheelColumn(count = 24, value = wh, onSelect = { wh = it })
                    Text(":", fontSize = 20.sp, fontWeight = FontWeight.SemiBold,
                        color = MaterialTheme.colorScheme.onSurface,
                        modifier = Modifier.padding(horizontal = 8.dp))
                    WheelColumn(count = 60, value = wm, onSelect = { wm = it })
                }
            })
    }
}

/** 上下滚轮的一列：5 行窗口、正中是当前值；按住上下拖就换数，到头停住不循环。
 *  不用平台 NumberPicker：它的配色跟着系统主题走，在我们这层深色弹窗里会糊成一片；
 *  纯 Compose 自己画，颜色全部走 colorScheme，双端主题一致性由现有令牌保证。 */
@Composable
private fun WheelColumn(count: Int, value: Int, onSelect: (Int) -> Unit) {
    val itemH = 34.dp
    val scheme = MaterialTheme.colorScheme
    // 拖动起点必须在整段手势里钉死：value 每变一次都会重组，闭包直接捕获它
    // 会把起点越拖越远；rememberUpdatedState 让 down 那一刻才读最新值。
    val latest by rememberUpdatedState(value)
    Column(Modifier.width(64.dp).height(itemH * 5)
        .clip(RoundedCornerShape(10.dp))
        .background(scheme.surfaceVariant)
        .pointerInput(count) {
            awaitEachGesture {
                val down = awaitFirstDown(requireUnconsumed = false)
                val startY = down.position.y
                val startV = latest
                val px = itemH.toPx()
                while (true) {
                    val ev = awaitPointerEvent()
                    val c = ev.changes.firstOrNull { it.id == down.id } ?: break
                    if (!c.pressed) break
                    val steps = ((startY - c.position.y) / px).roundToInt()
                    onSelect((startV + steps).coerceIn(0, count - 1))
                }
            }
        }, horizontalAlignment = Alignment.CenterHorizontally) {
        for (off in -2..2) {
            val v = value + off
            Box(Modifier.height(itemH).fillMaxWidth(), contentAlignment = Alignment.Center) {
                if (v in 0 until count) Text("%02d".format(v),
                    fontSize = if (off == 0) 19.sp else 14.sp,
                    fontWeight = if (off == 0) FontWeight.SemiBold else FontWeight.Normal,
                    color = if (off == 0) scheme.onSurface
                        else scheme.onSurfaceVariant.copy(
                            alpha = if (off == 1 || off == -1) 0.75f else 0.4f))
            }
        }
    }
}

/** 逐行进场：40ms 一档、最多 200ms，与网页 nth-child 的 delay 表同一组数值。
 *  v0.36.1：animate=false（重进这一页、同身份已有数据）时初值直接是"已显示"——
 *  不再从透明起算，也就不再重播入场；进场只属于该身份第一次拿到清单那一次。 */
@Composable
private fun Staggered(index: Int, animate: Boolean, content: @Composable () -> Unit) {
    var shown by remember { mutableStateOf(!animate) }
    LaunchedEffect(Unit) {
        if (shown) return@LaunchedEffect
        delay((index * 40).coerceAtMost(200).toLong())
        shown = true
    }
    Column(Modifier.alpha(if (shown) 1f else 0f)
        .offset(y = if (shown) 0.dp else 6.dp)) { content() }
}

/** .sched-foot：dirty 提示 + 「保存」。与清单区用一条上边线切开，同一张 surface。 */
@Composable
private fun SchedFoot(dirty: Boolean, saving: Boolean, canSave: Boolean, savedTick: Int, onSave: () -> Unit) {
    var savedFlash by remember { mutableStateOf(false) }
    LaunchedEffect(savedTick) {
        if (savedTick > 0) {
            savedFlash = true
            delay(1600)
            savedFlash = false
        }
    }
    Row(Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surface)
        .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween) {
        if (savedFlash && !dirty) {
            Text("已保存", fontSize = 12.5.sp, letterSpacing = 0.4.sp,
                color = MaterialTheme.colorScheme.primary)
        } else {
            // 双端同文案合同（test_schedule_ui_contract SHARED_COPY）：这句连「● 」前缀
            // 一起与网页逐字同值——它是正文状态记号，不是本轮收口的图标位。
            Text(if (dirty) "● 有未保存修改 · 保存将整日替换" else "尚无修改",
                fontSize = 12.5.sp, letterSpacing = 0.4.sp,
                color = if (dirty) MaterialTheme.colorScheme.primary else text3Color())
        }
        val enabled = dirty && !saving && canSave
        FenverButton(
            text = if (saving) "保存中…" else "保存",
            onClick = onSave,
            kind = FenverButtonKind.Primary,
            enabled = enabled,
            modifier = Modifier.width(104.dp),
        )
    }
}
