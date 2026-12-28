"""「首帧卡顿 + 切会话竞态」的源码形状锁。

射程（对应规划员定位并核实过的根因，一条根因至少一把锁）：
1. SettingsUi：模型 SettingsCache 按 owner 隔离，记忆与日程独立按 owner/origin/generation；memoryCount/scheduleVal/cacheBytes
   用缓存值起算（命中缓存首帧画旧真值，不再走"计算中…"）；models+memory 并行拉；
   记忆页不许「loading=true 且空列表」的白屏首帧；模型服务页重进先画缓存、
   骨架只属于首次，后台刷新失败不清列表但错误照说。
2. ScheduleUi：逐行进场只在"该身份第一次拿到清单"播一次，重进直接显示
   （首开 28dp 留白是有意设计，反向钉住它不许被顺手删掉）。
3. SessionListUi：分组 remember(sessions)，格式化器全文件一枚复用，
   搜索每键不重建；预取接线原样保留。
4. ChatUi：切会话带请求序号（回包时号不对整包丢弃）、旧消息不挂新标题、
   加载中画一行读取提示；贴底不再是 24 帧循环（改"下一帧量一次、没贴实补一发"）；
   引擎弹窗的组合区不查 PackageManager（枚举挪进 IO 线程的 effect）。

这些判据只锁形状不锁帧率——帧率归真机测量（与 test_native_ui_performance_shape_v0360
同一口径）。断言一律打在剥掉注释后的代码文本上：注释里写"已缓存"骗不过锁。
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend"))

from tests.test_apk_release_discipline import _code                       # noqa: E402

NATIVE = REPO / "android-native" / "app" / "src" / "main" / "java" / "xyz" / \
    "fenever" / "assistant" / "nativeapp"


def _settings() -> str:
    return _code(NATIVE / "ui" / "SettingsUi.kt")


def _memory_reads() -> str:
    return _code(NATIVE / "ui" / "MemoryReads.kt")


def _schedule() -> str:
    return _code(NATIVE / "ui" / "ScheduleUi.kt")


def _drawer() -> str:
    return _code(NATIVE / "ui" / "SessionListUi.kt")


def _chat() -> str:
    return _code(NATIVE / "ui" / "ChatUi.kt")


def _block(code: str, anchor: str) -> str:
    """从 anchor 的首个 `{{`… 起做大括号配平，把断言收进这一块而不是整文件。"""
    at = code.find(anchor)
    assert at >= 0, f"找不到锚点 {anchor!r}"
    open_at = code.index("{", at)
    depth = 0
    for i in range(open_at, len(code)):
        if code[i] == "{":
            depth += 1
        elif code[i] == "}":
            depth -= 1
            if depth == 0:
                return code[open_at:i + 1]
    raise AssertionError(f"{anchor!r} 的大括号没闭合")


# ---------- ① SettingsUi：缓存初值 + owner 隔离 + 并行拉取 ----------

def test_settings_cache_object_exists_and_is_owner_scoped():
    s = _settings()
    assert "private object SettingsCache {" in s, \
        "v0.36.1 的进程级设置缓存没了：设置页首帧又要从空值起算、画一帧等待态"
    providers = _code(NATIVE / "ui" / "ProviderSettingsState.kt")
    adopt = _block(providers, "fun adopt(currentScope: ProviderScopeKey?)")
    assert "if (scope == currentScope) return" in adopt
    assert "scope = currentScope; snapshot = ProviderCatalogSnapshot(); ticket = null" in adopt
    assert s.index("providerCache.adopt(providerScope)") < s.index("providerCache.snapshot(providerScope)")
    assert "ProviderScopeKey(identity.owner, identity.server, identity.generation, role" in s
    # Memory now adopts one credential-free owner+origin+generation cache.
    assert "Prefs.requestIdentity().takeIf { it.owner.isNotBlank() }?.let" in s
    assert "MemoryScopeKey(it.owner, it.server, it.generation)" in s
    assert s.index("memoryCache.adopt(memoryScope)") < s.index("memoryCache.snapshot(memoryScope)")
    adopt = _block(_memory_reads(), "fun adopt(currentScope: MemoryScopeKey?)")
    assert "if (scope == currentScope) return" in adopt
    assert "scope = currentScope" in adopt and "snapshot = MemoryCacheSnapshot()" in adopt
    assert "latestCount = null" in adopt and "latestList = null" in adopt


def test_first_frame_values_come_from_the_cache_not_empty():
    s = _settings()
    assert "val cachedMemory = memoryCache.snapshot(memoryScope)" in s
    assert "var memoryCount by remember(memoryScope) { mutableStateOf(cachedMemory.count) }" in s, \
        "记忆条数又用空串或旧作用域起算：重进先闪空值槽"
    assert "val scheduleScope = currentScheduleScope()" in s
    assert "var scheduleVal by remember(scheduleScope) { mutableStateOf(cachedScheduleValue(scheduleScope)) }" in s, \
        "日程值槽又用空串或不属于当前作用域的缓存起算"
    assert "scheduleScreens.peek(scope)?.snapshot?.label.orEmpty()" in _schedule()
    drafts = _code(NATIVE / "ui" / "ScheduleDrafts.kt")
    assert "if (currentScope != null && currentScope == scope) value else null" in drafts
    assert "var cacheBytes by remember { mutableStateOf(SettingsCache.cacheBytes) }" in s, \
        "缓存大小又用 -1 起算：每次开设置都要看一帧「计算中…）」"
    assert "var cacheBytes by remember { mutableStateOf(-1L) }" not in s, \
        "cacheBytes 的空初值回来了"
    assert "memoryCache.publishCount(cacheTicket, c, currentMemoryScope()) && current()" in s, \
        "记忆条数刷新没经过作用域、读票缓存闸"
    assert "SettingsCache.cacheBytes = b" in s, "缓存大小算完没写回进程级缓存"


def test_models_and_memory_refresh_run_in_parallel():
    s = _settings()
    # Independent LaunchedEffects run in parallel and neither awaits the other.
    model = _block(s, "fun reloadProviders(notifyParent: Boolean")
    memory = _block(s, "LaunchedEffect(countReads)")
    assert "modelsRepository = ProviderReadRepository { Api.models() }" in s
    assert "LaunchedEffect(modelReads) { reloadProviders(false) }" in s
    assert "modelsRepository.read(ticket)" in model and "memoryReads.read(ticket, ::current)" in memory
    assert "memoryReads.read(" not in model and "modelsRepository.read(" not in memory
    assert 'countReads.begin("", currentMemoryScope())' in memory
    assert "Api.listMemory(limit, scope.renewalIdentity())" in s and "Api.searchMemory(query, topK, scope.renewalIdentity())" in s
    repo = _block(_memory_reads(), "internal class MemoryReadRepository")
    assert "if (ticket.query.isBlank()) listRaw(ticket.scope, 50) else searchRaw(ticket.scope, ticket.query, 20)" in repo


def test_memory_page_has_no_blank_loading_first_frame():
    s = _settings()
    assert "val cached = memoryCache.snapshot(memoryScope)" in s
    assert "var items by remember(memoryScope) { mutableStateOf(cached.items) }" in s
    assert "var loading by remember(memoryScope) { mutableStateOf(!cached.loaded) }" in s
    assert "mutableStateOf(cached.items.isEmpty())" not in s, "加载过且为空不能被当成首次进入"
    assert "var loading by remember { mutableStateOf(true) }" not in s
    assert '"正在读取记忆…"' in s
    assert "loading = !(backgroundWarmStart && ticket.query.isBlank() && cached.loaded && items.isEmpty())" in s
    assert "LaunchedEffect(reads) { reload(backgroundWarmStart = true) }" in s
    assert "memoryCache.publishList(cacheTicket, result, currentMemoryScope())" in s


def test_providers_page_renders_cache_first_and_keeps_list_on_failure():
    s = _settings()
    assert "val cached = providerCache.snapshot(providerScope)" in s
    assert "var catalog by remember(providerScope) { mutableStateOf(cached) }" in s
    assert "val shared = catalog.shared" in s and "val mine = catalog.mine" in s
    assert "providerCache.publish(ticket, next, currentProviderScope())" in s
    assert '"正在读取模型服务…"' in s
    page = _block(s, "private fun ProvidersPage(")
    reload = _block(page, "fun reload()")
    failure = _block(reload, "catch (e: Exception)")
    assert "if (current(ticket)) err" in failure
    assert "catalog =" not in failure and "providerCache.publish" not in failure



# ---------- ② ScheduleUi：进场只播一次 ----------

def test_schedule_stagger_replays_only_on_first_reveal():
    s = _schedule()
    assert "var animated = false" in s, "进场门牌没了：重进日程又要播一遍入场"
    assert "val firstReveal = !state.animated && snapshot.items.isNotEmpty()" in s
    assert "private val scheduleScreens = ScheduleScopeSlot(::ScheduleScreenState)" in s
    assert "val state = scheduleScreens.adopt(identity)" in s
    assert "Staggered(index, animate = firstReveal)" in s, \
        "清单行没有接 firstReveal：每次重进都从透明起算"
    assert "private fun Staggered(index: Int, animate: Boolean" in s, \
        "Staggered 又无条件播入场"
    assert "var shown by remember { mutableStateOf(!animate) }" in s, \
        "不播的分支没有直接落在已显示初值上"
    assert "var shown by remember { mutableStateOf(false) }" not in s, \
        "无条件 false 起算的老形状回来了"
    assert "if (mounted()) state.animated = true" in s, \
        "播完后当前宿主才摘门牌：下一次重进不再播"


def test_schedule_first_open_gap_is_kept():
    """首开 28dp 留白是有意设计（还没见过任何一天时不瞎猜），不许被性能批顺手删掉。"""
    assert "Spacer(Modifier.height(28.dp))" in _schedule(), \
        "首开空窗留白没了：这是有意设计，不在这批射程"


# ---------- ③ SessionListUi：分组 remember + 格式化器复用 ----------

def test_drawer_groups_are_memoized_and_formatter_is_shared():
    s = _drawer()
    assert "val groupedListAll = remember(sessions) {" in s, \
        "抽屉分组又挂在每次重组上：每敲一个搜索字都重算全表日期差"
    assert s.count("SimpleDateFormat") == 1, \
        f"格式化器应有且仅有文件级一枚，实际 {s.count('SimpleDateFormat')} 枚"
    assert 'drawerDayFmt = java.text.SimpleDateFormat("yyyy-MM-dd"' in s, \
        "复用的那枚分组格式化器不在"
    assert "val visible = sessions.filter" not in s, \
        "每键全表重建 visible 的老路径回来了"
    assert "if (visibleCount == 0) item {" in s, "空态判据没跟到分组过滤之后"


def test_drawer_prefetch_wiring_is_untouched():
    s = _drawer()
    assert "sessions: List<SessionSummary>" in s, "预取列表必须直接投影"
    assert "var sessions by remember" not in s and "LaunchedEffect(initialSessions)" not in s, \
        "抽屉不应复制或延迟同步预取列表"
    assert "sessions = if (drawerCurrent()) sessions else emptyList()" in _chat(), \
        "仅当前挂载身份可以显示预取列表"


# ---------- ④ ChatUi：切会话竞态 + 贴底循环 + 组合内不查系统服务 ----------

def test_open_session_carries_a_request_epoch():
    c = _chat()
    nav = _code(NATIVE / "ui" / "SessionNavigation.kt")
    assert "var sessionEpoch by navigation.epoch" in c
    body = _block(c, "fun openSession(id: String) {")
    assert "val ticket = navigation.beginRead(id)" in body
    assert "navigation.load(ticket, repository, ::drawerCurrent)" in body
    identity = c.split("fun identityCurrent()", 1)[1].split("fun hostCurrent()", 1)[0]
    assert "identityId.isNotBlank() && Prefs.currentId == identityId" in identity
    assert "Prefs.currentEntry()" not in identity
    assert "Prefs.baseUrl == navigationServer" in identity
    assert "fun hostCurrent() = navigation.isMountedCurrent(::identityCurrent)" in c
    assert body.index("if (!drawerCurrent()) return") < body.index("navigation.beginRead(id)")
    assert "ticket.host === host" in nav
    assert "ticket.epoch == read().epoch && ticket.sessionId == read().sessionId" in nav
    assert "if (!current(ticket, identityCurrent)) return SessionReadOutcome.Stale" in nav
    assert "loading = true, historyAwaitingLoad = id to next" in nav


def test_stale_messages_never_sit_under_the_new_title():
    c = _chat()
    nav = _code(NATIVE / "ui" / "SessionNavigation.kt")
    assert "sessionId = id, epoch = next, messages = emptyList()" in nav
    assert '"正在读取会话…"' in c, "加载中没有可读的轻量提示"
    assert "if (card.loading) item {" in c, \
        "加载提示没有接进转场快照卡的消息列表（动效批：消息区改画 SwapTarget 快照）"
    assert "if (live && renderHome && !card.loading) {" in c and "HomeDeckHost(" in c, \
        "空态英雄没有挂在加载态的 else 分支上（接线被改形）"


def test_settled_scroll_is_single_pass_with_one_next_frame_correction():
    c = _chat()
    assert "repeat(24)" not in c, \
        "24 帧贴底循环回来了：进会话整屏替换那一拍又要随帧连贴"
    body = _block(c, "LaunchedEffect(messages.size, streamActive, streamTraceStats.size, streamTraceStats.chars, busy) {")
    assert "withFrameNanos { }" in body, "落定不再等下一帧量高矮：贴的是旧高度"
    assert "scrollToItem(t - 1, MAX_SCROLL_OFFSET)" in body, \
        "没贴实时不再补夹滚动边界"


def test_settled_bottom_correction_is_bounded_not_an_unbounded_loop():
    """审查批改判：单发补一次 → 有界短校正（最多 3 轮帧检），并静态证明它有界。

    有界的证据链三格缺一即红：① 轮数上限写死在文件级常量 =3；
    ② 落定效果里只有这一枚 repeat、且它吃的是那枚常量；③ 体内没有 while——
    计数器不随布局结果续期，绝非 24 帧循环换皮。"""
    c = _chat()
    assert "private const val MAX_BOTTOM_CORRECTIONS = 3" in c, \
        "贴底校正的轮数上限没了/被改大：校正必须是有界的 3 轮"
    body = _block(c, "LaunchedEffect(messages.size, streamActive, streamTraceStats.size, streamTraceStats.chars, busy) {")
    assert "repeat(MAX_BOTTOM_CORRECTIONS)" in body, \
        "落定分支不再走有界常量：要么退回单发、要么在别处自造循环"
    assert body.count("repeat(") == 1, \
        f"落定效果里出现 {body.count('repeat(')} 枚 repeat：有界判据只许一枚"
    assert "while (" not in body and "while(" not in body, \
        "贴底效果里冒出 while：那是无界循环的形状，本批明令禁止"
    # 只在仍处于近底时才继续补：最后一项已不在视口（用户上翻）必须立刻收手
    assert "if (last == null) return@LaunchedEffect" in body, \
        "近底闸门没了：用户上翻走开后校正还在跟他抢滚动"


def test_engine_picker_does_not_query_packagemanager_in_composition():
    c = _chat()
    body = _block(c, "if (enginePickerOpen) {")
    assert "speechServiceCandidates" not in body, \
        "组合阶段又同步查 PackageManager：开弹窗那一帧被 binder 往返钉住"
    assert "val cands = engineCands ?: emptyList()" in body, "弹窗不再只读 effect 的结果"
    assert "engineCands = withContext(Dispatchers.IO) { speechServiceCandidates(ctx) }" in c, \
        "枚举没有挪进 IO 线程的 LaunchedEffect"


# ---------- ⑤ 审查批：pullFromHistory epoch 守卫 + SettingsCache owner 校验 + loaded 位 ----------

def test_unknown_result_never_guesses_latest_assistant_or_persists_history():
    """A definitive user reopen, not an ambiguous last-assistant append, owns canonical history."""
    c = _chat()
    assert "suspend fun pullFromHistory(" not in c
    stream = _block(c, "fun streamInto(")
    assert "val retainedBeforeNetwork = needHistory && !sawServerFrame && queuedDispatch != null &&" in stream
    assert "sameIdentity() && relayQueueVm.restoreBeforeNetwork(queuedDispatch)" in stream
    assert "if (retainedBeforeNetwork && mine())" in stream
    unknown = _block(stream, "if (needHistory && !retainedBeforeNetwork && mine())")
    assert "metadataRefreshBlocked = true" in unknown
    assert "relayQueue.pause(queueKeyOf(sidAtSend))" in unknown
    assert "messages =" not in unknown
    assert "Api." not in unknown
    reopen = _block(c, "fun openSession(id: String)")
    assert "navigation.beginRead(id)" in reopen
    assert "Api.getSession(request.sessionId, catalogIdentity)" in reopen
    assert "navigation." in reopen

# ---------- ⑥ 发版前审查批：runStream 主落点 + 挂起后落地的跨会话守卫 ----------

def test_run_stream_landing_sites_are_all_epoch_guarded():
    """发版前必修：runStream（send/regenerate/stop 共用的流式内核）主落点守卫。

    用户从 A 切到 B 后，A 的流式回答不许 append 进 B 的 messages、更不许被
    persist 成 B 的内容。不能只锁一处——逐落点钉：
    ① 发流第一步扣 epoch+sid，比对判据成形为 mine()；
    ② 流式帧头比对，不匹配整包丢弃（return@collect），并撤下挂在屏上的临时气泡；
    ③ 断线重连的状态行文案（onStatus）先对号再落；
    ④ 终局三写法（error 帧 / cancelled / 正常落定）整体在对号分支里；
    ⑤ 本地取消兜底分支；⑥ 异常分支的消息与状态行；
    ⑦ 历史取回触发（不对着 B 取回 A 的「这一轮」）；⑧ persist 落地前比对
    （不守卫会把 A 的一轮 PUT 进 B，或在 B 加载中空列表时把 B 的历史整平）；
    ⑨ 终局清状态行也先对号。"""
    c = _chat()
    body = _block(c, "fun streamInto(replyRef: String? = null, replyScope: MessageScope? = null,")
    assert "val epochAtSend = navigationAtSend.epoch" in body, \
        "发流前没扣请求号：流式落地无从判断自己是不是当前会话的那一枪"
    assert "val sidAtSend = navigationAtSend.sessionId" in body, \
        "发流前没扣会话 id：切会话后守卫无从比对"
    assert "fun mine() = navigation.current(navigationAtSend, ::identityCurrent)" in body, \
        "epoch+sid 双守卫比对没有成形：锁要求的两处都齐了才算守卫"
    assert "if (!mine()) {" in body and "return@collect" in body, \
        "流式帧落点没有对号丢包闸门：旧会话的 token 仍在刷 streamText/trace"
    assert "streamUi.hideOrphan(); actions.clearApproval(control)" in body, \
        "对不上号的孤儿流不再顺手撤下临时气泡：A 的半截字会挂着画在 B 的卡上"
    assert "scope.launch { if (actions.current(control) && mine()) setStatus(statusText) }" in body, \
        "断线重连的状态行不再对号：A 的重连文案会占掉 B 的状态行"
    assert body.count("if (mine()) {") >= 3, \
        "终局/本地取消/异常三支消息落点不再逐支对号（只锁一处不满足本批判据）"
    assert "if (needHistory && !retainedBeforeNetwork && mine()) {" in body, \
        "取回历史没先对号：会拿着 B 的会话 id 去「取回 A 的这一轮」"
    assert "else if (persist(messages, settledScope) && mine())" in body, \
        "persist 落点没有 epoch+sid 比对：孤儿流会把屏上活列表（可能是 B 的）PUT 错会话"
    assert "if (mine() && !failed && !stopped && !needHistory && !awaitingReplySync) setStatus(\"\")" in body, \
        "终局清状态行不再对号：A 的收尾会抹掉 B 自己的状态提示"
    # 比对点总量：定义 1 + 帧闸/onStatus/终局/取消/异常/取回/persist/清状态行 8 处调用
    assert body.count("mine()") >= 9, \
        f"runStream 内 epoch+sid 比对只剩 {body.count('mine()')} 处：本批明令不能只锁一处"


def test_handler_landing_after_suspend_is_epoch_guarded():
    """扫描其他流式入口：编辑保存/删除/重新生成/反馈都是「入口有 live 闸、
    但落地在挂起之后」的形状——live 只证发起那一刻，persist/回包在途切了会话，
    落地照样串。钉每个挂起后落点前都有 epoch+sid 比对。"""
    c = _chat()
    # Focus-state lambdas can occur between the live-card declaration and its history list.
    # Anchor the actual list body so every original per-action guard assertion remains in scope.
    anchor = "verticalArrangement = Arrangement.spacedBy(22.dp)) {"
    assert c.count(anchor) == 1
    assert c.index("val live = card.sid == sessionId") < c.index(anchor)
    body = _block(c, anchor)
    assert "live && drawerCurrent() && actionEpoch == sessionEpoch" in body
    assert "card.sid == sessionId" in body
    # User edit has no verified server route yet; keep its release blocker
    # in the dedicated user-edit contract. Delete retains the same scope.
    delete = body.split("onDelete = {", 1)[1].split("onRegen =", 1)[0]
    assert "requestIdentity == Prefs.requestIdentity()" in delete and "currentRow()" in delete
    assert "runScope.current()" in delete and "applyHistoryMutation(" in delete
    retry = body.split("onRegen = {", 1)[1].split("onRequestReplacement =", 1)[0]
    assert "retryOffer === offer && editableRow()" in retry
    replacement = body.split("onReplaceAnswer = {", 1)[1].split("feedbackAvailable =", 1)[0]
    assert "replacementOffer === answered && replacementRow()" in replacement
    assert "replaceAnswered(answered, answered.lease.ref, ::currentRow)" in replacement
    request = _block(c, "suspend fun requestReplacementMenu(")
    assert "replacementRead === lease" in request and "fixed.current() && turnScope() == route" in request
    assert "if (!selected() || historyRows() != snapshot)" in request
    replace = _block(c, "fun replaceAnswered(")
    assert "fixed.current() && turnScope() == route" in replace and "routeCurrent() && outgoingPreflight.activeTicket == ticket && stillHere()" in replace
    assert replace.index("Api.getMessageMetadata(sid, fixed)") < replace.index("if (!selected() || historyRows() != offer.snapshot)") < replace.index("confirmedAnswerReplacementRows(") < replace.index("messages = rows")
    assert "if (released && routeCurrent()" in replace
    mutation = _block(c, "suspend fun applyHistoryMutation(")
    assert mutation.index("if (!persist(next, runScope)) return false") < mutation.index("if (!stillHere() || !outgoingPreflight.canPublish", mutation.index("persist(next, runScope)")) < mutation.index("publish()")
    assert "streamInto(" not in mutation and "persist(" not in replace
    fb = _block(c, "fun sendFeedback(rendered: UiMsg, rating: Int) {")
    assert "navigation.capture()" in fb and "captureModelFeedback(" in fb
    assert "target.current(messages, Prefs.requestIdentity(), navigation.capture())" in fb
    assert fb.count("if (!stillHere()) return@launch") >= 2
    assert "applyModelFeedbackReceipt(" in fb and "messages.mapIndexed" not in fb



def test_settings_cache_writes_are_owner_checked():
    """Provider owner gate remains; memory and schedule use identity/generation gates."""
    s = _settings()
    provider = _code(NATIVE / "ui" / "ProviderSettingsState.kt")
    pub = _block(provider, "fun publish(read: ProviderReadTicket")
    assert "read.scope != scope || read.scope != currentScope || ticket !== read" in pub
    assert pub.index("read.scope != currentScope") < pub.index("snapshot = response.copy")
    assert "current(ticket) && providerCache.publish(ticket, next, currentProviderScope())" in s
    assert "reads.begin(currentScope) ?: return" in s
    assert "DisposableEffect(reads) { onDispose { reads.dispose() } }" in s
    assert "if (currentScheduleScope() == scheduleScope) scheduleVal = it" in s
    assert "SettingsCache.setScheduleVal(" not in s and "SettingsCache.scheduleVal" not in s
    assert "if (mounted()) onValChanged(state.snapshot.label)" in _schedule()
    # Both memory write lanes validate cache scope, observed scope and latest ticket.
    memory = _memory_reads()
    for fn, lane in (("publishCount", "latestCount"), ("publishList", "latestList")):
        block = _block(memory, "fun " + fn + "(")
        assert "ticket.scope != scope" in block and "ticket.scope != currentScope" in block
        assert lane + " !== ticket" in block
        assert "return" in block
        assert block.index("ticket.scope != currentScope") < block.index("snapshot = snapshot.copy")
    snap = memory[memory.index("fun snapshot("):memory.index("fun beginCount(")]
    assert "currentScope != null && scope == currentScope" in snap
    assert "else MemoryCacheSnapshot()" in snap
    assert "memoryCache.publishCount(cacheTicket, c, currentMemoryScope()) && current()" in s
    assert "memoryCache.publishList(cacheTicket, result, currentMemoryScope())" in s
    page = _block(s, "private fun MemoryPage(")
    assert "reads.begin(query, currentMemoryScope())" in page
    assert "if (ticket.query.isBlank()) memoryCache.beginList(ticket) else null" in page
    assert "memoryReads.read(ticket, ::current)" in page
    assert "if (!current()) return@launch" in page
    assert "if (current()) err = memoryListErrorText(e)" in page
    assert "if (current()) loading = false" in page
    assert "DisposableEffect(reads) { onDispose { reads.dispose() } }" in page
    assert "if (currentMemoryScope() == memoryScope) memoryCount = it" in s


def test_settings_cache_fields_are_volatile():
    """Remaining settings fields are volatile; memory snapshot is synchronized as a unit."""
    s = _settings()
    obj = _block(s, "private object SettingsCache {")
    assert "@Volatile var cacheBytes" in obj
    provider = _code(NATIVE / "ui" / "ProviderSettingsState.kt")
    for fn in ("adopt", "snapshot", "begin", "publish"):
        assert "@Synchronized fun " + fn in provider
    assert "loaded = true" in _block(provider, "fun publish(read: ProviderReadTicket")
    assert "shared = response.shared.toList()" in provider and "mine = response.mine.toList()" in provider
    cache = _block(_memory_reads(), "internal class ScopedMemoryCache")
    for fn in ("adopt", "snapshot", "beginCount", "beginList", "publishCount", "publishList"):
        assert "@Synchronized\n    fun " + fn in cache
    assert "private var snapshot = MemoryCacheSnapshot<T>()" in cache
    assert "snapshot = snapshot.copy(items = items.toList(), loaded = true," in cache


def test_providers_page_uses_loaded_bit_not_empty_heuristic():
    """审查批：provLoaded 初值必须吃 provListLoaded 位，不许再用"两个清单都不为空"判"加载过"。

    0 供应商/0 记忆的人 loaded 位也是 true，重进直接显示空态，不再闪一帧骨架。"""
    s = _settings()
    assert "val provLoaded = catalog.loaded" in s
    assert "var catalog by remember(providerScope) { mutableStateOf(cached) }" in s
    assert "val cached = providerCache.snapshot(providerScope)" in s
    assert "mutableStateOf(shared.isNotEmpty()" not in s


def test_memory_mutations_use_captured_identity_and_retire_warm_values():
    api = _code(NATIVE / "Api.kt")
    for name in ("addMemory", "listMemory", "searchMemory", "deleteMemory"):
        # All four memory operations must hand the original page identity to
        # call(), which rejects a different token/account/server/generation.
        start = api.index("internal suspend fun " + name + "(")
        end = api.find("\n    internal suspend fun ", start + 1)
        if end < 0:
            end = api.index("suspend fun getSchedule(", start)
        assert "expectedIdentity = identity" in api[start:end]
    page = _block(_settings(), "private fun MemoryPage(")
    assert "Api.deleteMemory(listOf(id), memoryScope.renewalIdentity())" in page
    assert "Api.addMemory(t, memoryScope.renewalIdentity())" in page
    assert "reads.invalidate()" in page and "memoryCache.invalidate(memoryScope)" in page
    assert "if (stillMounted() && deleted == 0)" in page
    for field in ("query", "qInput", "addInput", "err"):
        assert f"var {field} by remember(memoryScope)" in page
