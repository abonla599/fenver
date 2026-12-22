package xyz.fenever.assistant.nativeapp.ui

/** Never carry a credential in UI/cache state. */
internal data class ScheduleScopeKey(val owner: String, val server: String, val generation: Long)
internal data class SchedItem(val text: String, val at: String, val done: Boolean)

/** One active process-local draft per observed identity; same-scope reopen retains it. */
internal class ScheduleScopeSlot<T : Any>(private val create: (ScheduleScopeKey) -> T) {
    private var scope: ScheduleScopeKey? = null
    private var value: T? = null

    @Synchronized
    fun adopt(currentScope: ScheduleScopeKey?): T? {
        if (scope != currentScope) {
            scope = currentScope
            value = currentScope?.let(create)
        }
        return value
    }

    @Synchronized
    fun peek(currentScope: ScheduleScopeKey?): T? =
        if (currentScope != null && currentScope == scope) value else null
}

/** Preserve the length-prefixed dirty fingerprint, including spaces and time. */
internal fun snapshotOf(items: List<SchedItem>): String {
    val sb = StringBuilder()
    for (it in items) {
        sb.append(it.text.length).append(':').append(it.text)
            .append(it.at.length).append(':').append(it.at)
            .append(if (it.done) '1' else '0')
    }
    return sb.toString()
}

internal data class ScheduleDraftSnapshot(
    val today: String = "",
    val day: String = "",
    val items: List<SchedItem> = emptyList(),
    val pristine: String = "",
    val days: List<String> = emptyList(),
    val loading: Boolean = false,
    val saving: Boolean = false,
    val error: String = "",
    val savedTick: Int = 0,
    val revision: Long = 0,
    val structure: Long = 0,
) {
    val dirty: Boolean get() = snapshotOf(items) != pristine
    val label: String get() = if (today.isEmpty()) "" else "${days.size} 天有安排"
}

internal class ScheduleHost(val scope: ScheduleScopeKey)
internal class ScheduleSwitchTicket(val host: ScheduleHost, val from: String, val target: String,
                                    val revision: Long)
internal class ScheduleReadTicket(val host: ScheduleHost, val from: String, val target: String?,
                                  val revision: Long)
internal class ScheduleSaveTicket(val host: ScheduleHost, val day: String, val revision: Long,
                                  val payload: List<SchedItem>)

internal sealed interface ScheduleNavigation {
    data object Keep : ScheduleNavigation
    data class Confirm(val ticket: ScheduleSwitchTicket) : ScheduleNavigation
    data class Read(val ticket: ScheduleReadTicket) : ScheduleNavigation
}
internal data class ScheduleReadData(val day: String, val items: List<SchedItem>, val days: List<String>)
internal data class ScheduleSaveData(val day: String, val items: List<SchedItem>, val count: Int)
internal data class ScheduleSaveApplied(val replacedDraft: Boolean)

internal const val SCHEDULE_UNKNOWN_SAVE = "保存结果未确认，请核对后再保存。"

/** Read/PUT transport uses the real API adapter; this layer never retries. */
internal class ScheduleDraftRepository(
    private val get: suspend (String?) -> ScheduleReadData,
    private val put: suspend (String, List<SchedItem>) -> ScheduleSaveData,
) {
    suspend fun read(ticket: ScheduleReadTicket, current: () -> Boolean): ScheduleReadData? {
        if (!current()) return null
        return get(ticket.target).takeIf { current() }
    }

    suspend fun save(ticket: ScheduleSaveTicket, current: () -> Boolean): ScheduleSaveData? {
        if (!current()) return null
        return put(ticket.day, ticket.payload).takeIf { current() }
    }
}

/** Scope, mounted view, day and dirty revision govern publication. Snapshot storage
 * is a single slot, provided by Compose in the UI and a plain variable in tests.
 * Main-dispatcher owned; it never retains a token and does not replace transport auth. */
internal class ScheduleDraftController(
    private val scope: ScheduleScopeKey,
    private val read: () -> ScheduleDraftSnapshot,
    private val write: (ScheduleDraftSnapshot) -> Unit,
) {
    private var mountedHost: ScheduleHost? = null
    private var activeRead: ScheduleReadTicket? = null
    private var activeSave: ScheduleSaveTicket? = null

    private fun abandonPending() {
        val s = read()
        activeRead = null
        activeSave = null
        if (s.loading || s.saving)
            write(s.copy(loading = false, saving = false,
                error = if (s.saving) SCHEDULE_UNKNOWN_SAVE else s.error))
    }

    fun mount(host: ScheduleHost) {
        if (host.scope != scope || mountedHost === host) return
        abandonPending()
        mountedHost = host
    }

    fun unmount(host: ScheduleHost) {
        if (mountedHost !== host) return
        mountedHost = null
        abandonPending()
    }

    fun mounted(host: ScheduleHost, currentScope: ScheduleScopeKey?): Boolean =
        mountedHost === host && host.scope == scope && scope == currentScope

    fun navigate(host: ScheduleHost, currentScope: ScheduleScopeKey?, target: String?): ScheduleNavigation {
        val s = read()
        if (!mounted(host, currentScope) || s.loading || s.saving) return ScheduleNavigation.Keep
        if (s.day.isNotEmpty() && s.dirty) {
            if (target.isNullOrEmpty() || target == s.day) {
                // User selecting the same dirty day may reopen its hidden draft after an error.
                if (target == s.day && s.error.isNotEmpty()) write(s.copy(error = ""))
                return ScheduleNavigation.Keep
            }
            return ScheduleNavigation.Confirm(ScheduleSwitchTicket(host, s.day, target, s.revision))
        }
        return startRead(host, target)
    }

    fun confirm(host: ScheduleHost, currentScope: ScheduleScopeKey?, ticket: ScheduleSwitchTicket): ScheduleNavigation {
        val s = read()
        if (!mounted(host, currentScope) || ticket.host !== host || s.loading || s.saving ||
            ticket.from != s.day) return ScheduleNavigation.Keep
        // A later edit must not be discarded under the earlier confirmation.
        if (ticket.revision != s.revision) return navigate(host, currentScope, ticket.target)
        return startRead(host, ticket.target)
    }

    private fun startRead(host: ScheduleHost, target: String?): ScheduleNavigation.Read {
        val s = read()
        val ticket = ScheduleReadTicket(host, s.day, target, s.revision)
        activeRead = ticket
        write(s.copy(loading = true, error = ""))
        return ScheduleNavigation.Read(ticket)
    }

    private fun ownsRead(ticket: ScheduleReadTicket, currentScope: ScheduleScopeKey?): Boolean =
        activeRead === ticket && mounted(ticket.host, currentScope)

    fun readCurrent(ticket: ScheduleReadTicket, currentScope: ScheduleScopeKey?): Boolean {
        val s = read()
        return ownsRead(ticket, currentScope) && s.day == ticket.from && s.revision == ticket.revision
    }

    fun applyRead(ticket: ScheduleReadTicket, currentScope: ScheduleScopeKey?,
                  data: ScheduleReadData): Boolean {
        if (!readCurrent(ticket, currentScope)) return false
        val s = read()
        if (data.day.isBlank() || (!ticket.target.isNullOrEmpty() && data.day != ticket.target)) {
            write(s.copy(error = "日程响应日期与请求不符，请重试。"))
            return false
        }
        write(s.copy(today = if (ticket.target.isNullOrEmpty()) data.day else s.today,
            day = data.day, items = data.items.toList(), pristine = snapshotOf(data.items),
            days = data.days.toList(), error = "", revision = s.revision + 1,
            structure = s.structure + 1))
        return true
    }

    fun failRead(ticket: ScheduleReadTicket, currentScope: ScheduleScopeKey?, detail: String): Boolean {
        if (!readCurrent(ticket, currentScope)) return false
        // Keep old day and draft on a failed confirmed switch; R3-AC-2 still
        // renders the server's error rather than a false empty list.
        write(read().copy(error = detail))
        return true
    }

    fun finishRead(ticket: ScheduleReadTicket, currentScope: ScheduleScopeKey?): Boolean {
        if (!ownsRead(ticket, currentScope)) return false
        activeRead = null
        write(read().copy(loading = false))
        return true
    }

    fun canEdit(host: ScheduleHost, currentScope: ScheduleScopeKey?, day: String, structure: Long): Boolean {
        val s = read()
        return mounted(host, currentScope) && !s.loading && day.isNotEmpty() &&
            s.day == day && s.structure == structure
    }

    /** Use current rows, not a captured stale row. Structure prevents a delayed
     * UI callback from editing a different index after delete/add/server replace. */
    fun edit(host: ScheduleHost, currentScope: ScheduleScopeKey?, day: String, structure: Long,
             structural: Boolean, transform: (List<SchedItem>) -> List<SchedItem>): Boolean {
        if (!canEdit(host, currentScope, day, structure)) return false
        val s = read()
        val items = transform(s.items).toList()
        if (!structural && items.size != s.items.size) return false
        if (items == s.items) return true
        write(s.copy(items = items, revision = s.revision + 1,
            structure = if (structural) s.structure + 1 else s.structure))
        return true
    }

    fun beginSave(host: ScheduleHost, currentScope: ScheduleScopeKey?, day: String,
                  structure: Long): ScheduleSaveTicket? {
        val s = read()
        if (!mounted(host, currentScope) || s.loading || s.saving || s.day.isEmpty() || !s.dirty ||
            s.day != day || s.structure != structure) return null
        // Capture day AND payload at click, filtering blank new rows as before.
        val payload = s.items.filter { it.text.isNotBlank() }
        val ticket = ScheduleSaveTicket(host, s.day, s.revision, payload)
        activeSave = ticket
        write(s.copy(saving = true))
        return ticket
    }

    fun saveCurrent(ticket: ScheduleSaveTicket, currentScope: ScheduleScopeKey?): Boolean =
        activeSave === ticket && mounted(ticket.host, currentScope) && read().day == ticket.day

    fun applySave(ticket: ScheduleSaveTicket, currentScope: ScheduleScopeKey?,
                  data: ScheduleSaveData): ScheduleSaveApplied? {
        if (!saveCurrent(ticket, currentScope)) return null
        val s = read()
        if (data.day.isNotEmpty() && data.day != ticket.day) {
            write(s.copy(error = "日程保存响应日期不符，请核对后再保存。"))
            return null
        }
        val replace = s.revision == ticket.revision
        val serverItems = data.items.toList()
        val items = if (replace) serverItems else s.items
        val has = (if (data.count > 0) data.count else serverItems.size) > 0
        val days = if (has) (s.days + ticket.day).distinct().sorted() else s.days.filter { it != ticket.day }
        // The successful server payload alone becomes pristine. Later local edits
        // remain visible and dirty; no success flash claims those edits were saved.
        val pristine = snapshotOf(serverItems)
        write(s.copy(items = items, pristine = pristine, days = days, error = "",
            savedTick = if (snapshotOf(items) == pristine) s.savedTick + 1 else s.savedTick,
            revision = if (replace) s.revision + 1 else s.revision,
            structure = if (replace) s.structure + 1 else s.structure))
        return ScheduleSaveApplied(replace)
    }

    fun failSave(ticket: ScheduleSaveTicket, currentScope: ScheduleScopeKey?, detail: String): Boolean {
        if (!saveCurrent(ticket, currentScope)) return false
        write(read().copy(error = detail))
        return true
    }

    fun finishSave(ticket: ScheduleSaveTicket, currentScope: ScheduleScopeKey?): Boolean {
        if (!saveCurrent(ticket, currentScope)) return false
        activeSave = null
        write(read().copy(saving = false))
        return true
    }
}
