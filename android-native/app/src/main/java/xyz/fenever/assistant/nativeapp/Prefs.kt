package xyz.fenever.assistant.nativeapp

import android.content.Context
import android.content.SharedPreferences
import kotlinx.serialization.Serializable
import kotlinx.serialization.decodeFromString
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

/* 本机配置与凭据存储。结构照抄网页端 localStorage 的那套事实来源：
 * - identities/currentId：这台机器上认识谁（多账户切换），上限 5 个人；
 *   条目字段与 app.js 的 addIdentity 逐一对应（userId/username/role/
 *   lastSessionId/providerId/addedAt）。网页方案 C 不存凭据明文（走 Cookie），
 *   原生没有 Cookie 通道，Bearer 令牌与续命凭据都落加密区（SecretStore）；
 *   条目里的 token 字段只是旧版明文数据的迁移来源，启动后立即清空。
 * - persona:{sessionId}：角色设定按会话存，全局不共享。
 * - contextTokensK：上下文预算（k token），默认 8，同网页。
 * - reminders：提醒存在设备侧（服务端没有这件事），所以原生也是本机排期。
 */
@Serializable
data class Identity(val userId: String, val username: String = "", val role: String = "user",
                    val token: String = "", val lastSessionId: String = "",
                    val providerId: String = "", val addedAt: String = "")

/* 思考偏好的每格值（Task 10）：enabled 的默认值必须是 false。服务端从 Task 12B 起**有**
 * thinking_level 这一格（可发的档位仍只有登记表里核实过的那几条，今天一条都没有，所以
 * 带了档位也发不出去）；客户端接线在 Task 13。默认开就等于界面在承诺一件发不出去的事。
 * 两格都带默认值：旧版本机 JSON 里缺任何一格都解得开，不炸启动。 */
@Serializable
private data class ThinkingPref(val enabled: Boolean = false, val level: String = "")

object Prefs {
    private const val PREF_NAME = "ai_native_prefs"
    private const val IDENTITY_CAP = 5
    private lateinit var sp: SharedPreferences
    private val json = Json { ignoreUnknownKeys = true }
    private val identityListCache = identityPreferenceCache(json)
    // 加密区建不起来时的退路：令牌只活在这个进程里，进程一死就要重新登录。
    // 宁可多输一次口令，也不把令牌落回明文文件。
    private val tokenMemory = java.util.concurrent.ConcurrentHashMap<String, String>()

    // Process-only generation; all identity transitions and renewal CAS share this monitor.
    private var identityGeneration = 0L

    @Synchronized
    fun init(ctx: Context) {
        identityGeneration++
        identityListCache.clear()
        accountDraftHandoff.clear()
        sp = ctx.applicationContext.getSharedPreferences(PREF_NAME, Context.MODE_PRIVATE)
        // 续命凭据与会话令牌都进 Keystore 加密区（v0.39 M-8）
        SecretStore.init(ctx)
        migrateLegacyTokens()
        // 旧全局预算键只搬给「已选定默认模型」的那一位；没选定就留到 loadModelsNow 后再搬。
        migrateContextBudget()
        // 单主题：没有外观偏好需要恢复。
    }

    /** 旧版把会话令牌明文写在 identities JSON 里：搬进加密区（或进程内存）后立刻抹掉。 */
    private fun migrateLegacyTokens() {
        val list = readIdentities()
        if (list.none { it.token.isNotEmpty() }) return
        val cleaned = list.map {
            if (it.token.isEmpty()) it else {
                stashToken(it.userId, it.token)
                it.copy(token = "")
            }
        }
        saveIdentities(cleaned)
    }

    var baseUrl: String
        @Synchronized get() = if (BuildConfig.STAGING_ONLY)
            StagingNetwork.origin?.toString()?.removeSuffix("/").orEmpty()
        else sp.getString("base_url", null) ?: BuildConfig.DEFAULT_BASE_URL
        @Synchronized set(value) {
            check(!BuildConfig.STAGING_ONLY) { "测试版服务地址固定" }
            accountDraftHandoff.clear()
            identityGeneration++
            sp.edit().putString("base_url", value.trim().trimEnd('/')).apply()
        }

    /* 触感反馈总开关（借鉴 WorkBuddy 的同名设置行）：默认开，关掉后
     * 设置页所有行点击、分段选择与开关都不再震动。 */
    var hapticsEnabled: Boolean
        get() = sp.getBoolean("haptics_enabled", true)
        set(value) = sp.edit().putBoolean("haptics_enabled", value).apply()

    // Paid prediction is explicit and scoped to the current account and service origin.
    private fun followUpModelKey(owner: String, server: String): String {
        val scope = "$owner|$server".toByteArray(Charsets.UTF_8)
        val digest = lowerHex(java.security.MessageDigest.getInstance("SHA-256").digest(scope))
        return "followup_model_enabled_$digest"
    }

    fun followUpModelEnabled(owner: String, server: String): Boolean =
        owner.isNotBlank() && sp.getBoolean(followUpModelKey(owner, server), false)

    fun setFollowUpModelEnabled(owner: String, server: String, enabled: Boolean) {
        if (owner.isNotBlank() && currentEntry()?.userId == owner && baseUrl == server)
            sp.edit().putBoolean(followUpModelKey(owner, server), enabled).apply()
    }

    /* 上下文预算（k token），聊天发送前按它截断历史。
     * v0.39.x 驾驶舱起降级为「迁移来源」：新读取一律走 contextBudgetK(providerId)，
     * 本键只在 migrateContextBudget() 里被搬进按模型存的 map，之后不再写。 */
    var contextTokensK: Int
        get() = sp.getInt("context_tokens_k", 8)
        set(value) = sp.edit().putInt("context_tokens_k", value.coerceIn(2, 10000)).apply()

    /* v0.39.x 模型驾驶舱：上下文预算按「模型（provider id）」存一份 K 值（网页端
     * 「用户+provider」map 的本机对位——原生一台机一个登录态概念，键只到 provider）。
     * 值一律是 K token；对模型档案 max_context_k 的 min 由读数侧再夹一次
     *（Api.outbound 那层防线保留），这里只管存储与兜底夹逼。 */
    private fun budgetMapKey(): String = "context_budget_map"

    // SharedPreferences remains authoritative. Reuse only the decoded value
    // of the exact raw string just read; never cache a mutable budget map.
    private val budgetCache = RawPreferenceValueCache { raw ->
        runCatching { json.decodeFromString<Map<String, Int>>(raw) }.getOrNull() ?: emptyMap()
    }

    private fun budgetMap(): Map<String, Int> =
        budgetCache.read(sp.getString(budgetMapKey(), "{}") ?: "{}")

    fun contextBudgetK(providerId: String): Int {
        val cap = 10000 // 硬兜底上限：真实上限由调用方与 ModelInfo.max_context_k 取 min
        return budgetMap()[providerId]?.coerceIn(1, cap) ?: contextTokensK.coerceIn(1, cap)
    }

    /** map 里**原始**那一份（没夹过）：上限调小时"存着的预算越过了新上限"这件事
     *  只有拿它比才看得出来——`contextBudgetK` 读数时已经夹过，拿夹过的数比上限，
     *  那条分支恒不成立，本机那份越界值就一直躺着（spec §3.2 禁的正是这个）。
     *  没记过返回 0，调用方按"没什么可夹"处理。与网页 contextBudgetWantedK 同一判据。 */
    fun contextBudgetWantedK(providerId: String): Int = budgetMap()[providerId] ?: 0

    fun setContextBudget(providerId: String, k: Int) {
        if (providerId.isEmpty()) return
        val map = budgetMap().toMutableMap()
        map[providerId] = k.coerceIn(1, 10000)
        sp.edit().putString(budgetMapKey(), json.encodeToString(map)).apply()
    }

    /** 旧全局滑杆键只搬一次：map 已存在就直接收工；还没选过模型就先留着旧键，
     *  下次（loadModelsNow 定出默认 provider 后）再搬——不丢用户调过的预算。 */
    fun migrateContextBudget() {
        if (sp.contains(budgetMapKey())) return
        val pid = defaultProviderId
        if (pid.isEmpty()) return
        setContextBudget(pid, contextTokensK)
        sp.edit().remove("context_tokens_k").apply()
    }

    /* v0.39.x 驾驶舱 Task 10：思考偏好（这台设备自己的开关与档位）。
     * 与预算同一族写法——一个 JSON map 键 + 复合内键，内键形状照 usage 表的 "sid:pid"
     * 改成 "userId:providerId"：换身份读的是自己那一格，上一个人的开关不会跟着
     * provider id 回来（网页端 fv.thinking.<userId>.v1 的本机对位）。
     * 三条纪律：① 只在本机，不发服务端；② enabled 默认 **false**（不给全站悄悄改
     * 计费行为）；③ 档位归一只有这一处——本机存的值不在候选里就落「服务端默认档」，
     * 默认档也不在候选里就落第一档，界面上不存在"有档位但默认档为空"那种存不下的状态。 */
    private fun thinkingMapKey(): String = "thinking_prefs_map"

    private fun thinkingSlot(providerId: String): String {
        val uid = currentEntry()?.userId ?: ""
        return "$uid:$providerId"
    }

    private fun thinkingMap(): MutableMap<String, ThinkingPref> =
        runCatching {
            json.decodeFromString<Map<String, ThinkingPref>>(
                sp.getString(thinkingMapKey(), "{}") ?: "{}")
        }.getOrNull()?.toMutableMap() ?: mutableMapOf()

    fun thinkingEnabled(providerId: String): Boolean =
        thinkingMap()[thinkingSlot(providerId)]?.enabled ?: false

    /** 当前会用的档位：候选为空给空串（"这个模型没有档位"是事实，不编一个假的）。 */
    fun thinkingLevel(providerId: String, levels: List<String>,
                      thinkingDefault: String): String {
        if (levels.isEmpty()) return ""
        val saved = thinkingMap()[thinkingSlot(providerId)]?.level.orEmpty()
        if (levels.contains(saved)) return saved
        return if (levels.contains(thinkingDefault)) thinkingDefault else levels.first()
    }

    /** 本机**原样**存着的那个标签（不做归一）：§5.3 那句"偏好里的标签已经没有了"
     *  必须拿它跟当前清单比，用 thinkingLevel 的归一结果比就恒成立、永远说不出这句话。 */
    fun thinkingLevelSaved(providerId: String): String =
        thinkingMap()[thinkingSlot(providerId)]?.level.orEmpty()

    fun setThinkingEnabled(providerId: String, enabled: Boolean) {
        if (providerId.isEmpty()) return
        val map = thinkingMap()
        val slot = thinkingSlot(providerId)
        map[slot] = (map[slot] ?: ThinkingPref()).copy(enabled = enabled)
        sp.edit().putString(thinkingMapKey(), json.encodeToString(map)).apply()
    }

    fun setThinkingLevel(providerId: String, level: String) {
        if (providerId.isEmpty()) return
        val map = thinkingMap()
        val slot = thinkingSlot(providerId)
        map[slot] = (map[slot] ?: ThinkingPref()).copy(level = level)
        sp.edit().putString(thinkingMapKey(), json.encodeToString(map)).apply()
    }

    /* 断网提醒「今日不再显示」：存静音当天日期（yyyy-MM-dd），隔天自动失效。 */
    var offlineMuteDate: String
        get() = sp.getString("offline_mute_date", "") ?: ""
        set(value) = sp.edit().putString("offline_mute_date", value).apply()

    /* 手动选定的语音识别引擎（第 6 轮真机反馈：默认引擎连不上它自己的服务器，
     * 错误码 11，开麦克风没用——得能换引擎并记住选择）。空串 = 跟随系统默认。 */
    var voiceEnginePkg: String
        get() = sp.getString("voice_engine_pkg", "") ?: ""
        set(value) = sp.edit().putString("voice_engine_pkg", value).apply()
    var voiceEngineCls: String
        get() = sp.getString("voice_engine_cls", "") ?: ""
        set(value) = sp.edit().putString("voice_engine_cls", value).apply()

    // ---------- 身份清单（多账户） ----------
    @Synchronized
    fun readIdentities(): List<Identity> {
        val raw = sp.getString("identities", null) ?: run {
            identityListCache.clear()
            return emptyList()
        }
        return identityListCache.read(raw)
    }

    private fun saveIdentities(list: List<Identity>) {
        identityListCache.clear()
        sp.edit().putString("identities", json.encodeToString(list)).apply()
    }

    var currentId: String
        @Synchronized get() = sp.getString("current_id", "").orEmpty()
        @Synchronized set(value) {
            identityGeneration++
            sp.edit().putString("current_id", value).apply()
        }

    /** 当前那一条：currentId 缺失或指向已不在清单里的人 → 取最新那条并写回
     *（与 app.js 的 currentEntry 同一条兜底规则）。 */
    @Synchronized
    fun currentEntry(): Identity? {
        val list = readIdentities()
        if (list.isEmpty()) return null
        val selected = currentId
        list.find { it.userId == selected }?.let { return it }
        val hit = list.sortedByDescending { it.addedAt }.first()
        currentId = hit.userId
        return hit
    }

    @Synchronized
    private fun patchCurrent(fields: Identity.() -> Identity) {
        val hit = currentEntry() ?: return
        saveIdentities(readIdentities().map { if (it.userId == hit.userId) it.fields() else it })
    }

    /** 登录/注册成功后记一个人：同 userId 旧条目先去掉再追加，超上限挤掉最旧的。
     * 返回被挤掉那几位的令牌（调用方负责 best-effort 调服务端 logout 让它们失效；
     * 本机只忘不撤会留下看不见的活凭据——M-8 第 3 条）。
     * minSdk 24 没有 java.time，addedAt 用定长毫秒串，排序语义与 ISO 串等价。 */
    @Synchronized
    fun addIdentity(res: AuthResult): List<String> {
        // A new login is a new local incarnation; never restore a previous login's drafts.
        currentDraftAccountKey()?.takeIf { it.owner != res.user_id }?.let(accountDraftHandoff::capture)
        accountDraftHandoff.forgetOwner(res.user_id)
        val list = readIdentities().filter { it.userId != res.user_id }.toMutableList()
        list.add(Identity(userId = res.user_id, username = res.username, role = res.role,
            addedAt = "%013d".format(System.currentTimeMillis())))
        saveIdentities(list)
        currentId = res.user_id
        /* v0.39 M-8：会话令牌与续命凭据都只进加密区，清单里不再留明文。
         * adopt 来的令牌也走同一条路；两个 SecretStore 方法在加密区不可用时
         * 静默降级（令牌只活进程内存）。 */
        stashToken(res.user_id, res.token)
        SecretStore.save(res.user_id, res.device_secret)
        val evicted = mutableListOf<String>()
        while (readIdentities().size > IDENTITY_CAP) {
            val oldest = readIdentities().minByOrNull { it.addedAt }!!
            val dead = tokenFor(oldest.userId)
            saveIdentities(readIdentities().filter { it.userId != oldest.userId })
            accountDraftHandoff.forgetOwner(oldest.userId)
            dropToken(oldest.userId)
            SecretStore.drop(oldest.userId)
            if (dead.isNotEmpty()) evicted += dead
        }
        return evicted
    }

    @Synchronized
    fun dropIdentity(userId: String) {
        accountDraftHandoff.forgetOwner(userId)
        sp.edit().remove(avatarCacheKey(userId, baseUrl)).apply()
        saveIdentities(readIdentities().filter { it.userId != userId })
        // 本机忘掉这个人 = 服务端那把续命凭据在本机也不再留着（调用方会先/随后
        // 用 tokenFor 拿到的令牌去调 logout；这里只负责本机侧不再保留）。
        dropToken(userId)
        SecretStore.drop(userId)
        if (currentId == userId) currentId = ""
    }

    @Synchronized
    fun switchTo(userId: String): Boolean {
        val hit = readIdentities().find { it.userId == userId } ?: return false
        currentDraftAccountKey()?.takeIf { it.owner != hit.userId }?.let(accountDraftHandoff::capture)
        currentId = userId
        return true
    }

    fun touchIdentity(username: String, role: String) =
        patchCurrent { copy(username = username, role = role) }

    // ---------- 当前身份的派生读写（都落在清单条目上，不再单独存键） ----------
    /* 令牌本体不在条目里：SecretStore 加密区优先，加密区不可用时退到进程内存。
     * 旧版留下的明文 token 字段由 migrateLegacyTokens() 搬走并清空。 */
    var token: String
        @Synchronized get() {
            val id = currentEntry()?.userId ?: return ""
            return tokenFor(id)
        }
        @Synchronized set(value) {
            val id = currentEntry()?.userId ?: return
            identityGeneration++
            if (value.isEmpty()) accountDraftHandoff.forgetOwner(id)
            stashToken(id, value)
        }

    /** 指定身份那一枚令牌：删别人/退出登录时要在丢掉条目之前拿到它去调 logout。 */
    @Synchronized
    fun tokenFor(userId: String): String {
        if (userId.isEmpty()) return ""
        val encrypted = SecretStore.readToken(userId)
        if (encrypted.isNotEmpty()) return encrypted
        return tokenMemory[userId].orEmpty()
    }

    private fun stashToken(userId: String, token: String) {
        if (userId.isEmpty()) return
        if (token.isEmpty()) { dropToken(userId); return }
        if (SecretStore.ready) {
            SecretStore.saveToken(userId, token)
            // saveToken 内部吞异常（加密区坏了不该炸登录）：回读一次确认真的落住了，
            // 没落住就退回进程内存，别让一次静默失败变成"重启后凭空掉登录"。
            if (SecretStore.readToken(userId) == token) tokenMemory.remove(userId)
            else tokenMemory[userId] = token
        } else {
            tokenMemory[userId] = token
        }
    }

    private fun dropToken(userId: String) {
        SecretStore.dropToken(userId)
        tokenMemory.remove(userId)
    }

    /** Broadcast receivers must not call init/currentEntry (would mutate
     * generation/fallback). Read the raw persisted selector, never credentials. */
    @Synchronized
    internal fun persistedReminderOwner(ctx: Context): String? =
        ctx.applicationContext.getSharedPreferences(PREF_NAME, Context.MODE_PRIVATE)
            .getString("current_id", "")?.takeIf { it.isNotBlank() }

    /** One random id per installed app and owner/server, generated only for an
     * explicit future device-sharing authority. No hardware ID or screen value
     * is ever used. Stale generation and failed private persistence fail closed. */
    @Synchronized
    internal fun deviceContextDeviceId(identity: RenewalIdentity): String? {
        if (identity != requestIdentity() || identity.owner.isBlank() || identity.server.isBlank()) return null
        val pair = "${identity.owner.length}:${identity.owner}${identity.server.length}:${identity.server}"
        val key = "device_context_id_" + java.security.MessageDigest.getInstance("SHA-256")
            .digest(pair.toByteArray(Charsets.UTF_8)).joinToString("") { "%02x".format(it.toInt() and 0xff) }
        val existing = runCatching { sp.getString(key, null) }.getOrElse { return null }
        if (existing != null) return existing.takeIf { xyz.fenever.assistant.core.DeviceContextPayload.validDeviceId(it) }
        val generated = xyz.fenever.assistant.core.DeviceContextPayload.newDeviceId()
        return if (runCatching { sp.edit().putString(key, generated).commit() }.getOrDefault(false)) generated else null
    }

    /** Only a still locally authenticated identity may take an ordinary draft archive. */
    @Synchronized
    private fun currentDraftAccountKey(): DraftAccountKey? {
        val hit = readIdentities().find { it.userId == currentId } ?: return null
        if (tokenFor(hit.userId).isBlank()) return null
        return DraftAccountKey(hit.userId, baseUrl, hit.addedAt).takeIf { it.valid }
    }

    @Synchronized internal fun draftAccountKey(identity: RenewalIdentity): DraftAccountKey? =
        if (requestIdentity() == identity) currentDraftAccountKey() else null

    /** Also captures anonymous and explicit-token override requests: switching
     * accounts or same-origin re-entry must invalidate them even without a token. */
    @Synchronized
    internal fun requestIdentity(): RenewalIdentity =
        RenewalIdentity(currentId, baseUrl, identityGeneration)

    @Synchronized
    internal fun requestCapture(): RenewalScope {
        // Resolve a legacy missing selection only when starting a new request.
        // Response checks must never select a fallback identity as a side effect.
        val owner = currentEntry()?.userId
        return requestIdentity().let { RenewalScope(it, owner?.let(::tokenFor).orEmpty()) }
    }

    @Synchronized
    internal fun latestRenewalScope(identity: RenewalIdentity): RenewalScope? {
        if (identity != requestIdentity() || identity.owner.isEmpty()) return null
        val currentToken = tokenFor(identity.owner)
        return if (currentToken.isNotEmpty()) RenewalScope(identity, currentToken) else null
    }

    /** A credential capture is never persisted or exposed to UI state. */
    @Synchronized
    internal fun renewalScope(): RenewalScope? {
        val id = currentEntry()?.userId ?: return null
        val token = tokenFor(id)
        if (token.isEmpty()) return null
        return RenewalScope(RenewalIdentity(id, baseUrl, identityGeneration), token)
    }

    @Synchronized
    internal fun renewalCurrent(scope: RenewalScope): Boolean {
        return scope.identity == requestIdentity() &&
            scope.identity.owner.isNotEmpty() && tokenFor(scope.identity.owner) == scope.token
    }

    @Synchronized
    internal fun renewalSecret(scope: RenewalScope): String? =
        if (renewalCurrent(scope)) SecretStore.read(scope.identity.owner) else null

    @Synchronized
    internal fun commitRenewal(scope: RenewalScope, fresh: String,
                               oldSecret: String?, newSecret: String?): RenewalScope? {
        if (!renewalCurrent(scope) || fresh.isEmpty()) return null
        val id = scope.identity.owner
        if (oldSecret != null) {
            if (newSecret.isNullOrEmpty() || SecretStore.read(id) != oldSecret) return null
            SecretStore.save(id, newSecret)
        }
        stashToken(id, fresh)
        return if (tokenFor(id) == fresh) RenewalScope(scope.identity, fresh) else null
    }

    @Synchronized
    internal fun dropExpiredRenewalSecret(scope: RenewalScope, oldSecret: String) {
        if (renewalCurrent(scope) && SecretStore.read(scope.identity.owner) == oldSecret)
            SecretStore.drop(scope.identity.owner)
    }

    var username: String
        get() = currentEntry()?.username ?: ""
        set(value) = patchCurrent { copy(username = value) }

    var role: String
        get() = currentEntry()?.role ?: "user"
        set(value) = patchCurrent { copy(role = value) }

    var defaultProviderId: String
        get() = currentEntry()?.providerId ?: ""
        set(value) = patchCurrent { copy(providerId = value) }

    var lastSessionId: String
        get() = currentEntry()?.lastSessionId ?: ""
        set(value) = patchCurrent { copy(lastSessionId = value) }

    val isAuthed: Boolean get() = token.isNotEmpty() && currentEntry() != null

    fun setPersona(sessionId: String, text: String) {
        val e = sp.edit()
        if (text.isEmpty()) e.remove("persona:$sessionId") else e.putString("persona:$sessionId", text)
        e.apply()
    }

    fun persona(sessionId: String): String = sp.getString("persona:$sessionId", "").orEmpty()

    /* ---------------- 冷启动快照（v0.41） ----------------
     * 用户真机反馈：「打开软件时会话需要加载一下才显示，点设置也要加载一下才完整」。
     * 根因是冷启动首帧没有任何本地数据，两处都要等一次网络往返（服务端在 Cloudflare
     * 隧道后面，往返 300ms~1s 量级），于是屏上先空一下再跳出来。
     *
     * 这里只存**上一次退出时已知的真值**：会话清单 + 模型清单 + 服务端默认模型。
     * 首帧直接拿它渲染，网络回来只负责把它变得更准（顺序、标题、可用性都会更新）。
     *
     * 隔离：按 userId 分键，且 load 时校验 owner——换账号后拿到的是空快照，不会把
     * 上一个人的会话标题显示给下一个人。登出不清这份文件也无害（读侧就挡住了），
     * 但 retained 的标题与令牌同级：都在应用私有存储里，没有额外暴露面。
     */
    @Serializable
    data class StartupSnapshot(
        val owner: String = "",
        val sessions: List<SessionSummary> = emptyList(),
        val models: List<ModelInfo> = emptyList(),
        val serverDefault: String? = null,
        val modelsOrigin: String = "",
        val modelsAdmin: Boolean? = null,
        val sessionsOrigin: String = "",
    )

    // Only tiny, server-confirmed avatar metadata is persisted; never photo
    // bytes/URI/credentials. The cache is scoped to exact owner and origin,
    // and every read/write rechecks the process generation.
    private const val AVATAR_CACHE_PREFIX = "avatar_cache:"
    private fun avatarCacheKey(owner: String, server: String): String {
        val digest = java.security.MessageDigest.getInstance("SHA-256")
            .digest((server + "\u0000" + owner).toByteArray(Charsets.UTF_8))
        return AVATAR_CACHE_PREFIX + digest.joinToString("") { "%02x".format(it.toInt() and 0xff) }
    }

    @Synchronized
    internal fun cachedAvatar(identity: RenewalIdentity): AvatarDescriptor? {
        if (identity.owner.isBlank() || identity.server.isBlank() || identity != requestIdentity()) return null
        val raw = sp.getString(avatarCacheKey(identity.owner, identity.server), null) ?: return null
        return runCatching { json.decodeFromString<AvatarDescriptor>(raw) }.getOrNull()?.takeIf { it.valid() }
    }

    @Synchronized
    internal fun rememberAvatar(identity: RenewalIdentity, value: AvatarDescriptor) {
        if (identity.owner.isBlank() || identity.server.isBlank() || identity != requestIdentity() ||
            !value.valid()) return
        sp.edit().putString(avatarCacheKey(identity.owner, identity.server), json.encodeToString(value)).apply()
    }

    private fun snapshotKey(owner: String): String = "startup_snapshot:" + owner

    /** 读某位用户的启动快照；没有、解析失败、或 owner 对不上，一律回空快照。 */
    fun snapshot(owner: String): StartupSnapshot {
        if (owner.isEmpty()) return StartupSnapshot()
        val raw = sp.getString(snapshotKey(owner), "") ?: ""
        if (raw.isEmpty()) return StartupSnapshot()
        val parsed = runCatching { json.decodeFromString<StartupSnapshot>(raw) }.getOrNull()
        return if (parsed != null && parsed.owner == owner) parsed else StartupSnapshot()
    }

    /** 覆盖写这一位用户的启动快照。owner 为空（未登录）直接不写。 */
    fun saveSnapshot(s: StartupSnapshot) {
        if (s.owner.isEmpty()) return
        runCatching { sp.edit().putString(snapshotKey(s.owner), json.encodeToString(s)).apply() }
    }

    /* 换服务器等于换一个身份世界：所有身份在新地址上都不作数，清凭据回登录页。 */
    @Synchronized
    fun setBaseUrlAndReauth(url: String) {
        if (BuildConfig.STAGING_ONLY) return
        baseUrl = url
        clearAuth()
    }

    /** 退出当前身份：调用方先向服务端撤销令牌，再走这里忘掉本机条目。 */
    @Synchronized
    fun forgetCurrent() {
        val hit = currentEntry() ?: return
        dropIdentity(hit.userId)
    }

    @Synchronized
    fun clearAuth() {
        accountDraftHandoff.clear()
        val avatarCache = sp.edit()
        sp.all.keys.filter { it.startsWith(AVATAR_CACHE_PREFIX) }.forEach { avatarCache.remove(it) }
        avatarCache.apply()
        saveIdentities(emptyList())
        currentId = ""
        // 清单整本清空 = 加密区也不能留任何一把（换服务器时旧地址那把在新地址上毫无意义）
        tokenMemory.clear()
        SecretStore.clear()
    }
}
