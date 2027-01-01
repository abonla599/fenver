package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlin.coroutines.coroutineContext
import kotlinx.coroutines.launch
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import xyz.fenever.assistant.nativeapp.SessionSearchReply
import xyz.fenever.assistant.nativeapp.SessionSummary

/* 左侧会话抽屉：surface 全高面板，品牌行 + 导航 + 搜索 + 按日分组的会话 + 底部设置/新对话。
 * tick 每次拉开 ++ 以重拉清单（不在这里做缓存）；
 * 非活动行没有删除钮，长按兜底；活动行才露「×」。 */
@OptIn(androidx.compose.foundation.ExperimentalFoundationApi::class)
@Composable
internal fun SessionDrawer(tick: Int, currentId: String, currentTitle: String, sessions: List<SessionSummary>,
                  onNewChat: () -> Unit, onOpen: (String) -> Unit,
                  onMemory: () -> Unit, onTasks: () -> Unit, onSettings: () -> Unit,
                  onModelService: () -> Unit, hostCurrent: () -> Boolean,
                  onPrepareDelete: (String) -> SessionDeleteIntent?,
                  deleteIntentCurrent: (SessionDeleteIntent) -> Boolean,
                  onCancelDelete: (SessionDeleteIntent) -> Unit,
                  onDeleteConfirmed: suspend (SessionDeleteIntent) -> String?,
                  onRefreshSessions: suspend () -> String?,
                  searchIdentity: RenewalIdentity, onSearchContent: suspend (String) -> SessionSearchReply,
                  archiveOpened: Boolean, archiveCurrent: () -> Boolean,
                  onReadArchive: suspend () -> Set<String>,
                  onWriteArchive: suspend (String, Boolean) -> Unit,
                  onClose: () -> Unit) {
    val scope = rememberCoroutineScope()
    var loading by remember { mutableStateOf(sessions.isEmpty()) }
    var error by remember { mutableStateOf<String?>(null) }
    var search by remember { mutableStateOf("") }
    // A different query, drawer opening or account gets a fresh result slot.
    // A cancelled/late request cannot publish into the new slot.
    var remoteSearch by remember(searchIdentity, tick, search) { mutableStateOf<SessionSearchReply?>(null) }
    var searchUnavailable by remember(searchIdentity, tick, search) { mutableStateOf(false) }
    LaunchedEffect(searchIdentity, tick, search) {
        val query = search.trim()
        if (query.isEmpty() || !hostCurrent()) return@LaunchedEffect
        if (query.length > 128) { searchUnavailable = true; return@LaunchedEffect }
        delay(350)
        if (!hostCurrent()) return@LaunchedEffect
        try {
            val reply = onSearchContent(query)
            if (hostCurrent() && search.trim() == query) remoteSearch = reply
        } catch (cancel: CancellationException) {
            throw cancel
        } catch (_: Exception) {
            if (hostCurrent() && search.trim() == query) searchUnavailable = true
        }
    }
    var pendingDelete by remember { mutableStateOf<SessionDeleteIntent?>(null) }

    // Opening/closing or switching accounts retires the previous catalogue.
    // A mutation stays busy across drawer re-open until its one-shot result returns.
    var archive by remember(searchIdentity) { mutableStateOf(SessionArchiveDrawerState()) }
    var archivedOnly by remember(searchIdentity, tick) { mutableStateOf(false) }
    var archiveNotice by remember(searchIdentity, tick) { mutableStateOf<String?>(null) }
    var archiveMenu by remember(searchIdentity, tick) { mutableStateOf<Pair<String, Boolean>?>(null) }
    val archiveBusy = archive.mutation != null
    LaunchedEffect(searchIdentity, tick, archiveOpened, archiveBusy) {
        if (!archiveOpened) {
            archiveMenu = null
            archive = archive.leave()
            return@LaunchedEffect
        }
        if (tick == 0 || !archiveCurrent()) return@LaunchedEffect
        archive = archive.enter(tick)
        if (archiveBusy) return@LaunchedEffect
        val ticket = ArchiveReadTicket(tick)
        archive = archive.beginRead(ticket)
        try {
            val ids = onReadArchive()
            coroutineContext.ensureActive()
            if (archiveCurrent()) archive = archive.finishRead(ticket, ids)
        } catch (cancel: CancellationException) {
            throw cancel
        } catch (_: Exception) {
            if (archiveCurrent()) archive = archive.finishRead(ticket, null)
        }
    }
    val confirmedArchive = archive.known(tick)


    // Render the mounted catalog directly; refresh does not own another list.
    LaunchedEffect(tick) {
        if (tick == 0) return@LaunchedEffect
        loading = sessions.isEmpty()
        val result = onRefreshSessions()
        if (hostCurrent()) { error = result; loading = false }
    }

    val kw = search.trim().lowercase()
    // v0.36.1：分组（每行一次 SimpleDateFormat 日期运算）从前挂在每次重组上——
    // 抽屉里任何状态一变就整表重分一遍。现在分组只认 sessions（remember(sessions)），
    // 搜索只在已分好的组内做过滤：每敲一个字不再重建格式化器、不再重算全表日期差。
    val groupedListAll = remember(sessions) {
        LinkedHashMap<String, MutableList<SessionSummary>>().apply {
            sessions.forEach { s ->
                getOrPut(groupOf(s.created_at)) { mutableListOf() }.add(s)
            }
        }
    }
    val remoteIds = remoteSearch?.sessions?.map { it.session_id }?.toSet().orEmpty()
    val catalogIds = sessions.map { it.session_id }.toSet()
    val missingCatalog = remoteIds.any { it !in catalogIds }
    val completeSearch = remoteSearch?.complete == true && !missingCatalog
    val matches = { s: SessionSummary ->
        val titleMatches = s.title.lowercase().contains(kw) || s.session_id.lowercase().contains(kw)
        kw.isEmpty() || s.session_id in remoteIds ||
            (remoteSearch?.complete != true && titleMatches)
    }
    val groupedList = if (kw.isEmpty() && confirmedArchive == null) groupedListAll
    else LinkedHashMap<String, MutableList<SessionSummary>>().apply {
        groupedListAll.forEach { (label, list) ->
            val f = list.filter { item ->
                matches(item) && archive.visible(tick, item.session_id, kw.isNotEmpty(), archivedOnly)
            }
            if (f.isNotEmpty()) put(label, f.toMutableList())
        }
    }
    val visibleCount = groupedList.values.sumOf { it.size }

    val screenW = LocalConfiguration.current.screenWidthDp.dp
    val drawerW = minOf(screenW * 0.86f, 320.dp)
    val scheme = MaterialTheme.colorScheme
    val drawerShape = RoundedCornerShape(topEnd = 24.dp, bottomEnd = 24.dp)

    FenverSurface(
        modifier = Modifier.width(drawerW).fillMaxHeight().shadow(8.dp, drawerShape, clip = false),
        color = scheme.surface,
        border = null,
        shape = drawerShape,
        contentPadding = PaddingValues(0.dp),
    ) {
        // Only interactive content avoids status/navigation bars, cutouts and IME.
        // The surface and its rounded corners still fill the actual window behind them.
        // The footer stays outside the weighted list and above navigation/keyboard.
        Column(Modifier.fillMaxSize().safeDrawingPadding()) {
            Row(Modifier.fillMaxWidth().heightIn(min = 64.dp)
                .padding(start = 18.dp, end = 8.dp),
                verticalAlignment = Alignment.CenterVertically) {
                xyz.fenever.assistant.nativeapp.theme.AiBrandMark(32)
                Spacer(Modifier.width(10.dp))
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    BrandText("Fenver", 20)
                    // The chat header stays one line; the real session title remains
                    // visible here even when history is searched or scrolled.
                    Text(currentTitle, style = MaterialTheme.typography.bodySmall,
                        color = scheme.onSurface, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
                FenverTopBarAction(onClose) {
                    FenverIcon(FenverIcon.Close,
                        scheme.onSurfaceVariant, Modifier.size(18.dp)
                            .semantics { contentDescription = "关闭侧栏" })
                }
            }

            LazyColumn(Modifier.fillMaxWidth().weight(1f, fill = true),
                contentPadding = PaddingValues(bottom = 4.dp)) {
                item(key = "drawer-navigation") {
                    Column(Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 4.dp),
                        verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        DrawerNav(FenverIcon.ModelService, "模型服务", onModelService)
                        DrawerNav(FenverIcon.Memory, "长期记忆", onMemory)
                        DrawerNav(FenverIcon.StepDone, "任务中心", onTasks)
                    }
                }
                item(key = "drawer-search") {
                    FenverTextField(
                        value = search,
                        onValueChange = { search = it },
                        placeholder = "搜索会话标题或正文",
                        placeholderColor = xyz.fenever.assistant.nativeapp.theme.text3Color(),
                        modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 6.dp),
                        imeAction = ImeAction.Search,
                    )
                }
                item(key = "drawer-heading") {
                    Text("会话", style = MaterialTheme.typography.labelLarge,
                        color = scheme.onSurface,
                        modifier = Modifier.fillMaxWidth()
                            .padding(start = 16.dp, end = 16.dp, top = 14.dp, bottom = 4.dp))
                }
                if (confirmedArchive != null && kw.isEmpty()) item(key = "drawer-archive-toggle") {
                    TextButton(onClick = { archivedOnly = !archivedOnly },
                        modifier = Modifier.padding(horizontal = 8.dp)) {
                        Text(if (archivedOnly) "返回会话" else "已归档")
                    }
                }
                if (confirmedArchive == null && archiveOpened && tick != 0) item(key = "drawer-archive-status") {
                    Text(if (archiveBusy || archive.read != null) "正在核对归档，暂显示全部会话"
                        else "归档暂不可用，显示全部会话", fontSize = 12.sp,
                        color = xyz.fenever.assistant.nativeapp.theme.text3Color(),
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp))
                }
                archiveNotice?.let { notice -> item(key = "drawer-archive-notice") {
                    Text(notice, fontSize = 12.sp, color = scheme.onSurface,
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp))
                } }
                // Compose 在组合退出时用这条取消文案结束抽屉的协程；它已经在 catch 里
                // 按 CancellationException 重新抛出。这里再挡一层：任何路径把这条无害的
                // 取消消息写进 error 时都不该长成给用户看的红字。
                val shownError = error?.takeUnless { it.contains("left the composition") }
                if (shownError != null) item {
                    Text(shownError, fontSize = 13.sp, color = MaterialTheme.colorScheme.error,
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp))
                }
                if (kw.isNotEmpty() && !completeSearch) item(key = "drawer-search-status") {
                    Text(when {
                        search.length > 128 -> "正文关键词最多128字，仅显示标题匹配"
                        searchUnavailable -> "正文搜索暂不可用，仅显示标题匹配"
                        missingCatalog -> "部分匹配会话尚未载入，请重新打开会话列表"
                        remoteSearch != null -> "仅显示部分匹配结果"
                        else -> "正在搜索正文，暂显示标题匹配"
                    }, fontSize = 12.sp, color = xyz.fenever.assistant.nativeapp.theme.text3Color(),
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp))
                }
                if (visibleCount == 0) item {
                    // 网页 renderSessions 的空态文案；预取未回来时先说在读取。
                    Text(if (loading && kw.isEmpty()) "正在读取会话…"
                         else if (kw.isNotEmpty() && !completeSearch) "暂未找到匹配会话"
                         else if (kw.isNotEmpty()) "没有匹配的会话"
                         else if (confirmedArchive != null && archivedOnly) "还没有归档会话"
                         else "还没有会话",
                        fontSize = 12.sp,
                        color = xyz.fenever.assistant.nativeapp.theme.text3Color(),
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 10.dp))
                }
                groupedList.forEach { (label, list) ->
                    item {
                        Text(label, style = MaterialTheme.typography.labelMedium,
                            color = xyz.fenever.assistant.nativeapp.theme.text3Color(),
                            modifier = Modifier.fillMaxWidth()
                                .padding(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 4.dp))
                    }
                    items(list, key = { it.session_id }) { s ->
                        SessionDrawerRow(s, active = s.session_id == currentId,
                            archived = confirmedArchive?.contains(s.session_id) == true,
                            onOpen = { onOpen(s.session_id); onClose() },
                            onActions = {
                                if (archiveCurrent() && !archiveBusy) {
                                    if (confirmedArchive == null) pendingDelete = onPrepareDelete(s.session_id)
                                    else archiveMenu = s.session_id to (s.session_id in confirmedArchive)
                                }
                            },
                            onDelete = { pendingDelete = onPrepareDelete(s.session_id) })
                    }
                }
            }

            // 独立底部操作：头像已移到聊天顶栏，设置在左，新对话在右。
            // 两枚固定在列表之外，保留系统安全边距；新对话仅使用原建会话回调。
            Row(Modifier.fillMaxWidth().padding(start = 12.dp, end = 12.dp, top = 4.dp, bottom = 4.dp)
                .heightIn(min = 56.dp), verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                FenverSurface(
                    modifier = Modifier.weight(0.9f),
                    color = scheme.secondaryContainer, border = null, shape = RoundedCornerShape(24.dp),
                    onClick = onSettings,
                ) {
                    Row(Modifier.fillMaxWidth().heightIn(min = 48.dp).padding(horizontal = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp, Alignment.CenterHorizontally)) {
                        FenverIcon(FenverIcon.Settings, scheme.onSecondaryContainer, Modifier.size(22.dp))
                        Text("设置", style = MaterialTheme.typography.labelLarge,
                            color = scheme.onSecondaryContainer, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
                FenverSurface(
                    modifier = Modifier.weight(1.1f),
                    color = scheme.primary, border = null, shape = RoundedCornerShape(24.dp),
                    onClick = onNewChat,
                ) {
                    Row(Modifier.fillMaxWidth().heightIn(min = 48.dp).padding(horizontal = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp, Alignment.CenterHorizontally)) {
                        FenverIcon(FenverIcon.Edit, scheme.onPrimary, Modifier.size(22.dp))
                        Text("新对话", style = MaterialTheme.typography.labelLarge,
                            color = scheme.onPrimary, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
            }
        }
    }

    archiveMenu?.let { (id, wasArchived) ->
        if (archiveOpened && archiveCurrent() && id in catalogIds) AlertDialog(
            onDismissRequest = { archiveMenu = null },
            title = { Text("会话操作") },
            confirmButton = {
                Column {
                    TextButton(enabled = !archiveBusy && confirmedArchive != null &&
                        ((id in confirmedArchive) == wasArchived), onClick = {
                        archiveMenu = null
                        if (archiveCurrent()) {
                            val intent = ArchiveMutation(id, !wasArchived)
                            val next = archive.beginMutation(tick, intent)
                            if (next.mutation === intent) {
                                archive = next
                                archiveNotice = null
                                scope.launch {
                                    try {
                                        onWriteArchive(id, intent.archived)
                                        if (archiveCurrent()) archiveNotice =
                                            if (intent.archived) "已归档" else "已恢复"
                                    } catch (cancel: CancellationException) {
                                        throw cancel
                                    } catch (_: Exception) {
                                        if (archiveCurrent()) archiveNotice = "未能确认操作结果，正在重新核对"
                                    } finally {
                                        // No replay or speculative hiding: refresh real metadata.
                                        archive = archive.finishMutation(intent)
                                    }
                                }
                            }
                        }
                    }) { Text(if (wasArchived) "恢复会话" else "归档会话") }
                    TextButton(onClick = {
                        archiveMenu = null
                        if (archiveCurrent()) pendingDelete = onPrepareDelete(id)
                    }) { Text("删除会话", color = scheme.error) }
                }
            },
            dismissButton = { TextButton(onClick = { archiveMenu = null }) { Text("取消") } },
        )
    }

    pendingDelete?.let { target ->
        fun cancel() {
            onCancelDelete(target)
            pendingDelete = null
        }
        if (deleteIntentCurrent(target)) AlertDialog(
            onDismissRequest = ::cancel,
            title = { Text("删除这个会话？") },
            confirmButton = {
                TextButton(onClick = {
                    pendingDelete = null
                    scope.launch {
                        val result = onDeleteConfirmed(target)
                        if (hostCurrent()) error = result
                    }
                }) { Text("删除", color = MaterialTheme.colorScheme.error) }
            },
            dismissButton = { TextButton(onClick = ::cancel) { Text("取消") } },
        )
    }
}

@Composable
private fun DrawerNav(ico: FenverIcon, label: String, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().heightIn(min = 48.dp)
        .clip(RoundedCornerShape(12.dp))
        .clickable(role = Role.Button, onClick = onClick)
        .padding(horizontal = 12.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Box(Modifier.size(20.dp), contentAlignment = Alignment.Center) {
            FenverIcon(ico, MaterialTheme.colorScheme.onSurfaceVariant, Modifier.size(20.dp))
        }
        Text(label, fontSize = 15.sp, color = MaterialTheme.colorScheme.onSurface)
    }
}

@OptIn(androidx.compose.foundation.ExperimentalFoundationApi::class)
@Composable
private fun SessionDrawerRow(s: xyz.fenever.assistant.nativeapp.SessionSummary,
                             active: Boolean, archived: Boolean, onOpen: () -> Unit,
                             onActions: () -> Unit, onDelete: () -> Unit) {
    val title = s.title.ifBlank { "新对话" }
    val scheme = MaterialTheme.colorScheme
    Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 1.dp).heightIn(min = 48.dp)
        .clip(RoundedCornerShape(14.dp))
        .then(if (active) Modifier.background(scheme.primaryContainer) else Modifier)
        .semantics { selected = active }
        .combinedClickable(role = Role.Button, onClick = onOpen, onLongClick = onActions)
        .padding(start = 12.dp, end = 4.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Text(title, maxLines = 1, overflow = TextOverflow.Ellipsis,
            style = MaterialTheme.typography.bodyMedium,
            fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
            color = scheme.onSurface,
            modifier = Modifier.weight(1f).padding(vertical = 12.dp))
        if (archived) Text("已归档", fontSize = 11.sp, color = scheme.onSurfaceVariant,
            modifier = Modifier.padding(horizontal = 4.dp))
        if (active) {
            Box(Modifier.size(48.dp).clip(CircleShape)
                .clickable(role = Role.Button, onClick = onDelete)
                .semantics { contentDescription = "删除会话" }, contentAlignment = Alignment.Center) {
                FenverIcon(FenverIcon.Close, scheme.onSurfaceVariant, Modifier.size(16.dp))
            }
        }
    }
}

/* 会话按日分组，标签与网页 groupLabel 逐字：今天/昨天/近 7 天/近 30 天/更早
 * （判据同一条：days<=0 今天，==1 昨天，<=7、<=30，其余更早）。
 * created_at 是 ISO 串，minSdk 24 用 SimpleDateFormat 算日差。
 * v0.36.1：格式化器从"每行现 new"收成文件级一枚复用——SimpleDateFormat 的构造
 * 每次都要编译日期模式，逐条重进组合地 new 它纯属白烧首帧。它只在主线程的组合
 * 阶段被 groupOf 调用（remember(sessions) 的分组路径），没有并发窗口。 */
private val drawerDayFmt = java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US)

private fun groupOf(iso: String): String {
    if (iso.length < 10) return "更早"
    val fmt = drawerDayFmt
    val then = try { fmt.parse(iso.take(10)) } catch (e: Exception) { null } ?: return "更早"
    val today = try { fmt.parse(fmt.format(java.util.Date())) } catch (e: Exception) { null }
        ?: return "更早"
    val days = ((today.time - then.time) / (24 * 3600 * 1000L)).toInt()
    return when {
        days <= 0 -> "今天"
        days == 1 -> "昨天"
        days <= 7 -> "近 7 天"
        days <= 30 -> "近 30 天"
        else -> "更早"
    }
}
