package xyz.fenever.assistant.nativeapp

import java.util.concurrent.CancellationException
import kotlin.coroutines.Continuation
import kotlin.coroutines.EmptyCoroutineContext
import kotlin.coroutines.resume
import kotlin.coroutines.startCoroutine
import kotlin.coroutines.suspendCoroutine
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.core.TaskCenter
import xyz.fenever.assistant.nativeapp.ui.TaskCenterReadCycle
import xyz.fenever.assistant.nativeapp.ui.TaskCenterReadPolicy
import xyz.fenever.assistant.nativeapp.ui.TaskCenterReadRepository
import xyz.fenever.assistant.nativeapp.ui.TaskReadQuery

class TaskCenterReadsTest {
    private fun row(id: String, status: String = "completed", owner: String = "u") =
        """{"task_id":"$id","user_id":"$owner","status":"$status"}"""

    private fun page(vararg rows: String) = """{"tasks":[${rows.joinToString(",")}]}"""

    private fun modern(total: Int, vararg rows: String) =
        """{"tasks":[${rows.joinToString(",")}],"total":$total,"waiting_total":0}"""

    private class Run<T>(block: suspend () -> T) {
        private var result: Result<T>? = null

        init {
            block.startCoroutine(object : Continuation<T> {
                override val context = EmptyCoroutineContext
                override fun resumeWith(result: Result<T>) { this@Run.result = result }
            })
        }

        fun finished() = result != null
        fun value(): T = requireNotNull(result).getOrThrow()
    }

    private val query = TaskReadQuery("", 0, "", 0)

    @Test fun repositoryPassesRequestedOffsetFilterAndKeepsLegacyOwnerPagination() {
        val legacy = page(row("wait", "waiting_user"), row("private", owner = "other"),
            *Array(25) { row("done-$it") }, row("active", "running"))
        val calls = mutableListOf<Pair<Int, String>>()
        val repo = TaskCenterReadRepository("u", { offset, filter ->
            calls += offset to filter
            legacy
        }, { error("unexpected detail") })
        val result = Run { repo.page(TaskReadQuery("completed", 20, "", 1)) { true } }.value()!!
        assertEquals(listOf(20 to "completed"), calls)
        assertEquals(25, result.total)
        assertEquals((20..24).map { "done-$it" }, result.rows.map { it.id })
        assertEquals(1, result.waiting)
        assertEquals(3000L, TaskCenterReadPolicy.refreshInterval(result, null))
    }

    @Test fun activitySortIsBoundToReadQueryAndServerRoundTrip() {
        val requests = mutableListOf<Triple<Int, String, String>>()
        val repo = TaskCenterReadRepository("u", { _, _ -> error("legacy path") },
            { error("unexpected detail") },
            { offset, filter, sort ->
                requests += Triple(offset, filter, sort)
                """{"tasks":[${row("done")},${row("wait", "waiting_user")}],"total":2,"waiting_total":1,"activity_sort":"updated"}"""
            })
        val selected = query.copy(activitySort = "updated")
        val result = Run { repo.page(selected) { true } }.value()!!
        assertEquals(listOf(Triple(0, "", "updated")), requests)
        assertTrue(result.activitySortApplied)
        assertEquals(listOf("done", "wait"), result.rows.map { it.id })
        val cycle = TaskCenterReadCycle()
        val ticket = cycle.begin(selected)!!
        assertFalse(cycle.current(ticket, selected.copy(activitySort = "status")) { true })
    }

    @Test fun modernServerPageRemainsAuthoritativeAndOwnerRowsStayFiltered() {
        val repo = TaskCenterReadRepository("u", { _, _ ->
            modern(43, row("wait", "waiting_user"), row("private", owner = "other"))
        }, { error("unexpected detail") })
        val result = Run { repo.page(TaskReadQuery("completed", 20, "", 1)) { true } }.value()!!
        assertEquals(listOf("wait"), result.rows.map { it.id })
        assertEquals(43, result.total)
    }

    @Test fun selectionKeepsUnfilteredExplicitOrPriorDetailWhenOffPage() {
        val rows = TaskCenter.page(modern(43, row("new", "waiting_user")), "u")
        assertEquals("off-page", TaskCenterReadPolicy.selectedId(rows,
            query.copy(selected = "off-page"), "prior"))
        assertEquals("prior", TaskCenterReadPolicy.selectedId(rows, query, "prior"))
        assertEquals("new", TaskCenterReadPolicy.selectedId(rows,
            query.copy(status = "completed", selected = "off-page"), "prior"))
        val exactlyOne = TaskCenter.page(modern(1, row("new")), "u")
        assertEquals("new", TaskCenterReadPolicy.selectedId(exactlyOne, query, "prior"))
    }

    @Test fun offsetFallsBackOnlyIfEmptyAndNeverBelowZero() {
        val none = TaskCenter.page(page(), "u")
        assertEquals(null, TaskCenterReadPolicy.previousOffset(none, 0))
        assertEquals(20, TaskCenterReadPolicy.previousOffset(none, 40))
        assertEquals(0, TaskCenterReadPolicy.previousOffset(none, 8))
        assertNull(TaskCenterReadPolicy.previousOffset(TaskCenter.page(page(row("one")), "u"), 20))
    }

    @Test fun refreshPrioritizesSelectedRunningThenListThenSelectedWaiting() {
        val done = TaskCenter.page(page(row("done")), "u")
        val waiting = TaskCenter.page(page(row("wait", "waiting_user")), "u")
        val running = TaskCenter.detail(row("active", "running"), "u", "active")
        val selectedWaiting = TaskCenter.detail(row("another", "waiting_user"), "u", "another")
        assertNull(TaskCenterReadPolicy.refreshInterval(done, null))
        assertEquals(3000L, TaskCenterReadPolicy.refreshInterval(waiting, running))
        assertEquals(10000L, TaskCenterReadPolicy.refreshInterval(waiting, null))
        assertEquals(10000L, TaskCenterReadPolicy.refreshInterval(done, selectedWaiting))
    }

    @Test fun selectedCompletedPendingChatReceiptKeepsOnlyReadRefreshUntilDelivered() {
        val done = TaskCenter.page(page(row("done")), "u")
        fun delivery(status: String, ref: String = "null") = TaskCenter.detail(
            """{"task_id":"done","user_id":"u","status":"completed","background":true,
                "final_answer":"synthetic result","steering":{"session_id":"11111111-1111-4111-8111-111111111111"},
                "result_publication":{"status":"$status","message_ref":$ref}}""", "u", "done")
        assertEquals(10000L, TaskCenterReadPolicy.refreshInterval(done, delivery("pending")))
        assertNull(TaskCenterReadPolicy.refreshInterval(done, delivery("published", "\"22222222-2222-5222-8222-222222222222\"")))
        assertNull(TaskCenterReadPolicy.refreshInterval(done, delivery("conflict")))
        assertNull(TaskCenterReadPolicy.refreshInterval(done, delivery("future")))
        assertNull(TaskCenterReadPolicy.refreshInterval(done, null))
    }

    @Test fun liveRepositoryCannotReadWrongOwnerOrWrongDetailId() {
        var serverResponse = row("private", owner = "other")
        val calls = mutableListOf<String>()
        val repo = TaskCenterReadRepository("u", { _, _ -> error("unexpected page") }, { id ->
            calls += id
            serverResponse
        })
        assertThrows(IllegalArgumentException::class.java) {
            Run { repo.detail("private") { true } }.value()
        }
        serverResponse = row("not-requested")
        assertThrows(IllegalArgumentException::class.java) {
            Run { repo.detail("wanted") { true } }.value()
        }
        serverResponse = row("wanted")
        assertEquals("wanted", Run { repo.detail("wanted") { true } }.value()!!.row.id)
        assertEquals(listOf("private", "wanted", "wanted"), calls)
    }

    @Test fun changedQueryBlocksDelayedOldPageBeforeNextEffectBegins() {
        val cycle = TaskCenterReadCycle()
        val ticket = cycle.begin(query)!!
        var activeQuery: TaskReadQuery? = query
        lateinit var delayed: Continuation<String>
        val repo = TaskCenterReadRepository("u", { _, _ ->
            suspendCoroutine { delayed = it }
        }, { error("unexpected detail") })
        val result = Run { repo.page(ticket.query) { cycle.current(ticket, activeQuery) { true } } }
        assertFalse(result.finished())
        activeQuery = query.copy(status = "running", refresh = 1)
        // A stale malformed reply must not even be parsed.
        delayed.resume("malformed")
        assertNull(result.value())
        assertFalse(cycle.current(ticket, activeQuery) { true })
    }

    @Test fun newCycleAndDisposalRejectOldCallbackEvenWithIdenticalQueryAndIdentity() {
        val cycle = TaskCenterReadCycle()
        val old = cycle.begin(query)!!
        val newer = cycle.begin(query)!!
        assertFalse(cycle.current(old, query) { true })
        assertTrue(cycle.current(newer, query) { true })
        cycle.invalidate() // foreground transition invalidates before recomposition.
        assertTrue(cycle.isMounted())
        assertFalse(cycle.current(newer, query) { true })
        val returned = cycle.begin(query)!!
        assertTrue(cycle.current(returned, query) { true })
        cycle.dispose()
        assertFalse(cycle.isMounted())
        assertNull(cycle.begin(query))
        assertFalse(cycle.current(returned, query) { true })
    }

    @Test fun identityMismatchSuppressesDelayedDetailAndStalePreflightDoesNotDispatch() {
        val cycle = TaskCenterReadCycle()
        val ticket = cycle.begin(query)!!
        var ownerCurrent = true
        lateinit var delayed: Continuation<String>
        var detailCalls = 0
        var pageCalls = 0
        val repo = TaskCenterReadRepository("u", { _, _ ->
            pageCalls++
            page()
        }, { _ ->
            detailCalls++
            suspendCoroutine { delayed = it }
        })
        val active = { cycle.current(ticket, query) { ownerCurrent } }
        val result = Run { repo.detail("wanted", active) }
        ownerCurrent = false
        delayed.resume(row("wanted"))
        assertNull(result.value())
        assertNull(Run { repo.page(query, active) }.value())
        assertNull(Run { repo.detail("wanted", active) }.value())
        assertEquals(0, pageCalls)
        assertEquals(1, detailCalls)
    }

    @Test fun cancellationAndRealErrorsAreNotTurnedIntoSuccessOrReplayed() {
        var calls = 0
        val repo = TaskCenterReadRepository("u", { _, _ ->
            calls++
            throw CancellationException("cancel")
        }, { error("read failed") })
        assertThrows(CancellationException::class.java) { Run { repo.page(query) { true } }.value() }
        assertEquals(1, calls)
        assertThrows(IllegalStateException::class.java) { Run { repo.detail("a") { true } }.value() }
    }
}
