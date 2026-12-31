package xyz.fenever.assistant.nativeapp.ui

import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Checkbox
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TimePicker
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.material3.rememberTimePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.DialogWindowProvider
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.LifecycleOwner
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import xyz.fenever.assistant.nativeapp.Api
import xyz.fenever.assistant.nativeapp.ApiException
import xyz.fenever.assistant.nativeapp.AuthResult
import xyz.fenever.assistant.nativeapp.BuildConfig
import xyz.fenever.assistant.core.ExportName
import xyz.fenever.assistant.nativeapp.export.ExportTracker
import xyz.fenever.assistant.nativeapp.export.ExportIntent
import xyz.fenever.assistant.nativeapp.export.SessionDownloads
import xyz.fenever.assistant.nativeapp.ModelInfo
import xyz.fenever.assistant.nativeapp.MessageScope
import xyz.fenever.assistant.nativeapp.Prefs
import xyz.fenever.assistant.nativeapp.PersonalUsageSnapshot
import xyz.fenever.assistant.nativeapp.verifiedHistory
import xyz.fenever.assistant.nativeapp.outcomeBreakdown
import xyz.fenever.assistant.nativeapp.tokenBreakdown
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import xyz.fenever.assistant.nativeapp.ReminderChannels
import xyz.fenever.assistant.nativeapp.ReminderScheduler
import xyz.fenever.assistant.nativeapp.ReminderStore
import xyz.fenever.assistant.nativeapp.ReminderPageAuthority
import xyz.fenever.assistant.nativeapp.update.Updater
import xyz.fenever.assistant.nativeapp.theme.text3Color
import java.io.File

/* 设置弹层 = 网页 index.html 的 #settings 一块（.set-sheet → .set-bar → .set-scroll
 * → .set-group/.set-card/.set-row → 二级页 .set-view#setPages）的原生化。
 * 一级列表 + 五个二级页在同一张弹层里换 view（网页原话：谁都不该是第二个弹窗），
 * 行序、文案、值槽、›/⇅/↗ 后缀、按钮集合与 app.js 的渲染函数逐处对齐：
 * - 一级：syncSetIdentity/renderModelSelect+chatNote/syncPersonaChip/
 *   exportCurrent/loadRemindersVal/renderAboutRows/applyTheme/connInfo/logoutCurrent
 *   （syncCtxRow 那一行 不在这里了：预算与上限搬到「选择模型」的模型卡，
 *   设置页再放一份就是两个真相）
 * - accounts=renderAccounts　providers=loadProviders+providerRow+provForm
 * - persona/memory=loadMemories　reminders=renderReminders+reminderStatusCard
 * 数值走向极简原生：一级列表为 52dp 行 + 1px 发丝线，二级页用统一顶栏与表面卡；
 * 行序、文案、值槽、›/⇅/↗ 后缀、按钮集合与 app.js 的渲染函数仍逐处对齐。
 */

/** 原生有每个人的 Bearer 令牌，「切换账号」可以静默换人（网页 Cookie 装不下第二个人，
 *  只能逼人重输密码——那是方案 C 的限制，不是我们的取舍）。换完要求重建聊天壳，
 *  MainActivity 看到这一枚旗标就把 ChatScreen 整个重挂（等价网页 location.reload）。 */
internal var reenterRequested = false

/* 进程级设置缓存：设置弹层每次打开都重新进组合，remember 的初值从空起算，
 * 首帧必然先画一帧等待态（"正在读取…/计算中…"）再跳成真值——这就是"打开设置卡一下"
 * 的观感来源。这里把上一次成功读到的值按 owner 存一份，重进直接用它起算，后台照常
 * 刷新；换身份（owner 变了）整份失效，绝不把上一个人的条数/清单画给下一个人。
 * 缓存只当首帧初值用，不是第二真相：刷新成功即覆盖，失败留着旧值但错误照说。
 *
 * 约束：
 * ① 属主校验——在途刷新协程被换身份取消之前，若已完成网络等待、只剩同步尾巴，
 *   尾巴可能在 adopt() 清空之后落一笔旧 owner 的缓存。凡按 owner 隔离的写入
 *   一律走下面带 who 的 setter：落笔前比对当前 owner，不一致就丢。
 *   cacheBytes 是设备级事实（不随身份失效），不在这套闸里。
 * ② 跨线程可见性——写入发生在后台协程恢复的那一拍，读取发生在组合帧；
 *   字段统一 @Volatile（cacheBytes 是 long，没有它连"理论上的撕裂"都不该赌）。
 * ③ loaded 位——"加载过且为空"和"还没加载"是两回事：0 供应商的人
 *   重进不该再闪一帧"正在读取…"。provListLoaded 按 owner 记录。
 * 长期记忆与日程已各自迁入身份+来源+代际作用域缓存；模型后续独立迁移。 */
private object SettingsCache {
    @Volatile var cacheBytes = -1L
}

internal fun currentProviderScope(): ProviderScopeKey? = synchronized(Prefs) {
    val identity = Prefs.requestIdentity()
    if (identity.owner.isBlank()) return@synchronized null
    val role = Prefs.readIdentities().firstOrNull { it.userId == identity.owner }?.role
        ?: return@synchronized null
    ProviderScopeKey(identity.owner, identity.server, identity.generation, role == "admin")
}
private fun captureProviderDefault(scope: ProviderScopeKey): MessageScope? = synchronized(Prefs) {
    if (currentProviderScope() != scope) return@synchronized null
    val identity = RenewalIdentity(scope.owner, scope.server, scope.generation)
    Prefs.latestRenewalScope(identity)?.let { MessageScope(scope.owner, scope.server, it) }
}
private val providerCache = ScopedProviderCatalog<ProvRow, Preset>()
private val providerRepository = ProviderReadRepository { Api.myProviders() }
private val modelsRepository = ProviderReadRepository { Api.models() }

// Depends on the noncredential identity/generation accessor, not a bearer token.
private fun currentMemoryScope(): MemoryScopeKey? = Prefs.requestIdentity().takeIf { it.owner.isNotBlank() }?.let {
    MemoryScopeKey(it.owner, it.server, it.generation)
}

private val memoryCache = ScopedMemoryCache<JsonObject>()
private fun MemoryScopeKey.renewalIdentity() = RenewalIdentity(owner, server, generation)
private val memoryReads = MemoryReadRepository<JsonElement>(
    { scope, limit -> Api.listMemory(limit, scope.renewalIdentity()) },
    { scope, query, topK -> Api.searchMemory(query, topK, scope.renewalIdentity()) }
)

private val SET_PAGES = mapOf(
    "providers" to "模型服务", "accounts" to "账户", "account-details" to "账号资料", "persona" to "角色设定",
    "memory" to "长期记忆", "reminders" to "提醒", "schedule" to "日程",
    "feedback" to "反馈", "tasks" to "任务中心", "automations" to "定时任务", "personalusage" to "我的用量",
)

/* ：「关于」页对外的三句话在这里只写一遍，网页侧
 * backend/app/web/static/index.html 的「关于」组写的是同一串字面量——
 * 逐字同值由 backend/tests/test_about_page_contract.py 判。
 * 为什么值得为三行字立一条锁：手机上说一套、浏览器里说另一套，谁都不会报错，
 * 只有真想去看代码、去看许可证的那个人会撞上，而那时他已经不信任这一屏了。 */
private const val ABOUT_TAGLINE = "Fenver：跑在你自己服务器上的个人 Agent 助理"
private const val ABOUT_REPO_HOST = "github.com/abonla599/fenver"
private const val ABOUT_REPO_URL = "https://github.com/abonla599/fenver"
private const val ABOUT_LICENSE = "Apache-2.0"

@Composable
internal fun SettingsSheet(page: String, cachedProviders: List<ModelInfo>,
                  cachedProviderScope: ProviderScopeKey?,
                  accountIdentity: RenewalIdentity, accountHostCurrent: () -> Boolean,
                  variantRouteToken: Any, variantRouteCurrent: () -> Boolean,
                  accountAvatar: AvatarController, onEditAccountAvatar: () -> Unit,
                  taskReceiptScope: TaskReceiptScope? = null,
                  taskSessionId: String? = null, onSupplementTask: ((String) -> Unit)? = null,
                  scheduledTarget: xyz.fenever.assistant.nativeapp.ScheduledAutomationTarget? = null,
                  onOpenRelatedAutomationChat: ((String) -> Unit)? = null,
                  onRefreshAccountAvatar: () -> Unit,
                  onOpenPage: (String?) -> Unit,
                  onRequireAuth: (String) -> Unit, onOpenUrl: (String) -> Unit,
                  onModelsChanged: () -> Unit, onLoggedOut: () -> Unit,
                  canExport: Boolean) {
    val scope = rememberCoroutineScope()

    /* 弹层内容自带走/留的动画，窗口层再叠一套系统默认动画就成了两段；
     * 只关窗口动画，返回键、遮罩与内容行为一概不动。 */
    val view = LocalView.current
    DisposableEffect(view) {
        val window = (view.parent as? DialogWindowProvider)?.window
        window?.setWindowAnimations(0)
        onDispose { }
    }

    // ---------- 跨页共享的状态（对照 app.js 的 state / 各 sync* 函数） ----------
    var identityTick by remember { mutableIntStateOf(0) }          // 名单/身份变了就 ++
    var note by remember { mutableStateOf("") }                     // 网页的 setStatus 落点
    var noteErr by remember { mutableStateOf(false) }
    // 弹层每次打开都会重新进组合，若从空列表起算，第一帧必然先画「读取中」再跳成
    // 真实模型（避免设置页重复加载导致闪动）。ChatScreen 冷启动已经拉过 /v1/models，
    // 这里直接用它当首帧，后台刷新照旧。
    val providerScope = currentProviderScope()
    providerCache.adopt(providerScope)
    val warmValid = providerScope != null && cachedProviderScope == providerScope
    val warmProviders = if (warmValid) cachedProviders else emptyList()
    var providers by remember(providerScope) { mutableStateOf(warmProviders) }
    var serverDefault by remember(providerScope) { mutableStateOf<String?>(null) }
    val modelReads = remember(providerScope) { ProviderReadCycle(providerScope) }
    DisposableEffect(modelReads) { onDispose { modelReads.dispose() } }
    // 先把缓存认领到当前身份（换人整份作废），再用它当首帧初值——
    // 命中缓存时这一帧直接是旧真值，后台刷新只负责把它变得更准，不再有空窗。
    // 这一次组合对应的属主。凡是要往 SettingsCache 落笔的协程/回调
    // 都扣下它，写前经 setter 比对——换身份后在途刷新的同步尾巴不许写进新人的缓存。
    val memoryScope = currentMemoryScope()
    memoryCache.adopt(memoryScope)
    val cachedMemory = memoryCache.snapshot(memoryScope)
    var memoryCount by remember(memoryScope) { mutableStateOf(cachedMemory.count) }
    val countReads = remember(memoryScope) { MemoryReadCycle(memoryScope) }
    DisposableEffect(countReads) { onDispose { countReads.dispose() } }
    val scheduleScope = currentScheduleScope()
    var scheduleVal by remember(scheduleScope) { mutableStateOf(cachedScheduleValue(scheduleScope)) }

    /* 每页各存一份滚动位置：主列表滑到靠下 → 点进任意子页 → 返回，不再弹回顶部
       （避免返回时丢失滚动位置）。弹层切页时整体不离开
       组合，这份 map 随它存活；页名做 key，主列表是 ""，各子页互不串位。 */
    val scrollByPage = remember { mutableStateMapOf<String, ScrollState>() }
    val pageScroll = scrollByPage.getOrPut(page) { ScrollState(0) }

    fun setStatus(t: String, err: Boolean = false) { note = t; noteErr = err }
    /* 首拉有没有回来过：缓存为空时 providers 也是空的，那不等于"服务端没有模型"。
     * 把"还没读到"说成「服务端还没有可用的模型」，
     * 人会去添加重复的模型服务；读取中就说读取中。有缓存时直接算已加载。 */
    var modelsLoaded by remember(providerScope) { mutableStateOf(warmValid) }
    fun reloadProviders(notifyParent: Boolean = true) {
        val ticket = modelReads.begin(currentProviderScope()) ?: return
        scope.launch {
            fun current() = modelReads.current(ticket, currentProviderScope())
            try {
                val r = modelsRepository.read(ticket) { current() } ?: return@launch
                if (!current()) return@launch
                providers = r.models
                serverDefault = r.default
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                // A failed refresh never erases the warm list.
            } finally {
                if (current()) {
                    modelsLoaded = true
                    if (notifyParent) onModelsChanged()
                }
            }
        }
    }

    // Keep the model and memory requests independent; neither is a precondition
    // of the other's first frame. Changing a memory identity also starts a new read.
    LaunchedEffect(countReads) {
        val ticket = countReads.begin("", currentMemoryScope()) ?: return@LaunchedEffect
        val cacheTicket = memoryCache.beginCount(ticket) ?: return@LaunchedEffect
        fun current() = countReads.current(ticket, currentMemoryScope())
        try {
            val el = memoryReads.read(ticket, ::current) ?: return@LaunchedEffect
            // Preserve the previous count-only parsing: only a memories array is a count.
            val arr = (el as? JsonObject)?.get("memories") as? JsonArray
            if (arr != null && current()) {
                val c = memoryCountLabel(arr.size)
                if (memoryCache.publishCount(cacheTicket, c, currentMemoryScope()) && current())
                    memoryCount = c
            }
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            // Keep the previous successful count. MemoryPage surfaces its read failures.
        }
    }
    LaunchedEffect(modelReads) { reloadProviders(false) }
    LaunchedEffect(Unit) {
        /* 这里不再拉 /health 的 build 往「版本」那一行拼。以前这一行是
         * 「壳 · 服务端 」两个号码并排，而 build 那截本身就是
         * `git describe` 出来的 vX.Y.Z——在一部手机上，它长得和一个"我能装的版本"
         * 一模一样，但它装不到手机上（能装的只有壳，且由「版本」行里那颗「发现新版本」按钮报）。
         * 版本行仅显示已安装及可安装版本，避免混合不相干的服务端构建号。
         * /health 的 build 字段本身没动（换包验收与 tools\pre_tag_gate.py 都读它），
         * 此处不显示服务端构建号。 */

        /* 进入设置页静默检查更新。
         * 它是这一屏的一次性副作用（LaunchedEffect(Unit) 只在首次组合时跑一次），
         * 不是按钮、不置任何"检查中"状态——所以这一行永远不会闪"正在检查"。
         * 问不到就什么都不发生；重进设置由 Updater 那边的 30 分钟闸挡住，不重复打网络。
         * 只有真问到新版本时，Updater.available 才会让上面那颗按钮出现。 */
        Updater.offer()
    }

    // 设置页顶到最上面 —— 弹层高度不再封顶 600dp，直接铺满整屏
    Column(Modifier.fillMaxWidth().fillMaxHeight()
        .padding(bottom = 18.dp)) {
        SetBar(page, onOpenPage)
        if (note.isNotEmpty()) {
            Text(note, fontSize = 13.sp,
                color = if (noteErr) MaterialTheme.colorScheme.error else
                    MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 6.dp))
        }
        // 一级列表整行铺满（行内自带 16dp 内距）；二级页保留页面边距。
        Column(Modifier.weight(1f).fillMaxWidth().verticalScroll(pageScroll),
            horizontalAlignment = Alignment.CenterHorizontally) {
            Column(Modifier.widthIn(max = 560.dp).fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 12.dp)) {
                when (page) {
                    "providers" -> key(providerScope) {
                        ProvidersPage(providerScope, onChanged = { reloadProviders() })
                    }
                    "account-details" -> AccountDetailsPage(accountIdentity, accountHostCurrent,
                        accountAvatar, onEditAccountAvatar, onRefreshAccountAvatar,
                        onOpenPage, onRequireAuth, onLoggedOut)
                    "personalusage" -> key(accountIdentity) {
                        PersonalUsagePage(accountIdentity) { variantRouteCurrent() && accountHostCurrent() }
                    }
                    "accounts" -> AccountsPage(identityTick, accountIdentity, accountHostCurrent,
                        onTick = { identityTick++ },
                        onSwitched = { reenterRequested = true; onLoggedOut() })
                    "persona" -> PersonaPage(onNote = { setStatus(it) },
                        onClose = { onOpenPage("") })
                    "memory" -> key(memoryScope) {
                        MemoryPage(memoryScope, onCountChanged = {
                            if (currentMemoryScope() == memoryScope) memoryCount = it
                        }, onNote = { setStatus(it, true) })
                    }
                    "tasks" -> CompositionLocalProvider(LocalTaskReceipts provides taskReceiptScope) {
                        TaskCenterPage(onRequireAuth, onScrollTop = {
                            scope.launch { pageScroll.scrollTo(0) }
                        }, taskSessionId = taskSessionId, onSupplement = onSupplementTask)
                    }
                    "automations" -> ScheduledActionsPage(accountIdentity, scheduledTarget,
                        onScrollTop = { scope.launch { pageScroll.scrollTo(0) } },
                        hostCurrent = { variantRouteCurrent() && accountHostCurrent() },
                        onRequireAuth = onRequireAuth, onOpenRelatedChat = onOpenRelatedAutomationChat, createSessionId = taskSessionId)
                    "schedule" -> SchedulePage(onNote = { t, err -> setStatus(t, err) },
                        onRequireAuth = onRequireAuth,
                        onValChanged = {
                            if (currentScheduleScope() == scheduleScope) scheduleVal = it
                        })
                    "feedback" -> FeedbackPage(accountIdentity, { variantRouteCurrent() && accountHostCurrent() },
                        onNote = { t, err -> setStatus(t, err) },
                        onClose = { onOpenPage("") })
                    "reminders" -> key(accountIdentity) {
                        RemindersPage(accountIdentity, accountHostCurrent, onNote = { t, err -> setStatus(t, err) })
                    }
                    else -> if (VariantSettingsExtras.handles(page)) {
                        VariantSettingsExtras.Page(variantRouteToken, accountIdentity, variantRouteCurrent,
                            onClose = { onOpenPage("") })
                    } else SettingsList(onOpenPage, onOpenUrl,
                        accountIdentity = accountIdentity, accountHostCurrent = accountHostCurrent,
                        accountAvatar = accountAvatar, providerScope = providerScope, providers = providers, memoryCount = memoryCount,
                        scheduleVal = scheduleVal,
                        identityTick = identityTick,
                        modelsLoading = !modelsLoaded,
                        onTick = { identityTick++ }, onNote = { t, err -> setStatus(t, err) },
                        onModelsChanged = { reloadProviders() }, canExport = canExport)
                }
            }
        }
    }
}

/* ---------------- 弹层头：56dp 统一顶栏，二级页用返回，一级页用关闭 ---------------- */
@Composable
private fun SetBar(page: String, onOpenPage: (String?) -> Unit) {
    if (page.isNotEmpty()) {
        FenverTopBar(title = VariantSettingsExtras.title(page) ?: SET_PAGES[page] ?: "设置", onBack = { onOpenPage("") })
    } else {
        FenverTopBar(title = "设置", leading = { Spacer(Modifier.width(8.dp)) },
            actions = {
                FenverTopBarAction(onClick = { onOpenPage(null) }) {
                    FenverIcon(FenverIcon.Close, MaterialTheme.colorScheme.onSurfaceVariant,
                        Modifier.size(20.dp).semantics { contentDescription = "关闭设置" })
                }
            })
    }
}

/* ---------------- 一行的积木（.set-row / .set-card / .set-group / .set-mini） ---------------- */

/** 触感反馈的取用点（借鉴 WorkBuddy 的「触感反馈」开关）：设置页里所有
 *  可点的行、分段与开关共用这一条；关掉总闸后各处都静默。
 *  走 View 平台的 performHapticFeedback 而不是 Compose 的 LocalHapticFeedback——
 *  后者在本工程锁定的 BOM 2024.06 里 import 不解析（CI 实测），前者是它的地基。 */
@Composable
private fun rememberSetHaptic(): () -> Unit {
    val view = LocalView.current
    return {
        if (Prefs.hapticsEnabled) {
            view.performHapticFeedback(android.view.HapticFeedbackConstants.VIRTUAL_KEY)
        }
    }
}

/** WorkBuddy 那颗绿色开关的原生对位：轨道吃强调色，白点走两端。
 *  不复用 Material3 Switch——它的默认配色与本页深浅档都不贴，形状也不同。 */
@Composable
private fun SetSwitch(on: Boolean, onChange: (Boolean) -> Unit) {
    val haptic = rememberSetHaptic()
    val scheme = MaterialTheme.colorScheme
    Box(Modifier.width(46.dp).height(28.dp).clip(CircleShape)
        .background(if (on) scheme.primary else scheme.outline)
        .clickable { haptic(); onChange(!on) }
        .padding(3.dp),
        contentAlignment = if (on) Alignment.CenterEnd else Alignment.CenterStart) {
        Box(Modifier.size(22.dp).background(Color.White, CircleShape))
    }
}

@Composable
private fun SetCard(content: @Composable ColumnScope.() -> Unit) {
    FenverSurface(
        modifier = Modifier.fillMaxWidth(),
        color = MaterialTheme.colorScheme.surface,
        shape = RoundedCornerShape(22.dp),
    ) {
        Column(Modifier.fillMaxWidth().padding(vertical = 4.dp), content = content)
    }
}

@Composable
private fun SetGroup(title: String) {
    Text(title, style = MaterialTheme.typography.labelLarge,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.padding(start = 12.dp, top = 20.dp, bottom = 8.dp))
}

/** 网页 .pane-note（13px / --text-2 / 下留白 14px）的原生化，与 SetGroup 同样的左边距。
 *  起「关于」用它念那句定位语——那一句在网页里就是组标题下面的一条注脚，
 *  不是卡片里的一行：它要说的是"这一组在讲什么"，而不是"这里有个能点的东西"。 */
@Composable
private fun SetNote(text: String, inset: Dp = 16.dp) {
    Text(text, fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.padding(start = inset, end = 16.dp, bottom = 14.dp))
}

/** 设置行：52dp、16dp 内距、FenverRow 承载；danger 只有退出登录一处，需红字单独排。
 *  图标约定：行首/行尾从 Unicode 字形换成 FenverIcon——同一语义在所有页面用同一枚，
 *  trailing=null 表示该行没有行尾附属（原 trailing=""）。 */
@Composable
private fun SetRow(ico: FenverIcon, label: String,
                   divider: Boolean = true,
                   danger: Boolean = false, plain: Boolean = false,
                   trailing: FenverIcon? = FenverIcon.ChevronRight,
                   valSlot: (@Composable () -> Unit)? = null,
                   onClick: () -> Unit = {}) {
    val scheme = MaterialTheme.colorScheme
    val haptic = rememberSetHaptic()
    val click: (() -> Unit)? = if (plain) null else ({ haptic(); onClick() })
    if (danger) {
        Row(Modifier.fillMaxWidth()
            .then(if (plain) Modifier else Modifier.clickable { haptic(); onClick() })
            .heightIn(min = 52.dp).padding(horizontal = 16.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Box(Modifier.size(20.dp), contentAlignment = Alignment.Center) {
                FenverIcon(ico, scheme.error, Modifier.size(20.dp))
            }
            Text(label, style = MaterialTheme.typography.bodyLarge, color = scheme.error,
                maxLines = 1, overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f))
            valSlot?.invoke()
            trailing?.let { FenverIcon(it, text3Color(), Modifier.size(16.dp)) }
        }
        if (divider && !plain) {
            Box(Modifier.fillMaxWidth().height(1.dp).background(scheme.outline))
        }
        return
    }
    FenverRow(
        title = label,
        leading = {
            FenverIcon(ico, scheme.primary, Modifier.size(20.dp))
        },
        trailing = {
            Row(verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                valSlot?.invoke()
                trailing?.let { FenverIcon(it, text3Color(), Modifier.size(16.dp)) }
            }
        },
        onClick = click,
        divider = divider && !plain,
        minHeight = 60.dp,
    )
}

@Composable
private fun SetValText(text: String) {
    if (text.isNotEmpty()) {
        Text(text, style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 2,
            overflow = TextOverflow.Ellipsis, modifier = Modifier.widthIn(max = 144.dp),
            textAlign = TextAlign.End)
    }
}

/** .set-mini：胶囊小按钮（去设置/取消/切换账号/删除账号）。del=true 描红。
 *  图标约定：原来写进文案前缀的字形（✎ ⚡ ★ ◎ ×）换成 icon 槽里的 FenverIcon，
 *  胶囊文字只留语素本身。 */
@Composable
private fun SetMini(text: String, icon: FenverIcon? = null,
                    del: Boolean = false, enabled: Boolean = true,
                    onClick: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val c = when {
        !enabled -> text3Color()
        del -> scheme.error
        else -> scheme.onSurfaceVariant
    }
    Box(Modifier.clip(CircleShape)
        .border(1.dp, c, CircleShape)
        .then(if (enabled) Modifier.clickable(onClick = onClick) else Modifier)
        .padding(horizontal = 12.dp, vertical = 9.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(5.dp)) {
            if (icon != null) FenverIcon(icon, c, Modifier.size(14.dp))
            Text(text, fontSize = 12.5.sp, color = c)
        }
    }
}

/** .btn-primary 的小号对位：实底强调色 + onPrimary 字。icon 槽同 SetMini（字形前缀收进图标语言）。 */
@Composable
private fun SetMiniPrimary(text: String, icon: FenverIcon? = null,
                           enabled: Boolean = true, onClick: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Box(Modifier.clip(CircleShape)
        .background(scheme.primary)
        .border(1.dp, scheme.primary, CircleShape)
        .then(if (enabled) Modifier.clickable(onClick = onClick) else Modifier)
        .padding(horizontal = 14.dp, vertical = 9.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(5.dp)) {
            if (icon != null) FenverIcon(icon, scheme.onPrimary, Modifier.size(14.dp))
            Text(text, fontSize = 12.5.sp,
                color = scheme.onPrimary.copy(alpha = if (enabled) 1f else 0.6f))
        }
    }
}

/* ---------------- 一级列表（index.html #setList 逐行） ---------------- */

@Composable
private fun SettingsList(onOpenPage: (String?) -> Unit,
                         onOpenUrl: (String) -> Unit,
                         accountIdentity: RenewalIdentity, accountHostCurrent: () -> Boolean,
                         accountAvatar: AvatarController, providerScope: ProviderScopeKey?, providers: List<ModelInfo>, memoryCount: String,
                         scheduleVal: String,
                         identityTick: Int,
                         modelsLoading: Boolean,
                         onTick: () -> Unit,
                         onNote: (String, Boolean) -> Unit,
                         onModelsChanged: () -> Unit, canExport: Boolean) {
    val scope = rememberCoroutineScope()
    val ctx = LocalContext.current
    val accountActions = remember(accountIdentity) { AccountPageAuthority(accountIdentity) }
    DisposableEffect(accountActions) { onDispose { accountActions.dispose() } }
    fun accountCurrent() = accountHostCurrent() && accountActions.current(Prefs.requestIdentity())

    val defaultActions = remember(providerScope) { ProviderReadCycle(providerScope) }
    DisposableEffect(defaultActions) { onDispose { defaultActions.dispose() } }

    // ---------- 导出：一次点击汇到 startExport ----------
    // 落点是 App 私有外部目录（M-8 第 5 条）：公共 Downloads 里的整段对话对
    // 其他应用可读，私有目录不需要存储权限，也不再走授权框那条分支。
    val exportIdentity = Prefs.requestIdentity()
    fun startExport(sid: String) {
        val intent = ExportIntent(exportIdentity, sid)
        if (!intent.current(Prefs.requestIdentity())) return
        scope.launch {
            runCatching {
                // 先取服务端标题再签票：标题拿不到就不浪费一张一次性票据；
                // 用服务端算好的 title 而不是本地消息重切，避免第二份截断规则。
                val detail = Api.getSessionForExport(sid, intent.identity)
                check(detail.session_id == sid) { "会话已变化，请刷新后重试" }
                val title = detail.title
                val ticket = Api.exportTicket(sid, intent.identity)
                if (!ExportName.isTicketPath(ticket.path))
                    throw IllegalStateException("服务端给的票据形状不对")
                val fileName = ExportName.exportFileName(title)
                var queued = false
                check(intent.current(Prefs.requestIdentity())) { "导出所属账号或服务器已变化" }
                // DownloadManager can follow redirects outside our fixed-origin client.
                // Staging uses the existing private one-shot ticket transport instead.
                val downloadId = if (BuildConfig.STAGING_ONLY) null else try {
                    SessionDownloads.enqueue(ctx,
                        intent.identity.server.trimEnd('/') + ticket.path, fileName)
                } catch (e: Exception) {
                    // Only a failed enqueue permits fallback redemption. Once the
                    // downloader accepted it, the watcher must not redeem the same ticket.
                    if (e is kotlinx.coroutines.CancellationException) throw e
                    null
                }
                val dest = if (downloadId != null) {
                    queued = true
                    ExportTracker.watch(ctx, downloadId, intent)
                    "Download/$fileName"
                } else {
                    ExportTracker.savePrivateCopy(ctx, ticket.path, fileName, intent)
                }
                dest to queued
            }.onSuccess { (dest, queued) ->
                if (!intent.current(Prefs.requestIdentity())) return@onSuccess
                // 入队只代表系统下载器接下了任务，不代表已经落盘；落盘结果由
                // ExportTracker 在失败时兜底。系统下载器可能在入队后失败，
                // 此处不能将入队报告为已导出。
                onNote(if (queued) "已开始导出到应用私有目录 $dest"
                       else "已导出到应用私有目录 $dest", false)
            }.onFailure {
                if (it is kotlinx.coroutines.CancellationException) throw it
                if (intent.current(Prefs.requestIdentity())) onNote(exportClickFailure(it), true)
            }
        }
    }

    // 检查与下载的状态住在 Updater（对象级快照，弹层被划掉也不丢）；进度与授权弹层
    // 直接从它读。「有没有新版本」的真相也只有 Updater.available 一份：非空时「版本」
    // 那一行才多挂一颗按钮，别处不再有第二个可以报可安装版本的入口。
    val me = synchronized(Prefs) {
        if (accountCurrent()) Prefs.readIdentities().firstOrNull { it.userId == accountIdentity.owner } else null
    }
    val name = me?.username ?: ""
    val usable = providers.filter { it.usable }
    // 清单还没回来就说"在读了"——「服务端还没有可用的模型」会把一次慢加载
    // 说成一件不存在的事实，人会照着这句话去添加重复的模型服务。
    val chatNote = when {
        usable.isNotEmpty() -> "${usable.size} 个模型可用"
        modelsLoading -> "正在读取模型清单…"
        else -> "服务端还没有可用的模型"
    }
    val current = remember(providers, identityTick) {
        providers.firstOrNull { it.id == Prefs.defaultProviderId && it.usable }
            ?: providers.firstOrNull { it.id == serverDefaultOf(providers) && it.usable }
    }

    // —— 「通用」组的三样：通知授权要能从系统页回来后重画（与提醒页同一个 ON_RESUME 路子），
    //    缓存大小在 IO 线程数一次、清完再数一次。
    var permTick by remember { mutableIntStateOf(0) }
    val owner = ctx as? LifecycleOwner
    DisposableEffect(owner) {
        val obs = LifecycleEventObserver { _, ev ->
            if (ev == Lifecycle.Event.ON_RESUME) permTick++
        }
        owner?.lifecycle?.addObserver(obs)
        onDispose { owner?.lifecycle?.removeObserver(obs) }
    }
    permTick
    val notifGranted = ReminderChannels.notificationsGranted(ctx)
    var hapticsOn by remember { mutableStateOf(Prefs.hapticsEnabled) }
    val suggestionOwner = me?.userId.orEmpty()
    val suggestionServer = Prefs.baseUrl
    var smartFollowUp by remember(suggestionOwner, suggestionServer) {
        mutableStateOf(Prefs.followUpModelEnabled(suggestionOwner, suggestionServer))
    }
    fun setSmartFollowUp(enabled: Boolean) {
        Prefs.setFollowUpModelEnabled(suggestionOwner, suggestionServer, enabled)
        smartFollowUp = Prefs.followUpModelEnabled(suggestionOwner, suggestionServer)
    }
    // 缓存大小是磁盘扫描的结果，同一进程里没必要每次开设置都重算一遍再让人
    // 等"计算中…"——初值吃上一次算好的，后台重量一次覆盖它；只有进程内头一次才算没数。
    var cacheBytes by remember { mutableStateOf(SettingsCache.cacheBytes) }
    var confirmClearCache by remember { mutableStateOf(false) }
    val appCtx = ctx.applicationContext
    fun dirBytes(f: File?): Long = f?.let {
        runCatching { it.walkTopDown().filter { x -> x.isFile }.sumOf { x -> x.length() } }
            .getOrDefault(0L)
    } ?: 0L
    fun cacheBytesNow(): Long = dirBytes(appCtx.cacheDir) + dirBytes(appCtx.externalCacheDir)
    LaunchedEffect(Unit) {
        val b = withContext(Dispatchers.IO) { cacheBytesNow() }
        cacheBytes = b; SettingsCache.cacheBytes = b
    }

    // Same owner-scoped avatar as the chat top bar and account editor.
    val hasAccount = me != null
    val openAccountDetails: (() -> Unit)? = if (hasAccount) {
        { if (accountCurrent()) onOpenPage("account-details") }
    } else null
    Spacer(Modifier.height(4.dp))
    FenverSurface(modifier = Modifier.fillMaxWidth(),
        color = MaterialTheme.colorScheme.surfaceVariant, shape = RoundedCornerShape(24.dp),
        onClick = openAccountDetails) {
        Row(Modifier.fillMaxWidth().padding(18.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(14.dp)) {
            if (hasAccount && accountAvatar.display.hasGraphic) {
                AvatarArt(accountAvatar.display, Modifier.size(48.dp), "当前头像")
            } else {
                Box(Modifier.size(48.dp).background(MaterialTheme.colorScheme.primaryContainer, CircleShape),
                    contentAlignment = Alignment.Center) {
                    FenverIcon(FenverIcon.Profile, MaterialTheme.colorScheme.primary, Modifier.size(26.dp))
                }
            }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(name.ifBlank { "未登录" }, style = MaterialTheme.typography.titleLarge,
                    color = MaterialTheme.colorScheme.onSurface, maxLines = 2,
                    overflow = TextOverflow.Ellipsis)
                if (hasAccount) Text("账号资料", style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            if (hasAccount) FenverIcon(FenverIcon.ChevronRight, MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }

    SetGroup("模型与对话")
    SetCard {
        ModelPickRow(providers, current, identityTick, modelsLoading) { id, p ->
            if (!defaultActions.mounted(currentProviderScope())) return@ModelPickRow
            if (!p.usable) {
                onNote(if (p.shared) "这个共享模型尚不可用，请联系服务提供方。"
                    else "这个个人模型尚不可用，请在「设置 → 模型服务」检查配置。", true)
                return@ModelPickRow
            }
            val (ticket, credential) = synchronized(Prefs) {
                if (!defaultActions.mounted(currentProviderScope())) return@ModelPickRow
                if (id == Prefs.defaultProviderId) { onNote("", false); return@ModelPickRow }
                val action = defaultActions.begin(currentProviderScope()) ?: return@ModelPickRow
                val captured = captureProviderDefault(action.scope)
                Prefs.defaultProviderId = id
                action to captured
            }
            onNote("", false)
            if (credential != null) scope.launch {
                if (!defaultActions.current(ticket, currentProviderScope()) || !credential.current()) return@launch
                try { Api.setMyDefaultProvider(id, credential) }
                catch (e: CancellationException) { throw e }
                catch (_: Exception) { /* local fallback */ }
            }
            onModelsChanged()
            onTick()
        }
        SetRow(FenverIcon.ModelService, "模型服务", divider = false, valSlot = { SetValText(chatNote) }) {
            onOpenPage("providers")
        }
        // 模型上限与本会话预算都不再是这一页的输入项（模型卡是它们唯一的
        // 入口）。这一行只是指路，不放第二个控件——两处都能改就两处都可能不一样。
        SetNote("模型上限与思考能力在「选择模型」里管理；这里只留连接配置。")
        SetRow(FenverIcon.Edit, "角色设定", valSlot = {
            identityTick
            SetValText(if (Prefs.persona(Prefs.lastSessionId).trim().isNotEmpty()) "已填写" else "")
        }) { onOpenPage("persona") }
        SetRow(FenverIcon.Model, "智能追问建议", divider = false, trailing = null, valSlot = {
            SetSwitch(smartFollowUp) { setSmartFollowUp(it) }
        }) { setSmartFollowUp(!smartFollowUp) }
        SetNote("仅对已有对话完成的回复生效。关闭时使用本地建议；开启后用服务端默认模型生成下一问（可能和当前对话模型不同），可能额外消耗少量模型额度。新聊天始终使用本地创意建议。")
    }

    SetGroup("数据与存储")
    SetCard {
        SetRow(FenverIcon.Export, "导出本次对话", divider = true) {
            // 逐条对齐网页 exportCurrent（app.js:2672）——空会话守卫 →
            // 签票 → 兑换。网页把 location.href 指过去、文件名由 Content-Disposition
            // 说话；原生没有这层浏览器，文件名自己按同源规则算（ExportName），
            // 字节流交给 DownloadManager 落 App 私有外部目录，
            // 完成通知是系统下载队列的。
            // 曾经这里是 onOpenUrl(票据)：把一次性兑换权递给外部浏览器，既拿不到
            // 落盘通知，并会扩大一次性 URL 的可见范围。
            //
            // 补上三条异常路径（异常路径）：空会话文案沿用 （与网页
            // 逐字同值）；签票/取标题阶段的断网给专属文案，不是"未知错误"。
            // 票据过期（DownloadManager 侧的秒失败/迟到失败）由 ExportTracker 轮询
            // 识别后自动重签一次，仍失败才发通知报错。
            if (!canExport) { onNote("当前没有可导出的对话", true); return@SetRow }
            startExport(Prefs.lastSessionId)
        }

        // —— 记忆 ——
        SetRow(FenverIcon.Memory, "长期记忆", divider = true, valSlot = { SetValText(memoryCount) }) {
            onOpenPage("memory")
        }
        SetRow(FenverIcon.ClearCache, "清理缓存", divider = true, valSlot = {
            SetValText(if (cacheBytes < 0) "计算中…" else fmtBytes(cacheBytes))
        }) { confirmClearCache = true }
        SetRow(FenverIcon.License, "数据与隐私说明", divider = false, trailing = FenverIcon.OpenExternal) {
            if (accountCurrent()) onOpenUrl(accountIdentity.server.trimEnd('/') + "/site/privacy.html")
        }
    }

    SetGroup("任务与日程")
    SetCard {
        SetRow(FenverIcon.StepDone, "任务中心", divider = true) { onOpenPage("tasks") }
        SetRow(FenverIcon.Schedule, "定时任务", divider = true) { onOpenPage("automations") }
        SetRow(FenverIcon.Schedule, "日程", divider = true, valSlot = { SetValText(scheduleVal) }) {
            onOpenPage("schedule")
        }

        // —— 设备 ——
        SetRow(FenverIcon.Reminder, "提醒", divider = false, valSlot = {
            val n = if (accountCurrent()) ReminderStore.list(accountIdentity.owner).size else 0
            SetValText(if (n > 0) "$n 条" else "")
        }) { onOpenPage("reminders") }
    }

    SetGroup("应用偏好")
    SetCard {
        SetRow(FenverIcon.Haptic, "触感反馈", trailing = null, valSlot = {
            SetSwitch(hapticsOn) { v -> hapticsOn = v; Prefs.hapticsEnabled = v }
        }) { hapticsOn = !hapticsOn; Prefs.hapticsEnabled = hapticsOn }
        SetRow(FenverIcon.Mic, "语音输入") {
            if (accountCurrent()) onOpenPage("voice-input")
        }
        SetRow(FenverIcon.Notification, "消息通知设置", divider = false, valSlot = {
            SetValText(if (notifGranted) "提醒通知已开启" else "提醒通知未开启")
        }) {
            if (!openSystemNotificationSettings(appCtx))
                onNote("打不开系统那一页，请到系统设置里搜「Fenver」", true)
        }
    }

    VariantSettingsExtras.Entry(onOpenPage)

    SetGroup("关于")
    SetNote(ABOUT_TAGLINE)
    SetCard {
        val shellVer = "v" + BuildConfig.VERSION_NAME
        // 「版本」行：常驻只有一个号码——这台手机上真装的那一版（BuildConfig.VERSION_NAME，
        // 由 android-native/app/build.gradle 烘进包）。通道号与服务端号都不进这一行：
        // 服务端号装不到手机上，通道号回滚后可能比已装版更旧。判据见
        // backend/tests/test_v0342_single_version_row_contract.py（那个锁现在切的是"新按钮挂载之前"）。
        //
        // 只有新版本可用时才挂载更新按钮。
        // 所以这里不再有「检查更新」这颗常驻胶囊，也没有"检查中"这个中间态：
        // 有新版本才多挂一颗「发现新版本 vX.Y」（版本号只出现在这一颗带标签的按钮里，
        // 全页唯一一处报可安装的是哪一版），点它一步进下载（Updater.attemptDownload）。
        // 没新版本：这一行就只有一个号，连「已是最新版本」的顶部提示都不弹（避免冗余提示）。
        // 检查在下面那条 LaunchedEffect 里静默发生，失败不显示——所以这里没有任何检查态。
        SetRow(FenverIcon.Info, "版本", plain = true, trailing = null, valSlot = {
            SetValText(shellVer)
            // 没有新版本时这里连一颗灰胶囊都不许留：SetMini 本身总会画（只是置灰），
            // 而用户要的是"没有新版就只有一个版本号"。所以挂载条件写在 if 上，不是 enabled 上。
            if (Updater.available != null) {
                SetMini("发现新版本 " + Updater.available.orEmpty(),
                    onClick = {
                        if (accountCurrent()) Updater.attemptDownload(appCtx, accountIdentity) { err ->
                            if (accountCurrent()) err?.let { onNote(it, true) }
                        }
                    })
            }
        })
        // 单主题：官网是墨绿一套配色，原生也不再提供「外观」切换入口。
        // 关于组的下一行是「意见反馈」，紧邻关系由 test_v0342 的位置锁接着。
        // 上面那颗「发现新版本」全程不跳外部，下面那行「开源仓库」却是要把人送到 GitHub
        // 上去的——它问的是"这个项目本身在哪、能不能拿去看"，↗ 后缀（网页 .set-go
        // 同一条）就是"点下去会离开本应用"的意思，别换成 ›。
        // 「意见反馈」不再跳 GitHub：改成应用内一页（› 前缀），填完直达
        // 管理员的「反馈」收集页，每条带回独立编号。
        SetRow(FenverIcon.Mail, "意见反馈", valSlot = { SetValText("提交问题与建议") }) {
            onOpenPage("feedback")
        }
        SetRow(FenverIcon.OpenExternal, "开源仓库", trailing = FenverIcon.OpenExternal, valSlot = { SetValText(ABOUT_REPO_HOST) }) {
            onOpenUrl(ABOUT_REPO_URL)
        }
        SetRow(FenverIcon.License, "许可证", plain = true, trailing = null,
            divider = false, valSlot = { SetValText(ABOUT_LICENSE) })
    }

    // —— 清理缓存（Qoder「清理缓存」的对位）：只动 cacheDir/externalCacheDir 的内容，
    //    目录本身留给系统；会话、设置、登录态都不住在这里。IO 线程算字节 + 删。
    if (confirmClearCache) {
        AlertDialog(onDismissRequest = { confirmClearCache = false },
            title = { Text("清理缓存？") },
            text = { Text("只删除临时文件，不影响对话、设置和登录状态。") },
            confirmButton = {
                TextButton(onClick = {
                    confirmClearCache = false
                    scope.launch {
                        val b = withContext(Dispatchers.IO) {
                            runCatching {
                                listOfNotNull(appCtx.cacheDir, appCtx.externalCacheDir)
                                    .forEach { d -> d.listFiles()?.forEach { it.deleteRecursively() } }
                            }
                            cacheBytesNow()
                        }
                        cacheBytes = b; SettingsCache.cacheBytes = b
                    }
                }) { Text("清理") }
            },
            dismissButton = { TextButton(onClick = { confirmClearCache = false }) { Text("取消") } })
    }

    // —— 应用内更新：进度对话框 + 「安装未知应用」授权引导 ——
    // 两个状态都住在 Updater 上，弹层被划掉再进来时会原样挂回来（下载不丢）。
    // 「发现新版本」不再是一次性弹层邀约：它现在是版本行里那颗按钮，点下去直接下载。
    if (Updater.downloading) {
        val downloadId = Updater.downloadId
        UpdateProgressDialog(onCancel = {
            if (accountCurrent() && downloadId != null) Updater.cancelDownload(downloadId)
        })
    }
    if (Updater.installGuideVersion != null) {
        InstallGuideDialog(
            onGoSettings = { if (accountCurrent()) Updater.openInstallPermissionSettings(ctx.applicationContext) },
            onDismiss = { if (accountCurrent()) Updater.dismissInstallGuide() })
    }
}

/* serverDefault 的口径在网页是模块变量；这一处从 /v1/models 盖章的 default 字段重取。 */
private fun serverDefaultOf(providers: List<ModelInfo>): String? =
    providers.firstOrNull { it.default }?.id

/* 当前模型行：点开是一张只列模型的弹单（网页 <select> 的原生对位）。
   不可用的条目灰着、括号里带 reason，点它不生效（网页 disabled 选项选不中）。 */
@Composable
private fun ModelPickRow(providers: List<ModelInfo>, current: ModelInfo?,
                         tick: Int, loading: Boolean,
                         onPick: (String, ModelInfo) -> Unit) {
    var open by remember { mutableStateOf(false) }
    tick
    SetRow(FenverIcon.Model, "当前模型", trailing = FenverIcon.ChevronDown, valSlot = {
        SetValText(current?.name ?: if (loading) "读取中…" else "未配置模型")
    }) { open = true }
    if (open) {
        AlertDialog(onDismissRequest = { open = false },
            confirmButton = { TextButton(onClick = { open = false }) { Text("关闭") } },
            title = { Text("当前模型", fontSize = 17.sp) },
            text = {
                Column {
                    if (providers.isEmpty()) Text(if (loading) "正在读取模型清单…" else "未配置模型",
                        fontSize = 14.sp,
                        color = text3Color())
                    providers.forEach { p ->
                        val label = if (p.usable) {
                            if (p.supports_vision) "${p.name} · 支持图片" else p.name
                        } else "${p.name}（${p.reason.ifBlank { "不可用" }}）"
                        val on = p.id == (current?.id ?: Prefs.defaultProviderId)
                        Text(label, fontSize = if (p.usable) 15.sp else 13.sp,
                            color = when {
                                p.usable && on -> MaterialTheme.colorScheme.primary
                                p.usable -> MaterialTheme.colorScheme.onSurface
                                else -> text3Color()
                            },
                            fontWeight = if (on && p.usable) FontWeight.SemiBold else FontWeight.Normal,
                            modifier = Modifier.fillMaxWidth()
                                .clip(RoundedCornerShape(8.dp))
                                .then(if (p.usable) Modifier.clickable {
                                    open = false; onPick(p.id, p)
                                } else Modifier)
                                .padding(horizontal = 10.dp, vertical = 9.dp))
                    }
                }
            },
            containerColor = MaterialTheme.colorScheme.surface)
    }
}

/* 这里原来住着 CtxRow（上下文长度滑杆）与它的读数件 CtxValue。
   它们与网页 #ctxRange 同源，读写的是 Prefs 那张按模型存的 map——与本 App 的模型卡、
   上下文账本是同一份真相。三个入口能改同一个值，漂移只是时间问题，所以入口撤到
   「选择模型」那一处（ChatUi 的 ModelCard 与 ContextPanel），Prefs 里那两个函数原样
   留着：撤的是入口，不是真相。 */

private fun hostOf(url: String): String = runCatching {
    val u = Uri.parse(url)
    val h = u.host ?: ""
    val def = when (u.scheme) { "https" -> 443; "http" -> 80; else -> -1 }
    if (u.port > 0 && u.port != def) "$h:${u.port}" else h
}.getOrDefault("")

/** 缓存大小的读法（借鉴 Qoder 的「清理缓存」值槽）：B / KB / 一位小数 MB。 */
private fun fmtBytes(b: Long): String = when {
    b >= 1L shl 20 -> "%.1f MB".format(b / 1048576.0)
    b >= 1L shl 10 -> "%d KB".format(b / 1024)
    else -> "$b B"
}

/** 跳到系统「通知设置」这一页（与提醒页「去设置」同一枚 intent）。 */
private fun openSystemNotificationSettings(ctx: android.content.Context): Boolean = runCatching {
    if (Build.VERSION.SDK_INT >= 26) {
        ctx.startActivity(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
            .putExtra(Settings.EXTRA_APP_PACKAGE, ctx.packageName)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    } else {
        ctx.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS)
            .setData(Uri.parse("package:" + ctx.packageName))
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }
}.isSuccess

/* 这里不再有"顺手的一份版本比较"（原 isNewerVersion 已删）：
 * 版号判"有没有更新"的真相只有共享的 ReleasePlan.compare 一份——
 * 跨语言第二实现一定漂，漂的样子不是报错，是有的设备劝人下载有的不劝。 */

/* ---------------- 账户页（renderAccounts 逐行） ---------------- */
/** Account details show only the authenticated, current local identity. No fabricated profile fields. */
@Composable
private fun AccountDetailsPage(identity: RenewalIdentity, hostCurrent: () -> Boolean,
                               avatar: AvatarController, onEditAvatar: () -> Unit,
                               onRefreshAvatar: () -> Unit, onOpenPage: (String?) -> Unit,
                               onRequireAuth: (String) -> Unit, onLoggedOut: () -> Unit) {
    val accountActions = remember(identity) { AccountPageAuthority(identity) }
    DisposableEffect(accountActions) { onDispose { accountActions.dispose() } }
    fun current() = hostCurrent() && accountActions.current(Prefs.requestIdentity())
    val me = synchronized(Prefs) {
        if (current()) Prefs.readIdentities().firstOrNull { it.userId == identity.owner } else null
    } ?: return
    val scheme = MaterialTheme.colorScheme
    val name = me.username.ifBlank { me.userId }
    val canEdit = avatar.editable && !avatar.loading && !avatar.saving

    Column(Modifier.fillMaxWidth().padding(top = 20.dp, bottom = 12.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Box(Modifier.size(112.dp).clip(CircleShape)
            .semantics { contentDescription = if (canEdit) "编辑头像" else "当前头像" }
            .clickable(enabled = canEdit, role = Role.Button, onClickLabel = "编辑头像") {
                // Recheck both the account authority and the live edit state at tap.
                if (!avatar.editable || avatar.loading || avatar.saving) return@clickable
                if (current()) onEditAvatar()
            }, contentAlignment = Alignment.Center) {
            if (avatar.display.hasGraphic) AvatarArt(avatar.display, Modifier.size(100.dp))
            else Box(Modifier.size(100.dp).background(scheme.primaryContainer, CircleShape),
                contentAlignment = Alignment.Center) {
                FenverIcon(FenverIcon.Profile, scheme.primary, Modifier.size(52.dp))
            }
        }
        Text(name, style = MaterialTheme.typography.headlineSmall, color = scheme.onSurface,
            textAlign = TextAlign.Center, maxLines = 2, overflow = TextOverflow.Ellipsis)
        if (avatar.loading) Text("头像加载中…", style = MaterialTheme.typography.bodySmall,
            color = scheme.onSurfaceVariant)
        avatar.note?.let { message ->
            Text(message, style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant,
                textAlign = TextAlign.Center)
            if (avatar.refreshNeeded) TextButton(onClick = { if (current()) onRefreshAvatar() },
                enabled = !avatar.loading && !avatar.saving,
                modifier = Modifier.heightIn(min = 48.dp)) { Text("刷新头像") }
        }
    }

    SetGroup("账号信息")
    SetCard {
        SetRow(FenverIcon.Profile, "用户名", plain = true, trailing = null,
            valSlot = { SetValText(name) })
        SetRow(FenverIcon.Info, "账号类型", plain = true, trailing = null,
            valSlot = { SetValText(if (me.role == "admin") "管理员" else "普通用户") })
        SetRow(FenverIcon.ServiceAddress, "登录服务", plain = true, trailing = null,
            divider = false, valSlot = { SetValText(hostOf(identity.server)) })
    }
    SetGroup("账号管理")
    SetCard {
        SetRow(FenverIcon.Model, "我的用量") { if (current()) onOpenPage("personalusage") }
        SetRow(FenverIcon.PasswordKey, "修改密码") { if (current()) onRequireAuth("recover") }
        SetRow(FenverIcon.SwapAccounts, "切换账户") { if (current()) onOpenPage("accounts") }
        SetRow(FenverIcon.Plus, "添加账户", divider = false) { if (current()) onRequireAuth("register") }
    }
    Spacer(Modifier.height(24.dp))
    AccountLogoutRow(identity, hostCurrent, onLoggedOut)
}

/** Read-only personal usage; no ledger writes, model calls, paid access or global cache. */
@Composable
private fun PersonalUsagePage(identity: RenewalIdentity, hostCurrent: () -> Boolean) {
    val lifecycleOwner = LocalLifecycleOwner.current
    val currentHost by rememberUpdatedState(hostCurrent)
    var visible by remember(identity) {
        mutableStateOf(lifecycleOwner.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED))
    }
    var mounted by remember(identity) { mutableStateOf(true) }
    var snapshot by remember(identity) { mutableStateOf<PersonalUsageSnapshot?>(null) }
    var dates by remember(identity) { mutableStateOf<List<String>>(emptyList()) }
    var day by remember(identity) { mutableStateOf<String?>(null) }
    var menu by remember(identity) { mutableStateOf(false) }
    var refresh by remember(identity) { mutableIntStateOf(0) }
    var loading by remember(identity) { mutableStateOf(false) }
    var note by remember(identity) { mutableStateOf("尚未查询") }
    fun current() = mounted && visible && currentHost() && Prefs.requestIdentity() == identity
    DisposableEffect(identity, lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_PAUSE) {
                visible = false
                snapshot = null
                dates = emptyList()
                day = null
                menu = false
                note = "请刷新本人用量"
            } else if (event == Lifecycle.Event.ON_RESUME) {
                visible = true
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose {
            mounted = false
            snapshot = null
            dates = emptyList()
            lifecycleOwner.lifecycle.removeObserver(observer)
        }
    }
    LaunchedEffect(identity, visible, refresh, day) {
        if (!current()) return@LaunchedEffect
        val wanted = day
        val request = refresh
        fun stillCurrent() = current() && wanted == day && request == refresh
        snapshot = null
        loading = true
        note = "正在查询本人用量…"
        try {
            val result = Api.personalUsage(identity, wanted, ::stillCurrent)
            if (stillCurrent()) {
                snapshot = result
                dates = (result.days + listOfNotNull(wanted)).distinct().sortedDescending()
                note = result.day + " · " + when {
                    result.totals.unknown_usage > 0 -> "部分用量未知，Token 为已知下限。"
                    result.totals.calls == 0L -> "该日没有记录到模型调用。"
                    else -> "用量来自服务商已回传统计。"
                }
            }
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            if (stillCurrent()) note = "暂时无法核对本人用量，请刷新重试。"
        } finally {
            if (stillCurrent()) loading = false
        }
    }
    SetNote("查看本人模型调用次数及服务商回传的用量。这不是余额、价格或扣费账单。按模型聚合的次数与 Token 不区分同一天服务归属变化；最近一次归属不能用作全日费用归属。")
    val data = snapshot.takeIf { current() }
    SetCard {
        Box(Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
            TextButton(onClick = { if (current()) menu = true },
                enabled = current() && !loading && dates.isNotEmpty()) {
                Text(day ?: "今天（服务器日期）")
            }
            DropdownMenu(expanded = menu && current(), onDismissRequest = { menu = false }) {
                DropdownMenuItem(text = { Text("今天（服务器日期）") }, onClick = {
                    menu = false
                    if (current()) { snapshot = null; day = null; refresh++ }
                })
                dates.forEach { date ->
                    DropdownMenuItem(text = { Text(date) }, onClick = {
                        menu = false
                        if (current()) { snapshot = null; day = date; refresh++ }
                    })
                }
            }
        }
        Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("调用次数：${data?.totals?.calls ?: "—"}")
            Text("已知 Token 总量：" + (data?.totals?.let {
                (if (it.unknown_usage > 0) "至少 " else "") + it.total_tokens
            } ?: "—"))
            Text("未返回用量的调用：${data?.totals?.unknown_usage ?: "—"}")
            Text("成功 / 失败调用：" + (data?.outcomeBreakdown()?.let {
                it.notice ?: "成功 ${it.first} / 失败 ${it.second}"
            } ?: "—"))
            Text("已知输入 / 输出 Token：" + (data?.let { snapshot ->
                val detail = snapshot.tokenBreakdown()
                val prefix = if (snapshot.totals.unknown_usage > 0) "至少 " else ""
                detail.notice ?: "${prefix}${detail.first} / ${prefix}${detail.second}"
            } ?: "—"))
        }
    }
    SetNote(if (current()) note else "请重新确认账号")
    if (data != null && data.rows.isNotEmpty()) {
        SetGroup("按模型")
        SetCard {
            data.rows.forEach { row ->
                Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 10.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(row.provider.name, style = MaterialTheme.typography.bodyLarge)
                    Text("最近一次：" + (if (row.paid_by == "user") "本人模型服务" else "平台模型服务") +
                        " · ${row.calls} 次 · " + (if (row.unknown_usage > 0) "至少 " else "") +
                        "${row.total_tokens} Token" +
                        (if (row.unknown_usage > 0) " · ${row.unknown_usage} 次用量未知" else ""),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
    }
    data?.verifiedHistory()?.let { history ->
        SetGroup("所选日期及之前 6 天")
        SetNote("仅显示已记录用量，不是扣费账单。")
        SetCard {
            history.forEach { row ->
                Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp)) {
                    Text(row.day, style = MaterialTheme.typography.bodyLarge)
                    Text("${row.calls} 次 · " + (if (row.unknown_usage > 0) "至少 " else "") +
                        "${row.total_tokens} Token" +
                        (if (row.unknown_usage > 0) " · ${row.unknown_usage} 次未知" else ""),
                        style = MaterialTheme.typography.bodySmall)
                }
            }
        }
    }
    TextButton(onClick = { if (current()) { snapshot = null; refresh++ } },
        enabled = current() && !loading, modifier = Modifier.heightIn(min = 48.dp)) { Text("刷新用量") }
}

/** Both settings entry points share one guarded destructive operation and confirmation. */
@Composable
private fun AccountLogoutRow(accountIdentity: RenewalIdentity, accountHostCurrent: () -> Boolean,
                             onLoggedOut: () -> Unit) {
    val scope = rememberCoroutineScope()
    val accountActions = remember(accountIdentity) { AccountPageAuthority(accountIdentity) }
    DisposableEffect(accountActions) { onDispose { accountActions.dispose() } }
    fun accountCurrent() = accountHostCurrent() && accountActions.current(Prefs.requestIdentity())
    var confirming by remember(accountIdentity) { mutableStateOf<LocalAccountRef?>(null) }
    fun stillCurrent(target: LocalAccountRef) = synchronized(Prefs) {
        accountCurrent() && accountActions.matches(Prefs.requestIdentity(), target,
            Prefs.readIdentities().map { LocalAccountRef(it.userId, it.addedAt) }, activeTarget = true)
    }
    SetCard {
        SetRow(FenverIcon.Logout, "退出登录", danger = true, trailing = null, divider = false) {
            confirming = synchronized(Prefs) {
                if (!accountCurrent()) null else Prefs.readIdentities()
                    .find { it.userId == accountIdentity.owner }?.let { LocalAccountRef(it.userId, it.addedAt) }
            }
        }
    }
    confirming?.let { ref ->
        AlertDialog(onDismissRequest = { confirming = null },
            title = { Text("退出登录？") },
            text = { Text("退出当前账号，之后仍可重新登录。") },
            dismissButton = { TextButton(onClick = { confirming = null }) { Text("取消") } },
            confirmButton = {
                TextButton(onClick = {
                    confirming = null
                    val tok = synchronized(Prefs) {
                        if (!stillCurrent(ref) || !accountActions.claimLogout(Prefs.requestIdentity(), ref))
                            return@TextButton
                        Prefs.tokenFor(ref.userId)
                    }
                    scope.launch {
                        try {
                            revokeThenForgetAccount({ stillCurrent(ref) },
                                revoke = { if (tok.isNotEmpty()) Api.logout(tok, accountIdentity) },
                                forget = {
                                    synchronized(Prefs) {
                                        if (!stillCurrent(ref)) false
                                        else {
                                            Prefs.dropIdentity(ref.userId)
                                            reenterRequested = false
                                            onLoggedOut()
                                            true
                                        }
                                    }
                                })
                        } finally { accountActions.finishLogout() }
                    }
                }) { Text("退出登录", color = MaterialTheme.colorScheme.error) }
            })
    }
}

/** Account-only compact pills. The visual remains small, but the distinct
 * target name and a full 48dp hit area belong to the outer button. */
@Composable
private fun AccountMiniAction(text: String, description: String, danger: Boolean = false,
                              onClick: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val ink = if (danger) scheme.error else scheme.onSurfaceVariant
    Box(Modifier.heightIn(min = 48.dp).widthIn(min = 48.dp)
        .clip(CircleShape).clickable(role = Role.Button, onClick = onClick)
        .semantics { contentDescription = description },
        contentAlignment = Alignment.Center) {
        Box(Modifier.border(1.dp, ink, CircleShape).padding(horizontal = 10.dp, vertical = 6.dp)) {
            Text(text, fontSize = 12.5.sp, color = ink,
                modifier = Modifier.clearAndSetSemantics {})
        }
    }
}

@Composable
private fun AccountsPage(tick: Int, identity: RenewalIdentity, hostCurrent: () -> Boolean,
                         onTick: () -> Unit,
                         onSwitched: () -> Unit) {
    tick
    val scope = rememberCoroutineScope()
    val accountActions = remember(identity) { AccountPageAuthority(identity) }
    DisposableEffect(accountActions) { onDispose { accountActions.dispose() } }
    var confirming by remember(identity) { mutableStateOf<AccountRemovalConfirmation?>(null) }
    fun current() = hostCurrent() && accountActions.current(Prefs.requestIdentity())
    fun targetCurrent(target: LocalAccountRef): Boolean = current() &&
        accountActions.matches(Prefs.requestIdentity(), target,
            Prefs.readIdentities().map { LocalAccountRef(it.userId, it.addedAt) }, activeTarget = false)
    val list = synchronized(Prefs) {
        if (!current()) emptyList() else Prefs.readIdentities().sortedByDescending { it.addedAt }
    }
    if (!current()) return
    val here = identity.owner
    Spacer(Modifier.height(12.dp))
    SetCard {
        list.forEachIndexed { i, x ->
            val isHere = x.userId == here
            val target = LocalAccountRef(x.userId, x.addedAt)
            val displayName = x.username.ifBlank { x.userId }
            // Row position differentiates even stale locally duplicated display names.
            val accessibleAccount = "$displayName（第${i + 1}项）"
            FenverRow(
                title = displayName,
                leading = if (isHere) ({ Box(Modifier.width(2.dp).height(18.dp)
                    .background(MaterialTheme.colorScheme.primary, CircleShape)) }) else null,
                trailing = {
                    if (isHere) SetValText("当前")
                    else Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        AccountMiniAction("切换", "切换账号：$accessibleAccount") {
                            synchronized(Prefs) {
                                if (targetCurrent(target) && Prefs.switchTo(target.userId)) onSwitched()
                            }
                        }
                        AccountMiniAction("移除", "移除本机账号：$accessibleAccount", danger = true) {
                            synchronized(Prefs) {
                                if (confirming == null && current()) {
                                    confirming = accountActions.requestRemoval(Prefs.requestIdentity(), target,
                                        Prefs.readIdentities().map { LocalAccountRef(it.userId, it.addedAt) },
                                        accessibleAccount)
                                }
                            }
                        }
                    }
                },
                divider = i != list.size - 1,
            )
        }
    }
    confirming?.let { ticket ->
        fun dismiss() {
            accountActions.dismissRemoval(ticket)
            if (confirming === ticket) confirming = null
        }
        AlertDialog(onDismissRequest = ::dismiss,
            title = { Text("移除本机账号？") },
            text = { Text("${ticket.displayName}\n不会删除服务器账号。若撤销登录成功，该账号其他设备可能需重新登录。") },
            dismissButton = { TextButton(onClick = ::dismiss) { Text("取消") } },
            confirmButton = {
                TextButton(onClick = {
                    if (confirming !== ticket) return@TextButton
                    confirming = null
                    val target = ticket.target
                    // Consume the exact confirmation and check the current host,
                    // target row and generation before touching any credential.
                    val dead = synchronized(Prefs) {
                        if (!current() || !accountActions.claimRemoval(Prefs.requestIdentity(), ticket,
                                Prefs.readIdentities().map { LocalAccountRef(it.userId, it.addedAt) })) {
                            accountActions.dismissRemoval(ticket)
                            return@TextButton
                        }
                        val tok = Prefs.tokenFor(target.userId)
                        Prefs.dropIdentity(target.userId)
                        onTick()
                        tok
                    }
                    // Preserve the existing one-shot scoped best-effort revoke:
                    // only the captured old token is sent, never a replacement.
                    if (dead.isNotEmpty()) scope.launch {
                        if (!current()) return@launch
                        try { Api.logout(dead, identity) }
                        catch (ce: CancellationException) { throw ce }
                        catch (_: Exception) { /* local removal complete, never replay */ }
                    }
                }) { Text("移除", color = MaterialTheme.colorScheme.error) }
            })
    }
}

/* ---------------- 角色设定页（personaInput + 保存/清除） ---------------- */
@Composable
private fun PersonaPage(onNote: (String) -> Unit, onClose: () -> Unit) {
    var text by remember { mutableStateOf(Prefs.persona(Prefs.lastSessionId)) }
    Spacer(Modifier.height(12.dp))
    Box(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp))
        .background(MaterialTheme.colorScheme.surfaceVariant)
        .border(1.dp, MaterialTheme.colorScheme.outline, RoundedCornerShape(12.dp))) {
        BasicTextField(text, { text = it },
            textStyle = TextStyle(fontSize = 14.sp,
                color = MaterialTheme.colorScheme.onSurface),
            cursorBrush = SolidColor(MaterialTheme.colorScheme.primary),
            modifier = Modifier.fillMaxWidth().heightIn(min = 110.dp)
                .padding(horizontal = 12.dp, vertical = 10.dp),
            decorationBox = { inner ->
                Box {
                    if (text.isEmpty()) Text(
                        "例如：你是一位网络安全助教，回答要给出依据和命令示例。",
                        fontSize = 14.sp, color = text3Color())
                    inner()
                }
            })
    }
    Spacer(Modifier.height(10.dp))
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        SetMiniPrimary("保存") {
            Prefs.setPersona(Prefs.lastSessionId, text.trim())
            onClose()   // Return to the unified settings root.
        }
        SetMini("清除") {
            Prefs.setPersona(Prefs.lastSessionId, "")
            text = ""
            onNote("角色设定已清除")
        }
    }
}

/* ---------------- 意见反馈页（应用内提交 → 反馈处理） ---------------- */

/** 一张已选中的反馈截图：Uri 留着上传时读字节，Bitmap 现在就解码好画缩略图。 */
private data class FbImg(val uri: Uri, val bmp: Bitmap)

/** 与后端 user_feedback_storage 同一组边界：正文 300、图片 4 张。
 *  这里挡的是"手滑超长"，真正的硬校验在服务端（界面从来不是边界）。 */
private const val FB_TEXT_MAX = 300
private const val FB_IMAGE_MAX = 4

@Composable
private fun FeedbackPage(identity: RenewalIdentity, hostCurrent: () -> Boolean,
                         onNote: (String, Boolean) -> Unit, onClose: () -> Unit) {
    val scope = rememberCoroutineScope()
    val ctx = LocalContext.current
    val haptic = rememberSetHaptic()
    val lease = remember(identity) { FeedbackImageLease(identity) }
    val pickerSlot = remember(lease) { ExternalInputSlot<Any>() }
    DisposableEffect(lease, pickerSlot) { onDispose { pickerSlot.dispose(); lease.dispose() } }
    fun ioCurrent() = lease.current(Prefs.requestIdentity())
    fun current() = hostCurrent() && ioCurrent()

    var text by remember(identity) { mutableStateOf("") }
    var email by remember(identity) { mutableStateOf("") }
    var imgs by remember(identity) { mutableStateOf(listOf<FbImg>()) }
    var reading by remember(identity) { mutableStateOf(false) }
    var submitting by remember(identity) { mutableStateOf(false) }
    var doneId by remember(identity) { mutableStateOf<String?>(null) }

    fun originalBytes(uri: Uri, stillCurrent: () -> Boolean): ByteArray {
        if (!stillCurrent()) throw CancellationException("feedback selection retired")
        if (uri.scheme != "content") error("图片来源无效")
        return ctx.contentResolver.openInputStream(uri)?.use { readFeedbackImageBytes(it, stillCurrent) }
            ?: error("读取图片失败")
    }
    val picker = rememberLauncherForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.PickMultipleVisualMedia(FB_IMAGE_MAX)
    ) { uris ->
        if (pickerSlot.consume() == null || !current()) return@rememberLauncherForActivityResult
        if (uris.isEmpty()) { reading = false; return@rememberLauncherForActivityResult }
        val taken = uris.take((FB_IMAGE_MAX - imgs.size).coerceAtLeast(0))
        scope.launch {
            try {
                val (decoded, failures) = feedbackImageIo(::ioCurrent) {
                    val decoded = ArrayList<FbImg>(taken.size)
                    var failures = 0
                    for (uri in taken) {
                        try {
                            val bytes = originalBytes(uri, ::ioCurrent)
                            if (feedbackImageMime(bytes) == null) error("不支持的图片格式")
                            val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
                            BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
                            val sample = attachmentPreviewSample(bounds.outWidth, bounds.outHeight)
                                ?: error("图片尺寸无效")
                            val bitmap = BitmapFactory.decodeByteArray(bytes, 0, bytes.size,
                                BitmapFactory.Options().apply { inSampleSize = sample; inPreferredConfig = Bitmap.Config.ARGB_8888 })
                                ?: error("图片无法读取")
                            if (bitmap.width !in 1..ATTACHMENT_PREVIEW_MAX_EDGE ||
                                bitmap.height !in 1..ATTACHMENT_PREVIEW_MAX_EDGE ||
                                bitmap.allocationByteCount > ATTACHMENT_PREVIEW_MAX_BYTES) {
                                bitmap.recycle(); error("图片尺寸无效")
                            }
                            decoded.add(FbImg(uri, bitmap))
                        } catch (e: CancellationException) { throw e }
                        catch (_: OutOfMemoryError) { failures++ }
                        catch (_: Exception) { failures++ }
                    }
                    decoded to failures
                }
                if (current()) {
                    imgs = (imgs + decoded).take(FB_IMAGE_MAX)
                    if (failures > 0) onNote("有 $failures 张图片无法读取或超过 10 MB，请重新选择。", true)
                }
            } finally { if (current()) reading = false }
        }
    }

    fun submit() {
        val body = text.trim()
        if (body.isEmpty()) { onNote("先说说你遇到的问题或建议", true); return }
        if (!current() || submitting || reading) return
        val picked = imgs.toList()
        val address = email
        submitting = true
        scope.launch {
            try {
                val credential = feedbackImageIo(::ioCurrent) { Api.messageScope(identity.owner, identity.server) }
                if (!current() || credential.renewal?.identity != identity || !credential.current()) return@launch
                val ids = ArrayList<String>(picked.size)
                for (f in picked) {
                    val payload = feedbackImageIo({ ioCurrent() && credential.identityCurrent() }) {
                        val bytes = originalBytes(f.uri) { ioCurrent() && credential.identityCurrent() }
                        val mime = feedbackImageMime(bytes) ?: error("不支持的图片格式")
                        val name = ctx.contentResolver.query(f.uri,
                            arrayOf(android.provider.OpenableColumns.DISPLAY_NAME), null, null, null)
                            ?.use { c -> if (c.moveToFirst()) c.getString(0) else null }
                        AttachmentPayload(bytes, feedbackImageName(name, mime), mime)
                    }
                    if (!current() || !credential.current()) return@launch
                    ids.add(Api.upload(payload.bytes, payload.name, payload.mime, credential, ::ioCurrent).id)
                }
                if (!current() || !credential.current()) return@launch
                val result = Api.submitUserFeedback(body, address, ids, credential, ::ioCurrent)
                if (current()) doneId = result.id
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) {
                if (current()) onNote(when {
                    e is ApiException && e.status == 401 ->
                        "登录状态失效：请重新登录后再提交"
                    else -> "提交失败：" + (e.message ?: "未知错误")
                }, true)
            } finally { if (current()) submitting = false }
        }
    }

    Spacer(Modifier.height(12.dp))
    SetNote("把遇到的问题或对 Fenver 的建议写在这里，提交后会直达管理员的反馈收件箱。",
        inset = 2.dp)

    // —— 正文（多行 + 右下角 0/300 计数，贴着截图里那张输入框） ——
    Box(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp))
        .background(MaterialTheme.colorScheme.surfaceVariant)
        .border(1.dp, MaterialTheme.colorScheme.outline, RoundedCornerShape(12.dp))) {
        BasicTextField(text, { v -> text = v.take(FB_TEXT_MAX) },
            textStyle = TextStyle(fontSize = 14.sp,
                color = MaterialTheme.colorScheme.onSurface),
            cursorBrush = SolidColor(MaterialTheme.colorScheme.primary),
            modifier = Modifier.fillMaxWidth().heightIn(min = 120.dp)
                .padding(start = 12.dp, end = 12.dp, top = 12.dp, bottom = 30.dp),
            decorationBox = { inner ->
                Box(Modifier.fillMaxWidth()) {
                    if (text.isEmpty()) Text(
                        "请描述你遇到的问题和对 Fenver 的建议",
                        fontSize = 14.sp, color = text3Color(),
                        modifier = Modifier.padding(end = 8.dp))
                    inner()
                    // 计数固定在右下角，随输入实时变
                    Text("${text.length}/$FB_TEXT_MAX", fontSize = 12.sp,
                        color = text3Color(),
                        modifier = Modifier.align(Alignment.BottomEnd)
                            .padding(horizontal = 4.dp))
                }
            })
    }

    Spacer(Modifier.height(12.dp))

    // —— 图片（0/4）：缩略图网格 + 每张可删 + 末尾一张"+ 添加"占位 ——
    Row(verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        modifier = Modifier.padding(bottom = 6.dp)) {
        Text("截图", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text("${imgs.size}/$FB_IMAGE_MAX", fontSize = 12.sp, color = text3Color())
    }
    Row(Modifier.fillMaxWidth().heightIn(min = 72.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        imgs.forEachIndexed { i, f ->
            Box(Modifier.size(72.dp).clip(RoundedCornerShape(10.dp))
                .border(1.dp, MaterialTheme.colorScheme.outline, RoundedCornerShape(10.dp))) {
                Image(remember(f.bmp) { f.bmp.asImageBitmap() }, contentDescription = null,
                    modifier = Modifier.matchParentSize())
                // 右上角 × 删掉这一张（不删服务端附件，只是不带上）
                Box(Modifier.align(Alignment.TopEnd)
                    .padding(2.dp).size(18.dp).clip(CircleShape)
                    .background(Color(0x99000000), CircleShape)
                    .clickable {
                        haptic()
                        if (!submitting && current()) imgs = imgs.filterIndexed { j, _ -> j != i }
                    },
                    contentAlignment = Alignment.Center) {
                    FenverIcon(FenverIcon.Close, Color.White, Modifier.size(11.dp))
                }
            }
        }
        if (imgs.size < FB_IMAGE_MAX) {
            Box(Modifier.size(72.dp).clip(RoundedCornerShape(10.dp))
                .border(1.dp, MaterialTheme.colorScheme.outline, RoundedCornerShape(10.dp))
                .background(MaterialTheme.colorScheme.surfaceVariant)
                .clickable {
                    if (!current() || submitting || reading) return@clickable
                    val ticket = Any()
                    if (!pickerSlot.begin(ticket)) return@clickable
                    reading = true
                    haptic()
                    try {
                        picker.launch(androidx.activity.result.PickVisualMediaRequest(
                            androidx.activity.result.contract.ActivityResultContracts.PickVisualMedia.ImageOnly))
                    } catch (_: Exception) {
                        pickerSlot.cancel(ticket); reading = false
                        if (current()) onNote("无法打开图片选择器", true)
                    }
                },
                contentAlignment = Alignment.Center) {
                FenverIcon(FenverIcon.Plus, text3Color(), Modifier.size(24.dp))
            }
        }
    }

    Spacer(Modifier.height(14.dp))

    // —— 邮箱（选填，方便管理员回复你）——
    FormRow("邮箱（选填，方便回复你）", email,
        { v -> email = v.take(120) }, btn = "")

    Spacer(Modifier.height(16.dp))

    // —— 提交（整宽主按钮）——
    val canSubmit = !submitting && !reading && text.trim().isNotEmpty()
    FenverButton(
        text = when { submitting -> "提交中…"; reading -> "读取图片…"; else -> "提交" },
        onClick = { submit() },
        enabled = canSubmit,
        modifier = Modifier.fillMaxWidth(),
    )

    // —— 成功回执：把这条反馈的独立编号念给用户，让他知道"发出去了、有据可查" ——
    doneId?.let { id ->
        AlertDialog(onDismissRequest = { doneId = null; onClose() },
            title = { Text("反馈已提交") },
            text = { Text("你的反馈编号是 $id，管理员已能在收件箱看到它。\n" +
                "保留这个编号，方便日后追问对应的是哪一条。") },
            confirmButton = {
                TextButton(onClick = {
                    doneId = null
                    text = ""; email = ""; imgs = emptyList()
                    onClose()
                }) { Text("好的") }
            })
    }
}

/* ---------------- 长期记忆页（loadMemories + 两个表单） ---------------- */
@Composable
private fun MemoryPage(memoryScope: MemoryScopeKey?, onCountChanged: (String) -> Unit,
                       onNote: (String) -> Unit) {
    if (memoryScope == null) {
        Text(memoryListErrorText(ApiException(401, "")), color = MaterialTheme.colorScheme.error)
        return
    }
    val scope = rememberCoroutineScope()
    val reads = remember(memoryScope) { MemoryReadCycle(memoryScope) }
    DisposableEffect(reads) { onDispose { reads.dispose() } }
    var query by remember(memoryScope) { mutableStateOf("") }      // state.memoryQuery（已提交）
    var qInput by remember(memoryScope) { mutableStateOf("") }
    var addInput by remember(memoryScope) { mutableStateOf("") }
    val cached = memoryCache.snapshot(memoryScope)
    var items by remember(memoryScope) { mutableStateOf(cached.items) }
    // A successful empty list is distinct from a list never loaded.
    var loading by remember(memoryScope) { mutableStateOf(!cached.loaded) }
    var err by remember(memoryScope) { mutableStateOf("") }
    var mutating by remember(memoryScope) { mutableStateOf(false) }

    fun stillMounted() = reads.mounted(currentMemoryScope())
    fun invalidateMemoryView() {
        reads.invalidate()
        memoryCache.invalidate(memoryScope)
        if (stillMounted()) {
            items = emptyList()
            onCountChanged("")
        }
    }
    fun reload(backgroundWarmStart: Boolean = false) {
        // Capture the submitted query and invalidate previous reads before launching.
        val ticket = reads.begin(query, currentMemoryScope()) ?: return
        val cacheTicket = if (ticket.query.isBlank()) memoryCache.beginList(ticket) else null
        // A background refresh of an already-loaded empty list must not flash a spinner
        // on re-entry. Explicit searches still display their existing loading state.
        loading = !(backgroundWarmStart && ticket.query.isBlank() && cached.loaded && items.isEmpty())
        err = ""
        scope.launch {
            fun current() = reads.current(ticket, currentMemoryScope())
            try {
                val data = memoryReads.read(ticket, ::current) ?: return@launch
                val arr = (data as? JsonObject)?.let {
                    (it["memories"] ?: it["results"]) as? JsonArray
                } ?: JsonArray(emptyList())
                val result = arr.mapNotNull { it as? JsonObject }
                if (!current()) return@launch
                items = result
                // Only this completed unfiltered read can seed the cache; a search
                // result cannot be mistaken for the list if the query has changed.
                if (cacheTicket != null) {
                    val published = memoryCache.publishList(cacheTicket, result, currentMemoryScope())
                    if (current()) published?.count?.let { onCountChanged(it) }
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                if (current()) err = memoryListErrorText(e)
            } finally {
                if (current()) loading = false
            }
        }
    }
    LaunchedEffect(reads) { reload(backgroundWarmStart = true) }

    Spacer(Modifier.height(12.dp))
    // .row #memoryAddForm（添加在前，搜索在后——index.html 就这个序）
    FormRow("让助手记住一件事，例如：我叫张三", addInput, { addInput = it }, "添加") {
        val t = addInput.trim()
        if (t.isEmpty() || mutating || !stillMounted()) return@FormRow
        val original = addInput
        mutating = true
        invalidateMemoryView()
        scope.launch {
            try {
                if (!stillMounted()) return@launch
                val ack = Api.addMemory(t, memoryScope.renewalIdentity()) as? JsonObject
                if ((ack?.get("status") as? JsonPrimitive)?.content != "success" ||
                    (ack?.get("memory_id") as? JsonPrimitive)?.contentOrNull.isNullOrBlank())
                    throw ApiException(502, "添加结果未确认，请刷新后检查")
                if (stillMounted() && addInput == original) addInput = ""
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                if (stillMounted()) onNote("添加记忆失败：" + (e.message ?: ""))
            } finally {
                invalidateMemoryView()
                if (stillMounted()) { mutating = false; reload() }
            }
        }
    }
    FormRow("语义搜索记忆…", qInput, { qInput = it }, "搜索") {
        if (!mutating) { query = qInput.trim(); reload() }
    }
    if (err.isNotEmpty()) {
        Text(err, fontSize = 13.sp, color = MaterialTheme.colorScheme.error,
            modifier = Modifier.padding(vertical = 6.dp))
    }
    // +  loaded 位：
    // - 没加载过（loading && 空 && 无错）：显示"正在读取记忆…"。
    // - 加载过且为空（!loading && 空 && 无错）：显示空态，不再闪"正在读取"。
    // - 首次失败（err 非空 && !loaded）：错误文案保留在上面的 Text(err) 行里。
    // 判据用 loading/items.isEmpty()/err.isEmpty()，不另加状态——缓存 loaded
    // 与条数无关，只有确认的未搜索清单才置真。
    if ((loading || mutating) && items.isEmpty() && err.isEmpty()) {
        Text("正在读取记忆…", fontSize = 14.sp, color = text3Color(),
            modifier = Modifier.padding(vertical = 8.dp))
    }
    if (!loading && !mutating && items.isEmpty() && err.isEmpty()) {
        Text(if (query.isNotBlank()) "没有匹配的记忆" else "还没有记忆",
            fontSize = 14.sp, color = text3Color(),
            modifier = Modifier.padding(vertical = 8.dp))
    }
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        val shown = items
        shown.forEach { m ->
            val content = m["content"]?.jsonPrimitive?.contentOrNull ?: ""
            val wEl = m["weight"] ?: (m["metadata"] as? JsonObject)?.get("weight")
            val weight = (wEl as? JsonPrimitive)?.content?.toDoubleOrNull() ?: 1.0
            val id = m["id"]?.jsonPrimitive?.contentOrNull
                ?: m["memory_id"]?.jsonPrimitive?.contentOrNull
            MemRow(weight, content, onDelete = {
                if (id == null) { onNote("这条记忆没有 id，无法删除"); return@MemRow }
                if (items !== shown || loading || mutating || !stillMounted()) return@MemRow
                mutating = true
                invalidateMemoryView()
                scope.launch {
                    try {
                        if (!stillMounted()) return@launch
                        val deleted = Api.deleteMemory(listOf(id), memoryScope.renewalIdentity())
                        if (stillMounted() && deleted == 0) onNote("本次未确认删除任何记录，请刷新后检查")
                    } catch (e: CancellationException) {
                        throw e
                    } catch (e: Exception) {
                        if (stillMounted()) onNote("删除失败：" + (e.message ?: ""))
                    } finally {
                        // Retire old cache/read receipts even if the page has closed.
                        // A cancellation is not proof the server did not perform the write.
                        invalidateMemoryView()
                        if (stillMounted()) { mutating = false; reload() }
                    }
                }
            })
        }
    }
}

/** .mem-list li：weight 药丸（.w）+ 正文 + ×。 */
@Composable
private fun MemRow(weight: Double, content: String, onDelete: () -> Unit) {
    Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp))
        .background(MaterialTheme.colorScheme.surfaceVariant)
        .border(1.dp, MaterialTheme.colorScheme.outline, RoundedCornerShape(12.dp))
        .padding(horizontal = 11.dp, vertical = 9.dp),
        verticalAlignment = Alignment.Top,
        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Box(Modifier.clip(CircleShape)
            .border(1.dp, MaterialTheme.colorScheme.outline, CircleShape)
            .background(MaterialTheme.colorScheme.surface)
            .padding(horizontal = 7.dp, vertical = 1.dp)) {
            Text("%.2f".format(weight), fontSize = 11.sp, color = text3Color())
        }
        Text(content, fontSize = 14.sp, color = MaterialTheme.colorScheme.onSurface,
            modifier = Modifier.weight(1f))
        Box(Modifier.clip(CircleShape).clickable(onClick = onDelete)
            .padding(horizontal = 4.dp).size(20.dp),
            contentAlignment = Alignment.Center) {
            FenverIcon(FenverIcon.Close, text3Color(), Modifier.size(14.dp))
        }
    }
}

/** .row：输入 + 按钮（记忆添加/搜索/令牌三个表单同一条积木；btn 空串 = 只有输入）。 */
@Composable
private fun FormRow(placeholder: String, value: String, onValue: (String) -> Unit,
                    btn: String = "保存", onSubmit: () -> Unit = {}) {
    Row(Modifier.fillMaxWidth().padding(vertical = 5.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        FenverTextField(
            value = value,
            onValueChange = onValue,
            placeholder = placeholder,
            modifier = Modifier.weight(1f),
        )
        if (btn.isNotEmpty()) SetMiniPrimary(btn) { onSubmit() }
    }
}

/** 网页 memoryListErrorText 的三句逐字。 */
private fun memoryListErrorText(e: Throwable): String {
    if (e is ApiException) {
        if (e.status == 401) return "没登录或登录已失效，去「设置 → 账户」重新登录"
        if (e.status == 403) return "这个账号读不了记忆，找管理员确认一下权限"
    }
    return "记忆服务不可用：" + (e.message ?: "")
}

/* ---------------- 模型服务页（loadProviders + providerRow + provForm） ---------------- */

/* 模型服务页的一行（连接配置）。不再带 ctxK：上限的输入项撤到了
   模型卡，这一页连读数都不留，免得看着像"这里也能改"。Preset 那边仍留着预置上限，
   理由见 presetCtxK 那段（新建时那一份只走一次）。 */
private data class ProvRow(val id: String, val label: String, val baseUrl: String,
                           val model: String, val keyMasked: String, val hasKey: Boolean,
                           val vision: Boolean, val isDefault: Boolean, val source: ConsumerProviderRef)

private fun parseProv(el: JsonElement?, personal: Boolean): ProvRow? {
    val o = el as? JsonObject ?: return null
    fun str(k: String) = (o[k] as? JsonPrimitive)?.contentOrNull.orEmpty()
    val source = consumerProviderRef(o)
    val own = personal && source.shared == false
    return ProvRow(id = source.id, label = str("label"),
        baseUrl = if (own) str("base_url") else "",
        model = str("model"), keyMasked = if (own) str("api_key_masked") else "",
        hasKey = (o["has_key"] as? JsonPrimitive)?.booleanOrNull ?: false,
        vision = (o["supports_vision"] as? JsonPrimitive)?.booleanOrNull ?: false,
        isDefault = (o["is_default"] as? JsonPrimitive)?.booleanOrNull ?: false, source = source)
}

private data class Preset(val label: String, val baseUrl: String, val model: String,
                          val ctxK: Int?, val vision: Boolean)

@Composable
private fun ProvidersPage(providerScope: ProviderScopeKey?, onChanged: () -> Unit) {
    if (providerScope == null) {
        Text("请先登录，再查看模型服务。")
        return
    }
    val scope = rememberCoroutineScope()
    val reads = remember(providerScope) { ProviderReadCycle(providerScope) }
    val formIntents = remember(providerScope) { ProviderFormIntents() }
    DisposableEffect(reads, formIntents) { onDispose { reads.dispose(); formIntents.dispose() } }
    val cached = providerCache.snapshot(providerScope)
    var catalog by remember(providerScope) { mutableStateOf(cached) }
    val shared = catalog.shared
    val mine = catalog.mine
    val myDefault = catalog.myDefault
    val provLoaded = catalog.loaded
    val presets = catalog.presets
    var err by remember { mutableStateOf("") }
    var defaultIntent by remember { mutableIntStateOf(0) }
    fun mounted() = reads.mounted(currentProviderScope())
    fun ownsProvider(id: String): Boolean =
        id in consumerOwnedProviderIds(catalog.mine.map { it.source }, catalog.shared.map { it.source })
    fun visibleProvider(id: String): Boolean =
        id.isNotBlank() && (catalog.mine.any { it.id == id } || catalog.shared.any { it.id == id })
    // 表单仅编辑当前账户的个人模型；空 editingId 表示新建。
    var formOpen by remember { mutableStateOf(false) }
    var editingId by remember { mutableStateOf("") }
    var fLabel by remember { mutableStateOf("") }
    var fBase by remember { mutableStateOf("") }
    var fKey by remember { mutableStateOf("") }
    var fModel by remember { mutableStateOf("") }
    /* 这一页不再有「上下文上限」输入框（fCtxK 已撤，上限归模型卡）。
       presetCtxK 不是漏撤的第二个输入框，也不是能改上限的口子：它是**预置自带的那个数**。
       网页 的 兼容约束——表单不发这一格时，「选 DeepSeek 预置新建」的 1000K 会被
       服务端缺省洗成 64K（_pending 的保留只保护更新路径，新建没带就是 64）。所以这一格
       只在新建时随草稿走一次，编辑态一律不发（编辑由模型卡 + 服务端保留单源持有）。
       界面上没有任何地方能改它：它只能被"点一颗预置"赋值，开单/换单即清零。 */
    var presetCtxK by remember { mutableStateOf<Int?>(null) }
    var fVision by remember { mutableStateOf(false) }
    var keyPh by remember { mutableStateOf("填入 API Key") }
    var result by remember { mutableStateOf("") }
    data class DeleteCandidate(val row: ProvRow)
    var confirmDel by remember { mutableStateOf<DeleteCandidate?>(null) }
    var deleteBusy by remember { mutableStateOf(false) }

    fun reload() {
        val currentScope = currentProviderScope()
        val ticket = reads.begin(currentScope) ?: return
        if (!providerCache.begin(ticket, currentScope)) return
        scope.launch {
            fun current(t: ProviderReadTicket) = reads.current(t, currentProviderScope())
            if (!current(ticket)) return@launch
            err = ""
            try {
                val data = providerRepository.read(ticket, ::current) ?: return@launch
                val sharedParsed = ((data["shared"] as? JsonArray) ?: JsonArray(emptyList()))
                    .mapNotNull { parseProv(it, personal = false) }
                val mineRows = ((data["mine"] as? JsonArray) ?: JsonArray(emptyList()))
                    .mapNotNull { parseProv(it, personal = true) }
                val ownIds = consumerOwnedProviderIds(mineRows.map { it.source }, sharedParsed.map { it.source })
                val mineParsed = mineRows.filter { it.id in ownIds }
                val defaultParsed = data["default"]?.jsonPrimitive?.contentOrNull
                val presetsParsed = buildList {
                    (data["presets"] as? JsonObject)?.forEach { (_, v) ->
                        val o = v as? JsonObject ?: return@forEach
                        val po = (o["preset"] as? JsonObject) ?: o
                        add(Preset(
                            label = po["label"]?.jsonPrimitive?.contentOrNull ?: "",
                            baseUrl = po["base_url"]?.jsonPrimitive?.contentOrNull ?: "",
                            model = po["model"]?.jsonPrimitive?.contentOrNull ?: "",
                            ctxK = po["max_context_k"]?.jsonPrimitive?.intOrNull,
                            vision = po["supports_vision"]?.jsonPrimitive?.booleanOrNull ?: false))
                    }
                }
                val next = ProviderCatalogSnapshot(sharedParsed, mineParsed, defaultParsed, presetsParsed, loaded = true)
                if (current(ticket) && providerCache.publish(ticket, next, currentProviderScope())) catalog = next
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                if (current(ticket)) err = "模型服务没拉到：" + (e.message ?: "")
            }
        }
    }
    LaunchedEffect(reads) { reload() }

    fun draft(): JsonObject = buildJsonObject {
        if (editingId.isNotEmpty()) put("id", editingId)
        put("label", fLabel.trim()); put("base_url", fBase.trim())
        put("api_key", fKey.trim()); put("model", fModel.trim())
        // 上限只跟「新建 + 点过预置」这一条路走一次：编辑态不发，服务端保留库里那份
        if (editingId.isEmpty() && presetCtxK != null) presetCtxK?.let { put("max_context_k", it) }
        put("supports_vision", fVision); put("is_default", false)
    }
    fun testBox(t: String) { result = t }
    fun changedForm() { formIntents.changed(); result = "" }
    fun openForm(p: ProvRow?) {
        if (!mounted() || (p != null && !ownsProvider(p.id))) return
        changedForm()
        editingId = p?.id ?: ""
        fLabel = p?.label ?: ""; fBase = p?.baseUrl ?: ""
        fModel = p?.model ?: ""
        // 编辑态不复显上限（这一页改不了它），预置上限也清零：上一单的数不许跟着发
        presetCtxK = null
        fVision = p?.vision ?: false
        fKey = ""
        keyPh = if (p != null && p.keyMasked.isNotEmpty())
            "已设置（${p.keyMasked}），留空则不修改" else "填入 API Key"
        result = ""; formOpen = true
    }
    fun resultText(r: JsonObject): String {
        val ok = r["ok"]?.jsonPrimitive?.booleanOrNull ?: false
        return (if (ok) "✅ " else "❌ ") + (r["detail"]?.jsonPrimitive?.contentOrNull ?: "")
    }
    fun runTest(id: String) {
        if (!mounted() || !ownsProvider(id)) return
        val credential = captureProviderDefault(providerScope) ?: run { testBox("❌ 请重新登录"); return }
        val ticket = formIntents.beginTest() ?: return
        testBox("测试中…")
        scope.launch {
            fun current() = mounted() && credential.current() && formIntents.currentResult(ticket) && ownsProvider(id)
            if (!current()) return@launch
            try {
                val r = Api.testMyProvider(id, credential)
                if (current()) testBox(resultText(r))
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) { if (current()) testBox("❌ " + (e.message ?: "")) }
        }
    }
    fun runDraftTest() {
        val id = editingId
        if (!mounted() || (id.isNotEmpty() && !ownsProvider(id))) return
        val credential = captureProviderDefault(providerScope) ?: run { testBox("❌ 请重新登录"); return }
        val body = draft()
        val ticket = formIntents.beginTest() ?: return
        testBox("测试中…")
        scope.launch {
            fun current() = mounted() && credential.current() && formIntents.currentResult(ticket) &&
                (id.isEmpty() || ownsProvider(id))
            if (!current()) return@launch
            try {
                val r = Api.testMyProviderDraft(body, credential)
                if (current()) testBox(resultText(r))
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) { if (current()) testBox("❌ " + (e.message ?: "")) }
        }
    }
    fun saveDraft() {
        val id = editingId
        if (!mounted() || (id.isNotEmpty() && !ownsProvider(id))) return
        val credential = captureProviderDefault(providerScope) ?: run { testBox("❌ 请重新登录"); return }
        val body = draft()
        val ticket = formIntents.beginSave() ?: return
        scope.launch {
            try {
                if (!mounted() || !credential.current() || !formIntents.currentSave(ticket)) return@launch
                if (id.isNotEmpty()) {
                    if (!ownsProvider(id)) return@launch
                    Api.updateMyProvider(id, body, credential)
                } else Api.addMyProvider(body, credential)
                if (!mounted() || !credential.current()) return@launch
                if (formIntents.currentSave(ticket)) {
                    formOpen = false; editingId = ""; fKey = ""
                    changedForm(); testBox("✅ 已保存")
                }
                reload(); onChanged()
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) {
                if (mounted() && credential.current() && formIntents.currentSave(ticket) && formIntents.currentResult(ticket))
                    testBox("❌ " + (e.message ?: ""))
            } finally { formIntents.finishSave(ticket) }
        }
    }
    fun setMyDefault(id: String) {
        if (!mounted() || !visibleProvider(id)) return
        val intent = ++defaultIntent
        val credential = captureProviderDefault(providerScope)
        scope.launch {
            if (!mounted() || intent != defaultIntent || !visibleProvider(id)) return@launch
            try { if (credential != null && credential.current()) Api.setMyDefaultProvider(id, credential) }
            catch (e: CancellationException) { throw e }
            catch (_: Exception) { /* Preserve the manual local fallback. */ }
            synchronized(Prefs) {
                if (!mounted() || intent != defaultIntent || !visibleProvider(id)) return@launch
                Prefs.defaultProviderId = id
            }
            reload(); onChanged()
        }
    }

    Spacer(Modifier.height(12.dp))
    if (err.isNotEmpty()) {
        Text(err, fontSize = 13.sp, color = MaterialTheme.colorScheme.error,
            modifier = Modifier.padding(bottom = 12.dp))
    }
    // 骨架只属于"进程内第一次"：有缓存时上面两栏画的是旧真值，不该再垫一层等待态。
    if (!provLoaded && shared.isEmpty() && mine.isEmpty()) {
        Text("正在读取模型服务…", fontSize = 13.sp, color = text3Color(),
            modifier = Modifier.padding(bottom = 12.dp))
    }
    // 共享模型只允许个人默认选择；配置和已存凭据不进入个人编辑。
    Text("共享模型", fontSize = 12.5.sp, color = text3Color(),
        modifier = Modifier.padding(bottom = 8.dp))
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        shared.filter { it.id.isNotBlank() }.forEach { p ->
            ProvRowCard(p, personal = false, myDefault = myDefault,
                onMyDefault = { id -> setMyDefault(id) })
        }
    }
    Text("我的模型（自带 API Key）", fontSize = 12.5.sp, color = text3Color(),
        modifier = Modifier.padding(top = 22.dp, bottom = 8.dp))
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        mine.forEach { p ->
            ProvRowCard(p, personal = ownsProvider(p.id), myDefault = myDefault,
                onEdit = { openForm(p) },
                onTest = { id -> runTest(id) },
                onMyDefault = { id -> setMyDefault(id) },
                onDelete = { row ->
                    if (mounted() && ownsProvider(row.id) && !deleteBusy)
                        confirmDel = DeleteCandidate(row)
                })
        }
    }
    Spacer(Modifier.height(8.dp))
    SetMiniPrimary("添加我的模型", icon = FenverIcon.Plus) { openForm(null) }

    // —— 表单（.prov-form：虚线框，preset 胶囊行在最上）——
    if (formOpen) {
        Spacer(Modifier.height(12.dp))
        Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp))
            .border(1.dp, MaterialTheme.colorScheme.outline, RoundedCornerShape(12.dp))
            .padding(14.dp)) {
            if (presets.isNotEmpty()) {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    presets.forEach { ps ->
                        Box(Modifier.clip(CircleShape)
                            .border(1.dp, MaterialTheme.colorScheme.outline, CircleShape)
                            .clickable {
                                if (!mounted()) return@clickable
                                changedForm()
                                if (editingId.isEmpty()) fLabel = ps.label
                                fBase = ps.baseUrl; fModel = ps.model
                                // 预置自带的上限只在这一次进草稿（新建才发；编辑态点开也发不出去）
                                presetCtxK = ps.ctxK?.takeIf { it > 0 }
                                fVision = ps.vision
                            }.padding(horizontal = 11.dp, vertical = 4.dp)) {
                            Text(ps.label, fontSize = 12.5.sp,
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                }
                Spacer(Modifier.height(12.dp))
            }
            // 上限不再由这张表单收发，但预置那一份得让新单看得见（不然 1000K 落回 64K
            // 而用户毫无察觉）——这句就是那一次的出口，用 Text 印，不拼 HTML。
            presetCtxK?.let { pc ->
                if (editingId.isEmpty()) {
                    Text("这条预置的初始上限 ${pc}K（保存后到「选择模型」里改上限与思考能力）",
                        fontSize = 12.sp, color = text3Color(),
                        modifier = Modifier.padding(bottom = 10.dp))
                }
            }
            Field("显示名称", "例如 DeepSeek Chat", fLabel, { changedForm(); fLabel = it })
            Field("Base URL", "https://api.deepseek.com/v1", fBase, { changedForm(); fBase = it })
            Field("API Key", keyPh, fKey, { changedForm(); fKey = it }, password = true)
            Field("模型名", "deepseek-flash / qwen-vl-max", fModel, { changedForm(); fModel = it })
            // 这里原来是 Field("上下文上限（K token）"…)——上限的输入项
            // 撤到模型卡（两处都能改 = 两个真相），这一页只留连接配置。
            Text("模型上限与思考能力在「选择模型」里管理；这一页只放连接配置。",
                fontSize = 12.sp, color = text3Color(),
                modifier = Modifier.padding(bottom = 12.dp))
            Row(verticalAlignment = Alignment.CenterVertically,
                modifier = Modifier.padding(bottom = 14.dp)) {
                Checkbox(fVision, { changedForm(); fVision = it })
                Text("该模型支持图片输入（视觉）", fontSize = 14.sp,
                    color = MaterialTheme.colorScheme.onSurface)
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically) {
                SetMini("测试连通") { runDraftTest() }
                SetMiniPrimary("保存") { saveDraft() }
                SetMini("取消") { changedForm(); formOpen = false; editingId = ""; fKey = "" }
            }
            if (result.isNotEmpty()) {
                Text(result, fontSize = 13.sp,
                    color = if (result.startsWith("❌")) MaterialTheme.colorScheme.error
                    else MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(top = 10.dp))
            }
        }
    }

    confirmDel?.let { candidate ->
        AlertDialog(onDismissRequest = { if (confirmDel === candidate) confirmDel = null },
            title = { Text("删除「${candidate.row.label}」？") },
            confirmButton = {
                TextButton(onClick = {
                    if (!mounted() || deleteBusy || confirmDel !== candidate || !ownsProvider(candidate.row.id)) return@TextButton
                    val credential = captureProviderDefault(providerScope)
                    confirmDel = null
                    if (credential == null) { testBox("❌ 请重新登录"); return@TextButton }
                    deleteBusy = true
                    scope.launch {
                        try {
                            if (!mounted() || !credential.current() || !ownsProvider(candidate.row.id)) return@launch
                            Api.deleteMyProvider(candidate.row.id, credential)
                        } catch (e: CancellationException) { throw e }
                        catch (_: Exception) { /* refresh on failure */ }
                        finally { deleteBusy = false }
                        if (mounted() && credential.current()) { reload(); onChanged() }
                    }
                }) { Text("删除", color = MaterialTheme.colorScheme.error) }
            },
            dismissButton = { TextButton(onClick = { if (confirmDel === candidate) confirmDel = null }) { Text("取消") } })
    }
}

@Composable
private fun ProvRowCard(p: ProvRow, personal: Boolean, myDefault: String?,
                        onMyDefault: (String) -> Unit,
                        onEdit: (() -> Unit)? = null,
                        onTest: ((String) -> Unit)? = null,
                        onDelete: ((ProvRow) -> Unit)? = null) {
    val scheme = MaterialTheme.colorScheme
    var suffix = ""
    if (p.isDefault && !personal) suffix += "（服务默认）"
    if (myDefault == p.id) suffix += "（我的默认）"
    FenverSurface(
        modifier = Modifier.fillMaxWidth(),
        color = scheme.surfaceVariant,
        border = BorderStroke(1.dp, scheme.outline),
        shape = RoundedCornerShape(12.dp),
    ) {
        Column(Modifier.padding(horizontal = 12.dp, vertical = 10.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Column(Modifier.weight(1f)) {
                    Text(p.label + suffix, fontSize = 14.5.sp, fontWeight = FontWeight.SemiBold,
                        color = scheme.onSurface, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text(if (personal) "${p.model} · ${p.baseUrl} · ${p.keyMasked.ifBlank { "未填密钥" }}"
                        else "${p.model} · 共享服务",
                        fontSize = 12.sp, color = text3Color(), maxLines = 1,
                        overflow = TextOverflow.Ellipsis)
                }
                val tagC = if (p.hasKey) scheme.primary else scheme.error
                Box(Modifier.border(1.dp, tagC, CircleShape)
                    .padding(horizontal = 8.dp, vertical = 1.dp)) {
                    Text(if (p.hasKey) { if (p.vision) "可用·视觉" else "可用" } else "缺密钥",
                        fontSize = 11.sp, color = tagC)
                }
            }
            Spacer(Modifier.height(8.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalAlignment = Alignment.CenterVertically) {
                if (personal && onEdit != null) SetMini("编辑", icon = FenverIcon.Edit) { onEdit() }
                if (personal && onTest != null) SetMini("测试连通", icon = FenverIcon.Bolt) { onTest(p.id) }
                if (p.hasKey) SetMini("我的默认", icon = FenverIcon.Star) { onMyDefault(p.id) }
                if (personal && onDelete != null) SetMini("删除", icon = FenverIcon.Close, del = true) { onDelete(p) }
            }
        }
    }
}

@Composable
private fun Field(label: String, placeholder: String, value: String,
                  onValue: (String) -> Unit, password: Boolean = false,
                  keyboardType: KeyboardType = KeyboardType.Text) {
    Column(Modifier.fillMaxWidth().padding(bottom = 14.dp)) {
        Text(label, fontSize = 13.sp,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.padding(bottom = 6.dp))
        Box(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp))
            .background(MaterialTheme.colorScheme.surfaceVariant)
            .border(1.dp, MaterialTheme.colorScheme.outline, RoundedCornerShape(12.dp))) {
            BasicTextField(value, onValue, singleLine = true,
                visualTransformation = if (password) PasswordVisualTransformation()
                else VisualTransformation.None,
                keyboardOptions = KeyboardOptions(keyboardType = keyboardType),
                textStyle = TextStyle(fontSize = 14.sp,
                    color = MaterialTheme.colorScheme.onSurface),
                cursorBrush = SolidColor(MaterialTheme.colorScheme.primary),
                decorationBox = { inner ->
                    Box(Modifier.padding(horizontal = 12.dp, vertical = 9.dp)) {
                        if (value.isEmpty()) Text(placeholder, fontSize = 14.sp,
                            color = text3Color())
                        inner()
                    }
                },
                modifier = Modifier.fillMaxWidth())
        }
    }
}

/* ---------------- 提醒页（renderReminders + reminderStatusCard 逐字） ---------------- */

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun RemindersPage(identity: RenewalIdentity, hostCurrent: () -> Boolean,
                          onNote: (String, Boolean) -> Unit) {
    val ctx = LocalContext.current
    val authority = remember(identity) { ReminderPageAuthority(identity) }
    DisposableEffect(authority) { onDispose { authority.dispose() } }
    fun current() = hostCurrent() && authority.current(Prefs.requestIdentity(), ReminderStore.activeOwner())
    // 从系统设置那一页回来：网页靠 visibilitychange 重画状态卡，原生对位 ON_RESUME
    var permTick by remember { mutableIntStateOf(0) }
    val owner = LocalContext.current as? LifecycleOwner
    DisposableEffect(owner) {
        val obs = LifecycleEventObserver { _, ev ->
            if (ev == Lifecycle.Event.ON_RESUME && current()) permTick++
        }
        owner?.lifecycle?.addObserver(obs)
        onDispose { owner?.lifecycle?.removeObserver(obs) }
    }
    permTick
    val notifGranted = ReminderChannels.notificationsGranted(ctx)
    val exactOk = ReminderScheduler.exactAllowed(ctx)

    var remTick by remember { mutableIntStateOf(0) }
    var title by remember { mutableStateOf("") }
    var dateMillis by remember { mutableStateOf<Long?>(null) }
    var timeHM by remember { mutableStateOf<Pair<Int, Int>?>(null) }
    var repeat by remember { mutableStateOf("once") }
    var showDate by remember { mutableStateOf(false) }
    var showTime by remember { mutableStateOf(false) }
    val items = remember(remTick, permTick) {
        if (current()) ReminderStore.list(identity.owner) else emptyList()
    }
    if (!current()) return

    Spacer(Modifier.height(12.dp))
    // 状态卡排在表单之前、且空列表时也在（网页注释原话：它回答的是"为什么不响"）
    SetCard {
        ReminderStatusRow("提醒通知", notifGranted, "已开启", "通知权限、应用通知或提醒渠道未开启，无法收到提醒",
            onGo = {
                if (!current()) return@ReminderStatusRow
                val ok = runCatching {
                    if (Build.VERSION.SDK_INT >= 26) {
                        ctx.startActivity(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                            .putExtra(Settings.EXTRA_APP_PACKAGE, ctx.packageName)
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    } else {
                        ctx.startActivity(
                            Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS)
                                .setData(Uri.parse("package:" + ctx.packageName))
                                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    }
                }.isSuccess
                if (!ok) onNote("打不开系统那一页，请到系统设置里搜「Fenver」", true)
            })
        ReminderStatusRow("精准闹钟", exactOk, "已允许，仍可能受系统限制", "未允许，提醒可能延迟",
            divider = false,
            onGo = {
                if (!current()) return@ReminderStatusRow
                val ok = runCatching {
                    if (Build.VERSION.SDK_INT >= 31) {
                        ctx.startActivity(
                            Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM)
                                .setData(Uri.parse("package:" + ctx.packageName))
                                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    } else {
                        ctx.startActivity(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                            .putExtra(Settings.EXTRA_APP_PACKAGE, ctx.packageName)
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    }
                }.isSuccess
                if (!ok) onNote("打不开系统那一页，请到系统设置里搜「Fenver」", true)
            })
    }
    Spacer(Modifier.height(12.dp))

    // 表单：标题 + 日期时间 + 重复 + 添加（网页 .row 一行，原生排几行更稳）
    FormRow("提醒我什么", title, { title = it }, btn = "")
    Row(Modifier.fillMaxWidth().padding(vertical = 5.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.weight(1f).clip(RoundedCornerShape(12.dp))
            .border(1.dp, MaterialTheme.colorScheme.outline, RoundedCornerShape(12.dp))
            .clickable { showDate = true }
            .padding(horizontal = 12.dp, vertical = 10.dp)) {
            Text(dateMillis?.let { fmtMD(it) } ?: "提醒时间", fontSize = 14.sp,
                color = if (dateMillis == null) text3Color()
                else MaterialTheme.colorScheme.onSurface)
        }
        Box(Modifier.weight(1f).clip(RoundedCornerShape(12.dp))
            .border(1.dp, MaterialTheme.colorScheme.outline, RoundedCornerShape(12.dp))
            .clickable { showTime = true }
            .padding(horizontal = 12.dp, vertical = 10.dp)) {
            Text(timeHM?.let { "%02d:%02d".format(it.first, it.second) } ?: "时间",
                fontSize = 14.sp,
                color = if (timeHM == null) text3Color()
                else MaterialTheme.colorScheme.onSurface)
        }
    }
    Spacer(Modifier.height(4.dp))
    Row(horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalAlignment = Alignment.CenterVertically) {
        listOf("once" to "只一次", "daily" to "每天", "weekly" to "每周").forEach { (v, l) ->
            val on = repeat == v
            Box(Modifier.clip(CircleShape)
                .then(if (on) Modifier.background(MaterialTheme.colorScheme.primaryContainer)
                else Modifier.border(1.dp, MaterialTheme.colorScheme.outline, CircleShape))
                .clickable { repeat = v }
                .padding(horizontal = 12.dp, vertical = 7.dp)) {
                Text(l, fontSize = 12.5.sp,
                    color = if (on) MaterialTheme.colorScheme.primary
                    else MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        Spacer(Modifier.weight(1f))
        SetMiniPrimary("添加") {
            if (!current()) return@SetMiniPrimary
            val t = title.trim()
            if (t.isEmpty()) { onNote("先写上要提醒什么", true); return@SetMiniPrimary }
            val d = dateMillis; val hm = timeHM
            if (d == null || hm == null) { onNote("时间还没选好", true); return@SetMiniPrimary }
            // too_many 的整句文案（壳侧判据同 REMinders.MAX_PER_OWNER）
            if (ReminderStore.list(identity.owner).size >= 32) {
                onNote("这个人已经有 32 条提醒了，先取消几条", true); return@SetMiniPrimary
            }
            val cal = java.util.Calendar.getInstance().apply {
                timeInMillis = d
                set(java.util.Calendar.HOUR_OF_DAY, hm.first)
                set(java.util.Calendar.MINUTE, hm.second)
                set(java.util.Calendar.SECOND, 0)
                set(java.util.Calendar.MILLISECOND, 0)
            }
            val scheduled = synchronized(Prefs) {
                if (!current()) return@SetMiniPrimary
                val item = ReminderStore.add(identity.owner, cal.timeInMillis, t, "", repeat)
                if (item == null) {
                    onNote("没能设这条提醒：存储未确认", true); return@SetMiniPrimary
                }
                if (ReminderScheduler.schedule(ctx, item)) true
                else {
                    val removed = ReminderStore.cancel(identity.owner, item.id)
                    ReminderScheduler.cancel(ctx, item.id)
                    onNote(if (removed) "没能安排这条闹钟，请检查系统设置后再试"
                           else "闹钟未确认且记录未能撤回，请检查提醒列表", true)
                    remTick++
                    false
                }
            }
            if (!scheduled || !current()) return@SetMiniPrimary
            onNote("", false)
            title = ""; dateMillis = null; timeHM = null; repeat = "once"
            remTick++
        }
    }
    Spacer(Modifier.height(12.dp))

    if (items.isEmpty()) {
        Text("还没有提醒", fontSize = 13.sp,
            color = MaterialTheme.colorScheme.onSurfaceVariant)
        // 日期/时间选择器在空列表分支也要能弹——return 前先挂上
    } else {
        SetCard {
            items.forEachIndexed { i, r ->
                Row(Modifier.fillMaxWidth().heightIn(min = 52.dp).padding(horizontal = 16.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Text(r.title.ifBlank { "提醒" }, style = MaterialTheme.typography.bodyLarge,
                        color = MaterialTheme.colorScheme.onSurface, maxLines = 1,
                        overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                    val hist = fmtFiredHistory(r.firedAt, r.missed)
                    Text(fmtReminderAt(r.at) +
                            when (r.repeat) { "daily" -> " 每天"; "weekly" -> " 每周"; else -> "" } +
                            if (hist.isNotEmpty()) " · $hist" else "",
                        fontSize = 14.sp, color = text3Color(), maxLines = 1)
                    SetMini("取消", del = true) {
                        synchronized(Prefs) {
                            if (!current() || r.owner != identity.owner) return@SetMini
                            if (ReminderStore.cancel(identity.owner, r.id)) {
                                ReminderScheduler.cancel(ctx, r.id)
                                remTick++
                            } else onNote("这条提醒未能取消，请刷新后再试", true)
                        }
                    }
                }
                if (i != items.size - 1) {
                    Box(Modifier.fillMaxWidth().height(1.dp)
                        .background(MaterialTheme.colorScheme.outline))
                }
            }
        }
    }

    if (showDate) {
        val st = rememberDatePickerState()
        DatePickerDialog(onDismissRequest = { showDate = false },
            confirmButton = {
                TextButton(onClick = {
                    if (!current()) { showDate = false; return@TextButton }
                    st.selectedDateMillis?.let { utc ->
                        val c = java.util.Calendar.getInstance(
                            java.util.TimeZone.getTimeZone("UTC")).apply {
                            timeInMillis = utc
                        }
                        val local = java.util.Calendar.getInstance().apply {
                            clear()
                            set(c.get(java.util.Calendar.YEAR),
                                c.get(java.util.Calendar.MONTH),
                                c.get(java.util.Calendar.DAY_OF_MONTH))
                        }
                        dateMillis = local.timeInMillis
                    }
                    showDate = false
                }) { Text("确定") }
            }) { DatePicker(state = st) }
    }
    if (showTime) {
        val st = rememberTimePickerState(
            initialHour = timeHM?.first ?: 9,
            initialMinute = timeHM?.second ?: 0, is24Hour = true)
        AlertDialog(onDismissRequest = { showTime = false },
            confirmButton = {
                TextButton(onClick = {
                    if (current()) timeHM = st.hour to st.minute
                    showTime = false
                }) {
                    Text("确定")
                }
            },
            text = { TimePicker(state = st) })
    }
}

/* reminderStatusCard 的一行：标签 + 状态值 + set-mini「去设置」。
   （不复用 SetRow——那行的图标槽在这里没有图标，且整行不可点，只有按钮可点。） */
@Composable
private fun ReminderStatusRow(label: String, granted: Boolean, okText: String,
                              badText: String, divider: Boolean = true,
                              onGo: () -> Unit) {
    Row(Modifier.fillMaxWidth().heightIn(min = 52.dp).padding(horizontal = 16.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Column(Modifier.weight(1f).padding(vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(label, style = MaterialTheme.typography.bodyLarge,
                color = MaterialTheme.colorScheme.onSurface)
            Text(if (granted) okText else badText,
                style = MaterialTheme.typography.bodyMedium,
                color = if (granted) MaterialTheme.colorScheme.onSurfaceVariant
                    else MaterialTheme.colorScheme.error)
        }
        SetMini("去设置", onClick = onGo)
    }
    if (divider) {
        Box(Modifier.fillMaxWidth().height(1.dp)
            .background(MaterialTheme.colorScheme.outline))
    }
}

/** fmtReminderAt：月/日 时:分（网页注释：跨年提醒没意义）。 */
private fun fmtReminderAt(ms: Long): String =
    java.text.SimpleDateFormat("MM/dd HH:mm", java.util.Locale.US).format(java.util.Date(ms))

private fun fmtMD(ms: Long): String =
    java.text.SimpleDateFormat("MM/dd", java.util.Locale.US).format(java.util.Date(ms))

/** fmtFiredHistory 逐字：上次发出 … / N 次到点没发出 / 到点还没响过。 */
private fun fmtFiredHistory(firedAt: Long, missed: Long): String {
    val parts = ArrayList<String>()
    if (firedAt > 0) parts.add("上次发出 " + fmtReminderAt(firedAt))
    if (missed > 0) parts.add("$missed 次到点没发出")
    return if (parts.isEmpty()) "到点还没响过" else parts.joinToString(" · ")
}

/* 点击即败的专属文案（，R2-AC-2「断网」那一格）。
   只分两类：够不着服务（IOException 一族）说网络话；服务端给了明确回答的
   把 detail 原样念出来——与网页 setStatus("导出失败：" + e.message) 同一口径。 */
private fun exportClickFailure(e: Throwable): String = when {
    e is java.io.IOException -> "导出失败：网络似乎不通，请检查连接后重试"
    else -> "导出失败：" + (e.message ?: "未知原因")
}
