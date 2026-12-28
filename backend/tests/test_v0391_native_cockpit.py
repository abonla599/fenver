"""Native Android source contracts for chat UI, model preferences, and request behavior."""
import re
from pathlib import Path

from tests._corpus_exemption import deliberately_ignored
from tests.test_apk_release_discipline import _code

REPO = Path(__file__).resolve().parents[2]
NATIVE = REPO / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
WEB_JS = REPO / "backend/app/web/static/app.js"
CREDITS_PY = REPO / "backend/app/core/credits.py"


def _t(rel):
    return (NATIVE / rel).read_text(encoding="utf-8")


def _c(rel):
    return _code(NATIVE / rel)


def _block(code, anchor):
    at = code.index(anchor)
    i = code.index("{", at)
    d = 0
    for j in range(i, len(code)):
        if code[j] == "{":
            d += 1
        elif code[j] == "}":
            d -= 1
            if d == 0:
                return code[i:j + 1]
    raise AssertionError(anchor)


def _between(code, a, b):
    i = code.index(a)
    j = code.index(b, i)
    return code[i:j]


def _call(code, anchor):
    """Extract balanced call arguments from the first matching anchor."""
    at = code.index(anchor)
    i = code.index("(", at)
    d = 0
    for j in range(i, len(code)):
        if code[j] == "(":
            d += 1
        elif code[j] == ")":
            d -= 1
            if d == 0:
                return code[i:j + 1]
    raise AssertionError(anchor)


def test_prefs_budget_map_and_migration():
    c = _c("Prefs.kt")
    assert "fun contextBudgetK(providerId: String)" in c
    assert "fun setContextBudget(providerId: String" in c
    assert "fun migrateContextBudget()" in c
    assert "context_tokens_k" in c, "旧键迁移没有读 source"
    assert "context_budget_map" in c, "预算 map 没有自己的键"
    mig = _block(c, "fun migrateContextBudget()")
    assert "contains" in mig and "context_tokens_k" in mig


def test_done_usage_and_budget_reach_outbound():
    api = _c("Api.kt")
    assert "data class Usage(" in api
    done_decl = _between(api, "data class Done(", "data class Failed(")
    assert "val usage: Usage? = null" in done_decl, "Done 没带可选 usage（旧服务端兼容）"
    branch = _block(api, '"done" -> {')
    assert "usage" in branch and "as? JsonObject" in branch, \
        "done 帧没读 usage，或读法会在缺键/畸变时抛"
    ob = _block(api, "fun outbound(")
    assert "budgetK" in ob
    assert "* 1000" in ob, "预算 K 与估算 token 原值之间必须有显式 ×1000"
    assert "contextTokensK: Int" not in api, "outbound 还挂着旧全局键的形参名"
    assert "fun calibrateUsedK(" in api and "fun dropOldestToBudget(" in api
    assert "fun contextSegments(" in api
    chat = _c("ui/ChatUi.kt")
    assert "Prefs.contextBudgetK(" in chat, "原生发送没走 per-model 预算"
    assert "calibrateUsedK" in _c("ui/ContextWindow.kt"), "原生没做 usage 校准"
    assert "Prefs.contextTokensK" not in chat, "发送还在读旧全局滑杆键"


def test_outbound_slice_and_ring_read_the_same_drop_and_pid():
    chat = _c("ui/ChatUi.kt")
    ob = _block(chat, "fun outboundMsgs(")
    assert "outboundContext(messages, contextDropBySession[sessionId] ?: 0," in ob, \
        "发送没有按会话切掉轻量整理的条数"
    assert "Prefs.contextBudgetK(providerId)" in ob and "modelCapK()" in ob
    ctx = _block(chat, "fun clientCtx(")
    assert "clientContext(messages, contextDropBySession[sessionId] ?: 0, persona)" in ctx, \
        "环读数与发送 offset 不同源：整理就成只改显示的假功能"
    window = _c("ui/ContextWindow.kt")
    assert "Api.outbound(contextHistory(messages, drop), persona, budgetK, capK)" in _block(window, "fun outboundContext(")
    assert "contextHistory(messages, drop)" in _block(window, "fun clientContext(")
    history = _block(window, "fun contextHistory(")
    assert "messages.drop(drop).filter { it.content.isNotEmpty() && !it.transient }" in history
    ring = _block(chat, "fun contextRingInfo(")
    assert 'lastUsageByKey["$sessionId:$pid"]' in ring and 'lastClientKByKey["$sessionId:$pid"]' in ring
    assert "projectContextRing(ctx, inputTokens, cm, pid, budgetK, capK, last," in ring
    rs = _block(chat, "fun streamInto(")
    assert "val pid = currentProvider()?.id" in rs
    assert "outboundMsgs(pid" in rs, "outboundMsgs 没用发送那一个 pid：口径能分叉"
    assert "chatPayload(pid, pid" in rs


def test_done_usage_is_booked_to_the_session_that_sent():
    chat = _c("ui/ChatUi.kt")
    rs = _block(chat, "fun streamInto(")
    assert "sidAtSend" in rs and "clientKAtSend" in rs, "发送时没捕获会话/估算锚点"
    done = _block(chat, "is ChatEvent.Done -> {")
    assert "ev.usage" in done and "lastUsageByKey" in done, "done 的 usage 没落账"
    assert "mine()" in done, "落账没有核对会话仍是出发时那一个"
    assert "lastClientKByKey" in done, "校准锚点 clientK 没和 usage 一起落"
    assert '"$sidAtSend:' in chat, "账本键不是「会话:模型」形状"
    assert chat.count("ev.usage") == 1, "usage 只该在 Done 分支被消费一次"


def test_native_ring_and_panel_compose():
    chat = _c("ui/ChatUi.kt")
    assert "private fun ContextRing(" in chat
    ring = _block(chat, "private fun ContextRing(")
    assert "drawArc" in ring and "contentDescription" in ring
    assert "size(24.dp)" in ring, "上下文环应为 24dp"
    assert '"上下文用量 $pct%' in chat, "环的无障碍标签没带百分比"
    card = _block(chat, "private fun InputCard(")
    assert "ContextRing(" not in card, "输入卡不得出现上下文环"
    assert "ModelChip(" not in card, "模型切换只在顶栏"
    panel = _block(chat, "private fun ContextPanel(")
    for needle in ("轻量整理", "恢复", "Prefs.setContextBudget(", "Slider(", "Text("):
        assert needle in panel, f"账本缺件：{needle}"
    window = _c("ui/ContextWindow.kt")
    tidy = _block(chat, "fun applyContextTidy(")
    assert "planContextTidy(ctx, Prefs.contextBudgetK(cm.id))" in tidy
    assert "Api.dropOldestToBudget(" in _block(window, "fun planContextTidy("), "整理没走 Api 的同一条截断算式"
    info = _block(window, "fun projectContextRing(")
    assert "* 1000" in info and "/ 1000" in info, "K 与 token 原值必须显式换算"
    assert "Api.contextSegments(" in info
    assert "Prefs.migrateContextBudget()" in _block(chat, "suspend fun loadModelsNow(")


def test_native_relay_queue_state_and_guards():
    c = _c("ui/ChatUi.kt")
    assert "data class QueuedMsg(" in c
    send = _block(c, "fun sendNow(text: String, reply: ReplyTarget? = currentReply()?.target,")
    assert "if (busy || waitingBehind) {" in send and "relayQueue.enqueue(" in send, "忙时发送没入队"
    assert "relayQueue.pause(" in c and "canRelay" in c, "队列没有暂停/会话/前台闸"
    assert "maybeRelay(" in c, "流结束没有接力入口"
    assert "resetQueuesForIdentity" in c or "relayQueue.clear()" in c, "换身份没清队列"


def test_native_relay_queue_data_shape_and_limits():
    c = _c("ui/ChatUi.kt")
    at = c.index("data class QueuedMsg(")
    decl = c[at:at + 160]
    for f in ("val id: String", "val text: String",
              "val attachments: List<AttItem>", "val k: Int"):
        assert f in decl, f"QueuedMsg 缺字段：{f}"
    assert "items.size >= 20" in _c("ui/RelayQueueBuckets.kt")
    assert "items.sumOf { chars(it).toLong() } + chars(item) > 20_000" in _c("ui/RelayQueueBuckets.kt")
    assert 'private const val QUEUE_DRAFT_KEY = "__draft__"' in c
    qk = c[c.index("private fun queueKeyOf("):]
    assert "sid.ifEmpty { QUEUE_DRAFT_KEY }" in qk[:120], "草稿哨兵没接进 queueKeyOf"
    slot = _c("ui/RelayDispatchSlot.kt")
    cr = slot[slot.index("internal fun canRelay("):]
    expr = cr[:cr.index("\n\n")] if "\n\n" in cr[:400] else cr[:400]
    for gate in ("normal", "sameSession", "foreground", "!paused", "!busy", "hasItem"):
        assert gate in expr, f"canRelay 缺闸：{gate}"


def test_native_relay_queue_enqueue_stop_and_normal_gates():
    c = _c("ui/ChatUi.kt")
    send = _block(c, "fun sendNow(text: String, reply: ReplyTarget? = currentReply()?.target,")
    busy_branch = _block(send, "if (busy || waitingBehind) {")
    assert "relayQueue.enqueue(" in busy_branch and "等待发送的消息太多" in busy_branch, \
        "队满没提示或没按 20 条上限拦"
    assert 'relayQueue.enqueue(' in busy_branch and "QueuedMsg(" in busy_branch
    st = _block(c, "fun stopNow() {")
    assert "relayQueue.pause(queueKeyOf(owner.sessionId))" in st, "停止没暂停本会话队列"
    assert "var afterStreamEnd: (String, Int, Boolean, Boolean, TurnTicket) -> Unit" in c
    assert c.index("var afterStreamEnd") < c.index("fun streamInto("), \
        "局部变量不能前向引用：afterStreamEnd 必须声明在 streamInto 之前"
    rs = _block(c, "fun streamInto(replyRef: String? = null, replyScope: MessageScope? = null,")
    assert "afterStreamEnd(sidAtSend, epochAtSend, normal, verifiedTerminal, operation)" in rs
    n_at = rs.index("normal = suggestionHistoryReady")
    n_line = rs[n_at:rs.index("\n", n_at)]
    assert "!failed" in n_line and "!stopped" in n_line and "!needHistory" in n_line, \
        "normal 把停止/失败/断线取回也算正常收尾"


def test_native_relay_verified_fifo_without_legacy_priority_entry():
    c = _c("ui/ChatUi.kt")
    mr = _block(c, "fun maybeRelay(")
    assert "canRelay(" in mr, "maybeRelay 没走那条纯函数"
    # Immediately reserve the verified head without opening an idle dispatch
    # window for a new composer send to bypass an existing queue.
    launch = mr.index("scope.launchRelayHandoff {")
    claim = mr.index("relayQueueVm.claim(")
    assert launch < claim
    handoff = _c("ui/RelayDispatchSlot.kt").split("internal fun CoroutineScope.launchRelayHandoff", 1)[1]
    assert "action: () -> Unit" in handoff
    assert handoff.index("CoroutineStart.UNDISPATCHED") < handoff.index("coroutineContext.ensureActive()") < handoff.index("action()")
    assert "delay(" not in mr[launch:claim] and "yield()" not in mr[launch:claim]
    assert "relayDispatch.active" in mr and "supports_vision" in mr
    assert "relayImageBlocked(" in mr, "队首带图没先过视觉闸"
    assert "currentProvider() != null" in mr, "接力前没同步确认有可用模型"
    assert "relayQueueVm.reserveInterrupt(" not in c and "sendQueuedNow(" not in c
    assert "QueueOrigin(relayIdentity, navigation.capture(), key), head = true" in mr
    assert "head = false" not in c and "stopNow()" not in mr
    assert "resolveRelayTerminal(sid, epoch, verifiedTerminal, operation," in c
    assert "relayQueue.retain(origin.key, claim.item)" in _c("ui/RelayTerminalCoordinator.kt") and "listOf(item) + rest" in _c("ui/RelayQueueBuckets.kt"), "回队不是 unshift 形状：这条会排到最后或丢掉"


def test_native_relay_draft_echo_and_strip_ui():
    c = _c("ui/ChatUi.kt")
    send = _block(c, "fun sendNow(text: String, reply: ReplyTarget? = currentReply()?.target,")
    assert "composer.accepted(draftCapture, intent.text, intent.attachments)" in send
    draft = _c("ui/ComposerDraftState.kt")
    assert "capture.contentRevision == contentRevision" in draft
    assert "text(readDraft()) == text(capture.value)" in draft
    assert "sentText == text(capture.value).trim()" in draft
    assert 'if (text(readDraft()) != text(value)) contentRevision++' in draft
    assert "capture.revision == revision && readDraft() == capture.value" in draft
    assert draft.index("editorLease = Any()", draft.index("fun accepted(")) < draft.index("setDraft(empty())")
    assert "bucketAtRender.state.ownsEditor(editorLeaseAtRender)" in c and "key(editorLease)" in c
    assert 'if (queuedItem == null) {' in send
    assert 'composer.accepted(queuedDraftCapture, intent.text, intent.attachments)' in send
    assert 'input = TextFieldValue("")' not in send
    pending = _c("ui/PendingChatMessageUi.kt")
    assert "WebView" not in pending
    assert "PendingChatMessage(row," in c
    assert "items(pendingRows," in c
    assert 'if (live && renderedReply == null)' in c
    assert "QueueStrip(" not in c and "queueNowConfirm" not in c


def test_native_relay_identity_and_ring_remember():
    c = _c("ui/ChatUi.kt")
    assert "remember(navigationStore) { RelayQueueViewModel.obtain(navigationStore) }" in c
    assert "fun resetQueuesForIdentity()" in c
    le = _block(c, "LaunchedEffect(identityId)")
    assert "resetQueuesForIdentity()" in le
    assert "val ringCtx = remember(identityId, navigationServer, sessionId, sessionEpoch, messages, ringDrop, ringPersona)" in c
    assert "val ringInputTokens = remember(input.text) { Api.estimateTokens(input.text) }" in c
    assert "val ringInfo = remember(ringCtx, ringInputTokens" in c
    assert "queuedK" not in c and "待发 +" not in c
    assert "ringQueue" not in c
    ring_body = _block(c, "fun contextRingInfo(")
    assert "relayQueue.items(" not in ring_body, "queuedK 混进了环读数公式：usedK/pct 不许动"
    assert "relayQueue" not in _block(_c("ui/ContextWindow.kt"), "fun projectContextRing(")


def test_settings_page_gives_up_the_budget_slider_to_the_model_card():
    st = _c("ui/SettingsUi.kt")
    assert "Prefs.contextTokensK" not in st, "设置页还在读写旧全局键"
    assert "private fun CtxRow(" not in st, "设置页还在重复上下文滑杆"
    assert "fCtxK" not in st, "模型服务表单还在重复模型上限"
    assert "Prefs.setContextBudget(" not in st, "预算写口没收成模型卡/账本一处"
    assert "模型上限与思考能力在「选择模型」里管理" in st, "撤了入口没留指路那句"
    pf = _c("Prefs.kt")
    assert "fun contextBudgetK(providerId: String)" in pf
    assert "fun setContextBudget(providerId: String" in pf
    assert "fun contextBudgetWantedK(" in pf, "夹紧判据没有原始读数可取（会恒不成立）"
    assert "Prefs.contextBudgetK(" in _c("ui/ChatUi.kt")
    assert "budgetK" in _c("Api.kt"), "outbound 不再吃 per-provider 预算：发送与界面分叉"
    for keep in ("Base URL", "API Key", "supports_vision", "测试连通"):
        assert keep in st, f"撤能力入口时顺带弄丢了连接配置：{keep}"


def test_native_model_card_and_settings_move():
    api = _c("Api.kt")
    mi = _between(api, "data class ModelInfo(", "data class ModelsResult(")
    for key in ("supports_thinking", "thinking_levels", "thinking_default",
                "thinking_status", "can_edit"):
        assert key in mi, f"ModelInfo 缺 {key}"
    chat = _c("ui/ChatUi.kt")
    assert "ModelPickerScreen(" in chat
    assert "thinking_status" in _block(chat, "private fun ModelPickerScreen("), \
        "模型卡没渲染思考三态"
    assert "Prefs.contextBudgetK(" in chat
    settings = _c("ui/SettingsUi.kt")
    assert "private fun CtxRow(" not in settings, "设置页还在重复上下文滑杆"
    assert "fCtxK" not in settings, "模型服务表单还在重复模型上限"


def test_modelinfo_five_fields_all_have_defaults_old_server_survives():
    api = _c("Api.kt")
    mi = _between(api, "data class ModelInfo(", "data class ModelsResult(")
    for sig in ('supports_thinking: Boolean = false',
                'thinking_levels: List<String> = emptyList()',
                'thinking_default: String = ""',
                'thinking_status: String = "unsupported"',
                'can_edit: Boolean = false'):
        assert sig in mi, f"ModelInfo 缺「{sig}」：缺字段或没带默认值（旧服务端会崩）"
    assert 'thinking_status: String = "unsupported"' in mi
    assert "can_edit: Boolean = false" in mi


def test_picker_takes_modelinfo_list_not_id_name_pairs():
    chat = _c("ui/ChatUi.kt")
    assert "private fun ModelPickerScreen(models: List<ModelInfo>" in chat
    assert "models = providers.filter { it.usable }" in chat
    assert "it.id to it.name" not in chat, "模型行还只交 id/名字：卡片无从渲染"
    at = chat.index("if (modelMenuOpen) {")
    call = chat[at:at + 700]
    assert "currentProvider()?.id" in call, "卡片当前项另挑了一条就会与实发分叉"


def test_picker_rows_and_card_render_thinking_tri_state_and_disable_branch():
    chat = _c("ui/ChatUi.kt")
    label = _block(chat, "private fun thinkingStatusLabel(")
    assert 'verified' in label and 'unverified' in label
    assert "可切换思考强度" in label
    assert "支持思考（参数未核实，暂时不能开）" in label, "unverified 文案与网页不同尺"
    assert "不支持思考" in label
    reason = _block(chat, "private fun thinkingStateReason(")
    assert "参数配方还未核实" in reason and "这个模型没有思考能力" in reason
    page = _block(chat, "private fun ModelPickerScreen(")
    assert "compactModelCapabilityLabel(m.thinking_status, m.supports_vision)" in page
    compact = _block(_c("ui/ModelPickerPresentation.kt"), "fun compactModelCapabilityLabel(")
    assert '"verified" -> " · 思考可调"' in compact
    assert '"unverified" -> " · 思考待核实"' in compact
    assert 'else -> ""' in compact
    card = _block(chat, "private fun ModelCard(")
    assert "thinkingStatusLabel(item.thinking_status)" in card
    assert 'val ctlEnabled = item.thinking_status == "verified"' in card, \
        "三态门换了判据（unverified 也给了点就是界面在说谎）"
    assert "enabled = ctlEnabled" in card, "禁用分支只剩文案没有门"
    pill = _block(chat, "private fun ModelMiniPill(")
    assert "clickable(enabled = enabled" in pill, "小胶囊钮的 enabled 没接到 clickable：禁用是假的"
    assert "thinkingStateReason(" in card, "禁用了没给原因"
    assert "Prefs.thinkingEnabled(" in card and "Prefs.setThinkingEnabled(" in card
    assert "Prefs.thinkingLevel(" in card and "Prefs.setThinkingLevel(" in card
    assert "本轮会带上" in card, "已核实状态的措辞必须与网页一致"
    js = WEB_JS.read_text(encoding="utf-8")
    at = js.index("开关与档位是这台设备自己的偏好")
    shared_sentence = js[at:js.index("换设备不同步", at) + len("换设备不同步")]
    assert shared_sentence in card, \
        "「本机偏好」这句两端逐字不同（按网页为准改原生，网页那边别动）"


def test_card_budget_slider_shares_the_panel_map_and_can_edit_gates_cap_only():
    chat = _c("ui/ChatUi.kt")
    card = _block(chat, "private fun ModelCard(")
    assert "Prefs.contextBudgetK(" in card and "Prefs.setContextBudget(" in card
    assert "sp.putString" not in card and "localStorage" not in card, "卡片另存一份预算"
    assert card.index("Prefs.setContextBudget(") < card.index("if (canEdit)"), \
        "预算写口排到了 can_edit 分支之后：共享模型的用户被自己改不了的那一栏连坐了"
    gate = card[card.index("if (canEdit)"):]
    assert "onSaveCaps(" in gate, "上限/能力的写口排到了 canEdit 分支之前：只读成了摆设"
    assert "模型上限" in gate and "共享模型配置只读" in gate
    # Read-only capability copy is short; verify actual independent device controls.
    assert card.index("Prefs.setThinkingEnabled(") < card.index("if (canEdit)")
    assert card.index("Prefs.setThinkingLevel(") < card.index("if (canEdit)")
    panel = _block(chat, "private fun ContextPanel(")
    assert "Prefs.setContextBudget(" in panel


def test_cap_lowering_clamps_budget_and_says_so_once():
    chat = _c("ui/ChatUi.kt")
    rec = _block(chat, "fun reconcileBudgetCap(")
    assert "Prefs.contextBudgetWantedK(" in rec, "拿夹过的读数比上限：那条分支恒不成立"
    assert "stored > capK" in rec
    assert "Prefs.setContextBudget(" in rec, "夹了不写回：本机那份越界值一直躺着"
    assert "budgetClampNote(" in chat
    note = _block(chat, "private fun budgetClampNote(")
    assert "上限降到了" in note and "已经按上限夹小" in note
    assert "budgetClamped = null" in chat, "提示没有「只一次」的收口"


def test_capability_put_body_comes_from_the_full_record():
    chat = _c("ui/ChatUi.kt")
    body = _block(chat, "private fun capabilityBody(")
    for keep in ('put("api_key", "")', "is_default", "base_url", "supports_vision",
                 "max_context_k", "thinking_profile", "thinking_levels", "label"):
        assert keep in body, f"全量 PUT 少了一格：{keep}"
    assert "paid_by" not in body, "paid_by 不该由界面发（ProviderRequest 没这一格）"
    assert '"id"' not in body, "PUT body 不许带 id：路由按 path 钉这一条"
    assert "ProviderRequest" not in body
    access = _c("ui/ConsumerProviderAccess.kt")
    assert "!shared && canEdit" in access and "record.shared == false" in access
    save = _block(chat, "fun saveModelCapabilities(")
    assert "providerRecords[" in save, "写口的记录来源不是那份完整记录缓存"
    assert "capabilityBody(rec" in save
    assert "Api.updateProvider(" not in save and "Api.updateMyProvider(" in save
    assert "consumerMatchesOwnModelRecord(" in save
    loader = _block(chat, "suspend fun loadProviderRecordsNow(")
    assert "loadFullProviderRecords(bootProviderScope, modelRecords, ::hostCurrent," in loader
    assert "onPublished = { providerRecords = it }" in loader
    full_loader = _c("ui/ProviderRecordLoader.kt")
    assert "Api.myProviders(identity)" in full_loader, "记录不是来自 /v1/me/providers"
    assert 'val mine = rows("mine")' in full_loader
    assert 'consumerOwnedProviderIds(mine.map(::consumerProviderRef), rows("shared").map(::consumerProviderRef))' in full_loader
    assert "val out = mine.filter" in full_loader
    assert "remember(navigationStore) { mutableStateOf(mapOf<String, JsonObject>()) }" in chat, \
        "记录缓存不随身份复位：换账号会拿着上一个人的 base_url 往新账号的门里 PUT"


def test_thinking_prefs_are_local_per_identity_with_honest_defaults():
    pf = _c("Prefs.kt")
    assert "fun thinkingEnabled(providerId: String)" in pf
    assert "fun thinkingLevel(providerId: String" in pf
    assert "fun setThinkingEnabled(providerId: String" in pf
    assert "fun setThinkingLevel(providerId: String" in pf
    assert "thinking_prefs_map" in pf, "思考偏好没有自己的 map 键"
    assert '"$uid:$providerId"' in pf, "内键不是「用户:provider」形状：换身份会串"
    assert "val enabled: Boolean = false" in pf
    lvl = _block(pf, "fun thinkingLevel(")
    assert "levels.contains(saved)" in lvl
    assert "levels.contains(thinkingDefault)" in lvl and "levels.first()" in lvl, \
        "档位回落不是「默认档→第一档」：界面上会冒出一个本机存不下的空档位"
    assert 'return ""' in lvl, "没有档位时该给空串，不该编一个假的"
    for stray in ('"thinking_" + providerId', '"thinking:"', 'providerId + "-thinking"'):
        assert stray not in pf, f"自创键形：{stray}"


def test_level_labels_survive_spaces_and_are_not_truncated_locally():
    chat = _c("ui/ChatUi.kt")
    p = _block(chat, "private fun parseThinkingLevels(")
    assert "Regex(" in p or "split(" in p
    assert "，、;" in p or "\\uFF0C" in p, "分隔符集合里没有全角逗号/顿号"
    assert "\\s" not in p, "空白不应切开带空格的档位标签"
    assert "take(3)" not in p and "drop(3)" not in p, "本地截断=替服务端作答"


def test_native_preset_cap_travels_only_with_a_new_draft():
    st = _c("ui/SettingsUi.kt")
    draft = _block(st, "fun draft(): JsonObject")
    assert "editingId.isEmpty() && presetCtxK != null" in draft, \
        "预置上限的条件不是「新建 + 点过预置」：编辑路径会洗掉模型卡那份"
    assert 'put("max_context_k"' in draft, "新建时不带预置上限 = 1000K 被洗成 64K"
    assert "fCtxK" not in st, "表单还留着能改上限的输入框"
    assert "上下文上限（K token）" not in st, "上限输入项没撤干净"
    form = _block(st, "fun openForm(")
    assert "presetCtxK = null" in form, "开单没把预置上限置空：上一单的数会跟着下一单发"
    assert "ps.ctxK" in _c("ui/SettingsUi.kt"), "预置那份上限的取数被删了（新建会落空）"


def test_native_card_text_is_plain_compose_text_only():
    chat = _c("ui/ChatUi.kt")
    for name in ("private fun ModelPickerScreen(", "private fun ModelCard("):
        block = _block(chat, name)
        assert "Text(" in block, f"{name} 没有走 Text"
        for sink in ("Web", "html", "Html", "evaluateJavascript", "AnnotatedString"):
            assert sink not in block, f"{name} 里出现了 {sink}"


def test_c1_force_next_send_requires_current_session_coordinates():
    c = _c("ui/ChatUi.kt")
    ae = _block(c, "afterStreamEnd = {")
    assert "resolveRelayTerminal(sid, epoch, verifiedTerminal, operation," in ae
    assert "navigationCurrent = { origin -> navigation.current(origin.ticket, ::identityCurrent) }" in ae
    assert "identityAndHostCurrent = { origin -> origin.identity == Prefs.requestIdentity() && hostCurrent() }" in ae
    terminal = _block(_c("ui/RelayTerminalCoordinator.kt"), "fun resolveRelayTerminal(")
    for needle in ("origin.ticket.sessionId == sid", "origin.ticket.epoch == epoch",
                   "navigationCurrent(origin)", "identityAndHostCurrent(origin)"):
        assert needle in terminal, f"插话放行的对号支路缺条件：{needle}"
    assert "relayDispatch.takeInterrupt(operation)" in terminal
    assert "relayQueue.retain(origin.key, claim.item)" in terminal and "listOf(item) + rest" in _c("ui/RelayQueueBuckets.kt"), "回队支路不再 unshift 原会话队列"


def test_i1_ring_remember_keys_use_values_not_sizes():
    c = _c("ui/ChatUi.kt")
    keys = _between(c, "val ringInfo = remember(", ") { contextRingInfo(ringCtx, ringInputTokens) }")
    for needle in ("ringProviderId", "ringBudget", "ringPersona", "ringDrop",
                   "ringUsage", "ringClientK"):
        assert needle in keys, f"环 remember 键缺按值项：{needle}"
    for dead in ("lastUsageByKey.size", "contextDropBySession.size",
                 "lastClientKByKey.size", "ringQueue", "queuedK"):
        assert dead not in keys, f"环键还挂着假覆盖 {dead}"


def test_m2_relay_gate_cleared_only_at_stream_end():
    c = _c("ui/ChatUi.kt")
    ae = _block(c, "afterStreamEnd = {")
    assert "resolveRelayTerminal(sid, epoch, verifiedTerminal, operation," in ae
    assert "relayDispatch.takeInterrupt(operation)" in _c("ui/RelayTerminalCoordinator.kt") and "relayDispatch.finish(queuedDispatch)" in c, "收尾入口没统一清防重入闸"
    mr = _block(c, "fun maybeRelay(")
    assert "sessions.any { it.session_id == sessionId }" in mr, \
        "同步段没确保证 ensureSession 直回：可能走进新建会话的挂起路径"
    tail = mr[mr.index("sendNow(item.text, reply = null, queuedDispatch = claim)"):]
    assert "relayDispatch.finish(" not in tail, \
        "清闸挪回 sendNow 之后：busy 置真前的窗口又敞开了"


def test_m3_afterstream_end_survives_cancellation():
    c = _c("ui/ChatUi.kt")
    wc = _block(c, "withContext(NonCancellable)")
    assert "afterStreamEnd(" in wc, \
        "收尾在取消态会被 refreshTaskCard 再抛的 CancellationException 截断"
    assert "runCatching { refreshTaskCard() }" in wc, \
        "任务卡刷新没包 runCatching：取消态下它自己就是那颗炸雷"
    assert wc.index("runCatching { refreshTaskCard() }") < wc.index("afterStreamEnd("), \
        "refreshTaskCard 必须排在 afterStreamEnd 之前（persist 之后顺序不变）"


def test_m4_queue_edit_handoff_preserves_composer_draft_on_queue_writes():
    """Editing the exact unsent row in place never overwrites ordinary/reply draft."""
    c = _c("ui/ChatUi.kt")
    handler = c.split("onEdit = { text ->", 1)[1].split("onDelete =", 1)[0]
    assert "exactPending()" in handler
    assert "relayQueue.edit(pendingKey, item.id)" in handler
    assert "it.copy(text = text," in handler
    assert "input =" not in handler and "pending =" not in handler
    assert "taskFollowup =" not in handler and "attachments =" not in handler


def test_i1_modelinfo_nullable_cells_declare_null():
    api = _c("Api.kt")
    mi = _between(api, "data class ModelInfo(", "data class ModelsResult(")
    assert "val multiplier: String? = null" in mi, \
        "multiplier 非空：服务端对 per_call 定价回 null，整份 /v1/models 会解崩"
    assert "val multiplier: String =" not in mi, "multiplier 又变回非空 String"
    assert "val priced: Boolean = false" in mi, "priced 不会是 null，保持非空 + 默认值"
    mr = _between(api, "data class ModelsResult(", "data class UploadInfo(")
    assert "val default: String? = null" in mr, "ModelsResult.default 的可空形状被改了"
    assert "coerceInputValues" not in _block(api, "private val json = Json {"), \
        "不许用 coerceInputValues 一把糊：那会改全站所有 DTO 的 null 语义（另票）"
    chat = _c("ui/ChatUi.kt")
    assert "multiplier.ifEmpty" not in chat, "对可空格用 ifEmpty：null 那一路没兜住"
    page = _block(chat, "private fun ModelPickerScreen(")
    card = _block(chat, "private fun ModelCard(")
    assert "m.multiplier" not in page and "m.priced" not in page, "默认清单不显示技术计价读数"
    assert 'item.multiplier?.takeIf { it.isNotBlank() } ?: "倍率未知"' in card
    assert 'else "价格未定"' in card, "高级选项不能把未知价格显示为免费"
    credits = CREDITS_PY.read_text(encoding="utf-8")
    at = credits.index("def multiplier_label(")
    assert "return None" in credits[at:credits.index("\ndef ", at)], \
        "倍率标签可空性与 DTO 的约定不一致"


def test_i2_clamp_note_survives_the_status_clear():
    chat = _c("ui/ChatUi.kt")
    assert "fun reconcileBudgetCap(pid: String, capK: Int): Boolean" in chat, \
        "夹紧函数不回报「本轮我说过话」，调用方只能盲清"
    rec = _block(chat, "fun reconcileBudgetCap(")
    spoken = _block(rec, "if (!modelMenuOpen) {")
    assert "setStatus(budgetClampNote(" in spoken and "return true" in spoken, \
        "状态条说了这句话却没回报：下一次清状态照样把它抹掉"
    lm = _block(chat, "suspend fun loadModelsNow(")
    at = lm.index('setStatus("")')
    line = lm[lm.rindex("\n", 0, at) + 1:lm.index("\n", at)]
    assert "providers.any { it.usable }" in line and "!clampedNow" in line, \
        "清状态那句又是无条件的（或没把本轮夹紧记账算进条件）：提示被就地冲掉"
    assert "val clampedNow = reconcileBudgetCap(" in lm, "没接返回值记账，条件就是空头支票"
    assert lm.index("val clampedNow = reconcileBudgetCap(") < at, "顺序反了：先清后记账"


def test_i3_shared_capabilities_are_read_only_in_the_consumer():
    chat = _c("ui/ChatUi.kt")
    card = _block(chat, "private fun ModelCard(")
    assert "val canEdit = consumerCanEditModel(item.shared, item.can_edit)" in card
    assert "if (canEdit) {" in card
    assert "共享模型配置只读" in card
    assert card.index("Prefs.setContextBudget(") < card.index("if (canEdit) {")
    assert card.index("Prefs.setThinkingEnabled(") < card.index("if (canEdit) {")
    assert card.index("Prefs.setThinkingLevel(") < card.index("if (canEdit) {")
    assert card.index("if (canEdit) {") < card.index('ModelMiniPill(if (card.saving) "保存中…" else "保存能力"')
    save = _block(chat, "fun saveModelCapabilities(")
    guard = save.index("consumerCanEditModel(item.shared, item.can_edit)")
    proof = save.index("consumerMatchesOwnModelRecord(id, item.shared, item.can_edit, record)")
    launch = save.index("scope.launch")
    write = save.index("Api.updateMyProvider(")
    assert guard < proof < launch < write
    assert save.index("consumerMatchesOwnModelRecord(id, currentItem.shared, currentItem.can_edit, record)") < write
    assert "Api.updateProvider(" not in save
    assert '"/v1/providers' not in _c("Api.kt")


def test_m1_picking_a_model_and_closing_share_one_teardown():
    chat = _c("ui/ChatUi.kt")
    teardown = _block(chat, "fun closeModelMenu(")
    for needle in ("modelMenuOpen = false", 'modelCardOpen = ""', "budgetClamped = null",
                   "modelSaved = null", 'modelCardError = ""'):
        assert needle in teardown, f"公共收尾缺这一行：{needle}"
    assert "modelManage" not in teardown, "清掉了 modelManage：与 hideModelMenu 的判据反向"
    assert "closeModelMenu()" in _block(chat, "onPick = {"), "换模型没走同一套收尾"
    assert "closeModelMenu()" in _between(chat, "onClose = {\n", "onPick = {"), \
        "× 关单没走同一套收尾：两份收体会漂移"


def test_m6_model_menu_has_a_back_handler():
    chat = _c("ui/ChatUi.kt")
    assert "BackHandler(enabled = modelMenuOpen)" in chat, "模型弹单没有返回键出口"
    bh = _block(chat, "BackHandler(enabled = modelMenuOpen)")
    assert "closeModelMenu()" in bh, "返回键自己另写一套收尾：两个出口会漂移"
    assert "import androidx.activity.compose.BackHandler" in _t("ui/ChatUi.kt")


def test_m4_capability_body_applies_the_patch_after_reading_the_record():
    chat = _c("ui/ChatUi.kt")
    body = _block(chat, "private fun capabilityBody(")
    at = body.index("patch.forEach")
    for needle in ('put("label", str("label"))', 'put("base_url", str("base_url"))',
                   'put("model", str("model"))', 'put("api_key", "")',
                   'put("supports_vision", flag("supports_vision"))',
                   'put("is_default", flag("is_default"))', 'put("max_context_k"',
                   'put("supports_thinking"', 'put("thinking_levels"',
                   'put("thinking_default"', 'put("thinking_profile"', 'put("pricing"'):
        assert needle in body[:at], f"这一格排到了 patch 覆盖之后：保存会把新值洗回旧值 → {needle}"
    assert body[at:].count("put(") == 1, "覆盖之后还有第二处 put：谁赢说不清"
    assert 'patch.forEach { (key, value) -> put(key, value) }' in body


def test_m5_new_controls_carry_minimal_accessibility_semantics():
    raw = _c("ui/ChatUi.kt")
    assert "import androidx.compose.ui.semantics.stateDescription" in _t("ui/ChatUi.kt"), \
        "语义没 import（_c 也会保留 import 行，这里按原文钉，防止有人只在注释里提它）"
    sig = _between(raw, "private fun ModelMiniPill(", "\n    val scheme = MaterialTheme.colorScheme")
    assert 'disabledHint: String = ""' in sig, "禁用原因没由调用方给，只能念一句通用的"
    pill = _block(raw, "private fun ModelMiniPill(")
    assert "stateDescription" in pill and "不可用：" in pill, "禁用态只把颜色调淡，读屏念不出原因"
    card = _block(raw, "private fun ModelCard(")
    slider = _call(card, "Slider(")
    assert "contentDescription" in slider, "预算滑杆没有名字"
    assert "stateDescription" in slider, "预算滑杆没有当前值语义"
    assert "disabledHint = " in card, "卡上被禁的钮没把原因传给读屏"


def test_m2_clamp_uses_unclamped_stored_value_and_persists_the_model_cap():
    """Verify actual preference reads and cap writes, not a historical comment."""
    raw = _c("Prefs.kt")
    shown = _block(raw, "fun contextBudgetK(")
    assert "val cap = 10000" in shown
    assert "budgetMap()[providerId]?.coerceIn(1, cap)" in shown
    assert "fun contextBudgetWantedK(providerId: String): Int = budgetMap()[providerId] ?: 0" in raw
    assert "max_context_k" not in shown and "modelCapK" not in shown
    reconcile = _block(_c("ui/ChatUi.kt"), "fun reconcileBudgetCap(")
    assert "val stored = Prefs.contextBudgetWantedK(pid)" in reconcile
    assert "Prefs.contextBudgetK(" not in reconcile
    assert reconcile.index("if (stored > capK)") < reconcile.index("Prefs.setContextBudget(pid, capK)")
    assert "budgetClamped = Triple(pid, stored, capK)" in reconcile


_AMENDMENT_S2_BANNED_LINE = (
    "界面/发版说明/文档里不许出现「可关闭思考」「思考已关闭」「支持关闭」「三档强度」"
    "这类今天没有对照支持的句子"
)
_AMENDMENT_S2_BANNED_COUNT = 4
_AMENDMENT_S2_BANNED = tuple(re.findall(r"「([^「」]+)」", _AMENDMENT_S2_BANNED_LINE))
NATIVE_BANNED_THINKING_PHRASES = ("可关闭思考", "思考已关闭", "支持关闭", "三档强度")
_PROBE_SIDE_OWN_PHRASES = ("已关闭思考",)
_PROBE_SIDE_NOT_COVERED = ("可关闭思考", "三档强度")

_LEVEL_ARG_CANON = "thinkingLevelForSend(currentProvider()).takeIf { it.isNotEmpty() }"
_LEVEL_ARG_EMPTY_BACKFILL = ("?: \"\"", "?: ''", "orEmpty()", "ifEmpty", "ifBlank",
                             "getOrDefault", "defaultIfBlank")

NATIVE_ROOT = REPO / "android-native"


def _tracked_android_kt():
    """Collect tracked Kotlin source paths; reject missing or empty inventory."""
    import subprocess

    g = subprocess.run(["git", "ls-files", "-z", "android-native"], cwd=str(REPO),
                       capture_output=True, timeout=60)
    assert g.returncode == 0, "问不到 `git ls-files android-native`：同集合比对不许 skip 后当绿"
    tracked = {p.decode() for p in g.stdout.split(b"\0") if p.endswith(b".kt")}
    assert tracked, "`git ls-files android-native` 返回 0 份 .kt：基数钉读不到仓库事实"
    assert not [p for p in tracked if "/build/" in p], f"版本库里躺着 build 中间产物的 .kt：{sorted(tracked)}"
    return tracked


def _native_kt_corpus():
    """Scan all tracked Kotlin files; ignore only paths Git explicitly ignores."""
    on_disk_all = {p.relative_to(REPO).as_posix() for p in sorted(NATIVE_ROOT.rglob("*.kt"))}
    tracked = _tracked_android_kt()
    ignored_on_disk = deliberately_ignored(on_disk_all, tracked, REPO)
    on_disk = on_disk_all - ignored_on_disk
    assert on_disk == tracked, (
        f"禁句语料的射程与仓库事实不同：磁盘扫到 {len(on_disk)} 份（另有 "
        f"{len(ignored_on_disk)} 份被 .gitignore 点名有意不入库、已扣掉，不是漏扫："
        f"{sorted(ignored_on_disk)[:6]}）/ git 记 {len(tracked)} 份，"
        f"只在磁盘（且未被忽略）={sorted(on_disk - tracked)} 只在 git={sorted(tracked - on_disk)}")
    inside = {p.split("nativeapp/", 1)[-1] for p in on_disk}
    assert {"Api.kt", "ui/ChatUi.kt", "Prefs.kt"} <= inside, \
        "禁句扫描缺少必要的 Kotlin 源文件"
    return {rel: _code(REPO / rel) for rel in sorted(on_disk)}


def _call_inner_args(code, anchor):
    """Extract every matching argument list, including quoted strings."""
    spans, at = [], 0
    while True:
        k = code.find(anchor, at)
        if k < 0:
            return spans
        i = code.index("(", k)
        depth, j, quote, esc = 0, i, None, False
        while j < len(code):
            c = code[j]
            if quote:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == quote:
                    quote = None
            elif c in "\"'":
                quote = c
            elif c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        assert depth == 0, f"{anchor} 的圆括号没闭合：实参尺子滑出了函数"
        spans.append(code[i + 1:j])
        at = k + len(anchor)


def _split_top_level_args(inner):
    out, cur, depth, quote, esc = [], [], 0, None, False
    for c in inner:
        if quote:
            cur.append(c)
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == quote:
                quote = None
            continue
        if c in "\"'":
            quote = c
            cur.append(c)
        elif c in "([{":
            depth += 1
            cur.append(c)
        elif c in ")]}":
            depth -= 1
            cur.append(c)
        elif c == "," and depth == 0:
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(c)
    out.append("".join(cur).strip())
    return out


def test_native_send_gate_emits_a_level_only_for_a_verified_record():
    chat = _c("ui/ChatUi.kt")
    g = _block(chat, "private fun thinkingLevelForSend(")
    assert 'if (item == null || item.thinking_status != "verified") return ""' in g, \
        "状态闸不在了（或换了判据）：unverified 也能产出标签，界面就开始说谎"
    assert "Prefs.thinkingEnabled(" in g, "本机开关那道闸没了：关着也发"
    assert "Prefs.thinkingLevel(" in g, "档位没走 Prefs 那唯一的归一口"
    assert "levels.contains(pick)" in g and 'return if (levels.contains(pick)) pick else ""' in g, \
        "没在这条记录**当前**那份清单里复检标签：会发出一个换不出参数的旧标签"
    assert g.index('!= "verified"') < g.index("Prefs.thinkingEnabled("), \
        "本机历史偏好不得盖过服务端能力状态"
    for cache in ("thinkingLevelCount", "levelCount", "cachedLevels", "levelsCache"):
        assert cache not in chat, f"原生缓存了「这条记录有几个档」的副本：{cache}"


def test_native_body_omits_the_key_rather_than_sending_null_or_empty():
    api = _c("Api.kt")
    chat = _c("ui/ChatUi.kt")
    sig = _between(api, "fun chatPayload(", "return obj(")
    assert "thinkingLevel: String? = null" in sig, \
        "形参不是可空+缺省 null：缺省值会被序列化成空的一格"
    assert 'thinkingLevel: String = ""' not in sig, "形参缺省写成了空串"
    assert '"thinking_level" to thinkingLevel?.let { s(it) }' in api, \
        "这一格不是条件插入：没走 obj() 的 null 跳过，就会带出一个空值"
    for shape in ('put("thinking_level"', '"thinking_level" to JsonPrimitive',
                  "thinkingLevel?.let { JsonPrimitive", '"thinking_level" to JsonNull'):
        assert shape not in api, f"请求体里出现了无条件/空值形状：{shape}"
    assert "JsonNull" not in api[api.index("fun chatPayload("):api.index("suspend fun chat(payload")], "用 JsonNull 占位＝发了一个 null 格而不是省略"
    rs = _block(chat, "fun streamInto(")
    assert "thinkingLevelForSend(currentProvider())" in rs, \
        "发送点没现读这条记录再问闸（用了缓存副本或干脆没问）"
    assert ".takeIf { it.isNotEmpty() }" in rs, "空串没转成 null：省略会退化成发 \"\""
    corpus = _native_kt_corpus()
    slots = [(rel, " ".join(_split_top_level_args(inner)[-2].split()))
             for rel, text in corpus.items()
             for inner in _call_inner_args(text, "Api.chatPayload(")]
    assert len(slots) == 1, \
        f"全树 `Api.chatPayload(` 的发送点应是 1 处，实得 {len(slots)} 处：{[r for r, _ in slots]}"
    where, slot = slots[0]
    assert slot == _LEVEL_ARG_CANON, \
        f"发送点档位实参不是那一整串（{where}）：这一格只许『闸产出 → 空串转 null』，尾巴不接加工：{slot}"
    for shape in _LEVEL_ARG_EMPTY_BACKFILL:
        assert shape not in slot, \
            f"档位实参接了『把空值补成空串』的尾巴 {shape}（{where}）：请求体会带上空的 thinking_level"
    assert sum(t.count("fun chatPayload(") for t in corpus.values()) == 1, \
        "chatPayload 的定义开了第二份签名：两处各自决定这一格发不发"


def test_native_card_promise_comes_from_the_same_gate_and_never_promises_a_lie():
    chat = _c("ui/ChatUi.kt")
    card = _block(chat, "private fun ModelCard(")
    assert "val willSendLevel = thinkingLevelForSend(item)" in card, \
        "卡片自己算了一遍会带什么：卡上说会带上、请求里没有那一格就是界面说谎"
    assert '本轮会带上「${willSendLevel.ifEmpty { "不带上思考参数" }}」' in card, \
        "verified 那一支的承诺没接闸：开关关着也承诺要带"
    assert "这一档今天还没接进请求体" not in chat, \
        "界面说明与实际请求字段不一致"
    note = _block(chat, "private fun thinkingStaleLevelNote(")
    assert "thinkingLevelForSend(" in note, "回落说明没问发送判据，自己判了一份真相"
    assert "if (willSend.isEmpty())" in note, "少了一道「本轮不发」的分支"
    assert note.index("不发档位这一格") < note.index("这一轮按默认档"), \
        "发送承诺不应排在不发送分支之前"
    assert "这一轮按默认档" in note and "本机开关没开" in note and "这条记录未核实" in note, \
        "回落那句没交代为什么不发"
    inactive = _block(chat, "private fun thinkingInactiveNote(")
    assert "参数不生效：这一轮请求里不会带上档位" in inactive, \
        "偏好已启用但当前能力未核实时应显示参数不会发送"
    assert 'if (item.thinking_status == "verified") return ""' in inactive, \
        "已核实那一支还说「参数不生效」：两句相邻说明自相矛盾"


def test_native_kotlin_copy_is_free_of_banned_thinking_phrases():
    """Check user-visible Kotlin strings across the entire tracked source corpus."""
    assert len(_AMENDMENT_S2_BANNED) == _AMENDMENT_S2_BANNED_COUNT, \
        f"规范措辞清单只有 {len(_AMENDMENT_S2_BANNED)} 味，点名应是 " \
        f"{_AMENDMENT_S2_BANNED_COUNT} 味：清单来源本身被改窄了（{_AMENDMENT_S2_BANNED}）"
    assert len(NATIVE_BANNED_THINKING_PHRASES) == len(_AMENDMENT_S2_BANNED), \
        f"扫描只吃了 {len(NATIVE_BANNED_THINKING_PHRASES)} 条，预期 " \
        f"{len(_AMENDMENT_S2_BANNED)} 味：漏掉的那句写进界面没有任何锁会红"
    assert set(NATIVE_BANNED_THINKING_PHRASES) == set(_AMENDMENT_S2_BANNED), \
        f"扫描清单与规范措辞清单不同：扫描集合 {set(NATIVE_BANNED_THINKING_PHRASES)} / " \
        f"预期集合 {set(_AMENDMENT_S2_BANNED)}"
    corpora = _native_kt_corpus()
    assert len(corpora) >= 20, f"全树只扫到 {len(corpora)} 份 .kt：walk 到空目录也算『没有违规』"
    for banned in NATIVE_BANNED_THINKING_PHRASES:
        for name, text in corpora.items():
            assert banned not in text, f"{name} 里出现禁句「{banned}」：今天没有一条记录能说关闭"


def test_banned_phrase_lists_are_cross_pinned_across_web_native_and_probe():
    """Compare copy restrictions across clients and the provider probe. Matching replicas cannot independently validate a simultaneous change to the canonical wording."""
    from tests import test_v0391_web_cockpit_ui as web

    assert web._AMENDMENT_S2_BANNED_LINE == _AMENDMENT_S2_BANNED_LINE, \
        "网页和原生的界面措辞限制不一致"
    assert set(web.BANNED_THINKING_PHRASES) == set(NATIVE_BANNED_THINKING_PHRASES) == \
        set(_AMENDMENT_S2_BANNED), \
        f"三份清单不再是同一份：网页 {set(web.BANNED_THINKING_PHRASES)} / 原生 " \
        f"{set(NATIVE_BANNED_THINKING_PHRASES)} / 规范措辞 {set(_AMENDMENT_S2_BANNED)}"
    assert len(web.BANNED_THINKING_PHRASES) == len(NATIVE_BANNED_THINKING_PHRASES) == \
        _AMENDMENT_S2_BANNED_COUNT, "某一端被改窄/改宽：跨端等式的基数不再一致"
    src = (REPO / "backend" / "tests" / "test_v0391_thinking_mapping.py").read_text(
        encoding="utf-8")
    at = src.index("def test_no_label_or_proved_claim_says_the_switch_is_off(")
    found = re.search(r"banned = \(([^)]*)\)", src[at:at + 1200])
    assert found, "读不到探针那把禁句锁的清单（改名/挪走/换了写法）：互钉不许 skip 后当绿"
    probe_list = tuple(a or b for a, b in
                       re.findall(r'"([^"]*)"|\'([^\']*)\'', found.group(1)))
    assert probe_list, "探针那份禁句清单是空的"
    assert set(probe_list) <= set(_AMENDMENT_S2_BANNED) | set(_PROBE_SIDE_OWN_PHRASES), \
        f"探针禁句冒出没登记过的措辞：{sorted(set(probe_list) - set(_AMENDMENT_S2_BANNED) - set(_PROBE_SIDE_OWN_PHRASES))}"
    assert set(_AMENDMENT_S2_BANNED) - set(probe_list) == set(_PROBE_SIDE_NOT_COVERED), \
        f"探针的射程变了：现在它不覆盖 {sorted(set(_AMENDMENT_S2_BANNED) - set(probe_list))}，" \
        f"登记的是 {sorted(_PROBE_SIDE_NOT_COVERED)}——谁少了谁都得写进这两份登记，别让它静默漂"

