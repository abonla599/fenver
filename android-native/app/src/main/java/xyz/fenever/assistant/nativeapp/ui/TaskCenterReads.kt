package xyz.fenever.assistant.nativeapp.ui

import xyz.fenever.assistant.core.TaskCenter

/** The exact list location read by one refresh. Writes intentionally use their
 * own task-specific transport and are not replayed by this read-only repository. */
internal data class TaskReadQuery(
    val status: String,
    val offset: Int,
    val selected: String,
    val refresh: Int,
    val activitySort: String = "",
)

internal class TaskReadTicket(val query: TaskReadQuery)

/** Keep the existing Java parser (including old-server pagination and owner
 * filtering) as the one authority for task-list/detail wire data. */
internal class TaskCenterReadRepository(
    private val owner: String,
    private val pageRaw: suspend (Int, String) -> String,
    private val detailRaw: suspend (String) -> String,
    private val activityPageRaw: (suspend (Int, String, String) -> String)? = null,
) {
    suspend fun page(query: TaskReadQuery, current: () -> Boolean): TaskCenter.Page? {
        if (!current()) return null
        val sortedPage = activityPageRaw
        val raw = if (sortedPage != null && query.activitySort.isNotEmpty())
            sortedPage(query.offset, query.status, query.activitySort)
        else pageRaw(query.offset, query.status)
        if (!current()) return null
        return TaskCenter.page(raw, owner, query.status, query.offset, query.activitySort)
    }

    suspend fun detail(id: String, current: () -> Boolean): TaskCenter.Detail? {
        if (!current()) return null
        val raw = detailRaw(id)
        if (!current()) return null
        return TaskCenter.detail(raw, owner, id)
    }
}

/** Only one mounted content host and one read cycle may publish. Compose
 * cancellation remains important, but a delayed non-cooperative callback can
 * never re-enter an invalidated cycle. Main-dispatcher owned, no credentials
 * retained. The caller also checks the current server/account at each boundary;
 * the underlying GET transport is migrated separately from this view policy. */
internal class TaskCenterReadCycle {
    private var mounted = true
    private var active: TaskReadTicket? = null

    fun isMounted(): Boolean = mounted

    fun begin(query: TaskReadQuery): TaskReadTicket? {
        if (!mounted) return null
        return TaskReadTicket(query).also { active = it }
    }

    fun current(ticket: TaskReadTicket, query: TaskReadQuery?, identityCurrent: () -> Boolean): Boolean =
        mounted && active === ticket && ticket.query == query && identityCurrent()

    fun invalidate() { active = null }

    fun dispose() {
        mounted = false
        invalidate()
    }
}

/** These decisions were in the task-center polling loop. Retain the prior
 * selection if a waiting task pushes a selected task out of an unfiltered
 * page, and retain polling for active tasks hidden by a legacy server filter. */
internal object TaskCenterReadPolicy {
    fun previousOffset(rows: TaskCenter.Page, offset: Int): Int? =
        if (rows.rows.isEmpty() && offset > 0) (offset - TaskCenter.PAGE_SIZE).coerceAtLeast(0)
        else null

    fun selectedId(rows: TaskCenter.Page, query: TaskReadQuery, previousDetailId: String): String {
        val preferred = query.selected.ifEmpty { previousDetailId }
        return if (preferred.isNotEmpty() && query.status.isEmpty() && rows.total > rows.rows.size)
            preferred else rows.selected(preferred)
    }

    /** Null means stop polling; the refresh button still starts a new cycle. */
    fun refreshInterval(rows: TaskCenter.Page, detail: TaskCenter.Detail?): Long? = when {
        detail?.row?.running == true -> 3000L
        rows.refreshMs != 0L -> rows.refreshMs
        detail?.row?.waiting == true -> 10000L
        detail?.publicationPending == true -> 10000L
        else -> null
    }
}
