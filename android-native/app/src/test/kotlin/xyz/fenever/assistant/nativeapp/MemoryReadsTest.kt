package xyz.fenever.assistant.nativeapp

import java.util.concurrent.CancellationException
import kotlin.coroutines.Continuation
import kotlin.coroutines.EmptyCoroutineContext
import kotlin.coroutines.resume
import kotlin.coroutines.startCoroutine
import kotlin.coroutines.suspendCoroutine
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.MemoryReadCycle
import xyz.fenever.assistant.nativeapp.ui.MemoryReadRepository
import xyz.fenever.assistant.nativeapp.ui.MemoryScopeKey
import xyz.fenever.assistant.nativeapp.ui.ScopedMemoryCache
import xyz.fenever.assistant.nativeapp.ui.memoryCountLabel

class MemoryReadsTest {
    private val a = MemoryScopeKey("a", "https://one.invalid", 1)
    private val aNew = a.copy(generation = 3)
    private val b = a.copy(owner = "b", generation = 2)
    private val aOtherServer = a.copy(server = "https://two.invalid", generation = 2)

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

    @Test fun immutableReadDispatchesOriginalQueryWithExistingLimits() {
        val calls = mutableListOf<String>()
        val repository = MemoryReadRepository({ scope, limit ->
            assertEquals(a, scope)
            calls += "list:$limit"
            "list"
        }, { scope, query, limit ->
            assertEquals(a, scope)
            calls += "search:$query:$limit"
            "search"
        })
        val cycle = MemoryReadCycle(a)
        val list = cycle.begin("", a)!!
        assertEquals("list", Run { repository.read(list) { cycle.current(list, a) } }.value())
        val query = cycle.begin("检索原文", a)!!
        assertEquals("search", Run { repository.read(query) { cycle.current(query, a) } }.value())
        assertEquals(listOf("list:50", "search:检索原文:20"), calls)
    }

    @Test fun delayedSearchCannotBecomeListAfterQueryChangesEvenBackToSameText() {
        val cycle = MemoryReadCycle(a)
        lateinit var delayed: Continuation<String>
        var searchCalls = 0
        val repository = MemoryReadRepository({ _, _ -> "all" }, { scope, query, limit ->
            assertEquals(a, scope)
            assertEquals("selected", query)
            assertEquals(20, limit)
            searchCalls++
            suspendCoroutine { delayed = it }
        })
        val first = cycle.begin("selected", a)!!
        val late = Run { repository.read(first) { cycle.current(first, a) } }
        assertFalse(late.finished())
        val list = cycle.begin("", a)!!
        assertEquals("all", Run { repository.read(list) { cycle.current(list, a) } }.value())
        val newer = cycle.begin("selected", a)!!
        delayed.resume("old-search")
        assertNull(late.value())
        assertFalse(cycle.current(first, a))
        assertTrue(cycle.current(newer, a))
        assertEquals(1, searchCalls)
    }

    @Test fun scopeMismatchAndDisposalRejectDelayedResultAndPreflightDispatch() {
        val cycle = MemoryReadCycle(a)
        var currentScope: MemoryScopeKey? = a
        lateinit var delayed: Continuation<String>
        var calls = 0
        val repository = MemoryReadRepository({ _, _ ->
            calls++
            suspendCoroutine { delayed = it }
        }, { _, _, _ -> error("unexpected search") })
        val read = cycle.begin("", a)!!
        val active = { cycle.current(read, currentScope) }
        val late = Run { repository.read(read, active) }
        currentScope = aNew // same owner/server, new authenticated generation
        delayed.resume("stale")
        assertNull(late.value())
        assertNull(Run { repository.read(read, active) }.value())
        assertEquals(1, calls)
        assertFalse(cycle.mounted(aOtherServer))
        assertFalse(cycle.mounted(null))
        assertNull(cycle.begin("x", b))
        cycle.dispose()
        assertNull(cycle.begin("", a))
        assertFalse(cycle.current(read, a))
    }

    @Test fun cancellationIsNotSwallowedOrReplayed() {
        var calls = 0
        val cycle = MemoryReadCycle(a)
        val ticket = cycle.begin("", a)!!
        val repository = MemoryReadRepository<String>({ _, _ ->
            calls++
            throw CancellationException("cancel")
        }, { _, _, _ -> error("unexpected search") })
        assertThrows(CancellationException::class.java) {
            Run { repository.read(ticket) { true } }.value()
        }
        assertEquals(1, calls)
    }

    @Test fun countOnlyDoesNotMarkLoadedAndSuccessfulEmptyListStaysWarm() {
        val cache = ScopedMemoryCache<String>()
        val cycle = MemoryReadCycle(a)
        cache.adopt(a)
        val count = cache.beginCount(cycle.begin("", a)!!)!!
        assertTrue(cache.publishCount(count, memoryCountLabel(0), a))
        assertFalse(cache.snapshot(a).loaded)
        assertEquals("0 条", cache.snapshot(a).count)
        val list = cache.beginList(cycle.begin("", a)!!)!!
        assertEquals("0 条", cache.publishList(list, emptyList(), a)!!.count)
        assertTrue(cache.snapshot(a).loaded)
        assertTrue(cache.snapshot(a).items.isEmpty())
        cache.adopt(a) // same scope re-entry keeps loaded-empty information
        assertTrue(cache.snapshot(a).loaded)
        assertEquals("50+ 条", memoryCountLabel(50))
        assertEquals("50+ 条", memoryCountLabel(80))
        assertEquals("49 条", memoryCountLabel(49))
    }

    @Test fun searchTicketsNeverSeedEitherCacheLane() {
        val cache = ScopedMemoryCache<String>()
        val cycle = MemoryReadCycle(a)
        cache.adopt(a)
        val list = cache.beginList(cycle.begin("", a)!!)!!
        cache.publishList(list, listOf("warm-list"), a)
        val search = cycle.begin("only matches", a)!!
        assertNull(cache.beginList(search))
        assertNull(cache.beginCount(search))
        assertEquals(listOf("warm-list"), cache.snapshot(a).items)
        assertEquals("1 条", cache.snapshot(a).count)
    }

    @Test fun cacheRejectsOldGenerationOriginAndWrongOwnerEvenBeforeAdoption() {
        for (other in listOf(b, aOtherServer, aNew)) {
            val cache = ScopedMemoryCache<String>()
            val cycle = MemoryReadCycle(a)
            cache.adopt(a)
            val first = cache.beginList(cycle.begin("", a)!!)!!
            cache.publishList(first, listOf("private-old"), a)
            val delayed = cache.beginList(cycle.begin("", a)!!)!!
            assertFalse(cache.snapshot(other).loaded)
            assertTrue(cache.snapshot(other).items.isEmpty())
            assertNull(cache.publishList(delayed, listOf("late"), other))
            cache.adopt(other)
            assertNull(cache.publishList(delayed, listOf("late"), other))
            assertFalse(cache.snapshot(other).loaded)
            assertTrue(cache.snapshot(a).items.isEmpty())
            val next = cache.beginList(MemoryReadCycle(other).begin("", other)!!)!!
            cache.publishList(next, listOf("current"), other)
            assertEquals(listOf("current"), cache.snapshot(other).items)
        }
    }

    @Test fun loggedOutClearsWarmCacheAndCannotIssueReadTicket() {
        val cache = ScopedMemoryCache<String>()
        val cycle = MemoryReadCycle(a)
        cache.adopt(a)
        val list = cache.beginList(cycle.begin("", a)!!)!!
        cache.publishList(list, listOf("old"), a)
        val delayedCount = cache.beginCount(cycle.begin("", a)!!)!!
        cache.adopt(null)
        assertFalse(cache.publishCount(delayedCount, "1 条", null))
        assertFalse(cache.snapshot(null).loaded)
        assertNull(MemoryReadCycle(null).begin("", null))
        cache.adopt(aNew)
        assertFalse(cache.snapshot(aNew).loaded)
        assertTrue(cache.snapshot(aNew).items.isEmpty())
    }

    @Test fun lateCountOnlyCannotOverwriteAListRefreshThatStartedLater() {
        val cache = ScopedMemoryCache<String>()
        val cycle = MemoryReadCycle(a)
        cache.adopt(a)
        val oldCount = cache.beginCount(cycle.begin("", a)!!)!!
        val newerList = cache.beginList(cycle.begin("", a)!!)!!
        assertEquals("2 条", cache.publishList(newerList, listOf("one", "two"), a)!!.count)
        assertFalse(cache.publishCount(oldCount, "50+ 条", a))
        assertEquals("2 条", cache.snapshot(a).count)
    }

    @Test fun newerCountPrefetchDoesNotDiscardOlderCompletedListButKeepsItsOwnCount() {
        val cache = ScopedMemoryCache<String>()
        val cycle = MemoryReadCycle(a)
        cache.adopt(a)
        val olderList = cache.beginList(cycle.begin("", a)!!)!!
        val newerCount = cache.beginCount(cycle.begin("", a)!!)!!
        assertTrue(cache.publishCount(newerCount, "50+ 条", a))
        assertNull(cache.publishList(olderList, listOf("now-visible"), a)!!.count)
        assertTrue(cache.snapshot(a).loaded)
        assertEquals(listOf("now-visible"), cache.snapshot(a).items)
        assertEquals("50+ 条", cache.snapshot(a).count)
        // Tickets are one-use; late duplicate publication must fail.
        assertNull(cache.publishList(olderList, listOf("duplicate"), a))
    }

    @Test fun newerListWinsAndFailedRefreshLeavesLastSuccessfulSnapshot() {
        val cache = ScopedMemoryCache<String>()
        val cycle = MemoryReadCycle(a)
        cache.adopt(a)
        val old = cache.beginList(cycle.begin("", a)!!)!!
        val newer = cache.beginList(cycle.begin("", a)!!)!!
        val mutableItems = mutableListOf("new")
        assertNotNull(cache.publishList(newer, mutableItems, a))
        mutableItems += "should not affect cache"
        assertNull(cache.publishList(old, listOf("stale"), a))
        val failing = cycle.begin("", a)!!
        cache.beginList(failing)
        val repository = MemoryReadRepository<String>({ _, _ -> error("fake offline") },
            { _, _, _ -> error("unexpected search") })
        assertThrows(IllegalStateException::class.java) {
            Run { repository.read(failing) { cycle.current(failing, a) } }.value()
        }
        assertEquals(listOf("new"), cache.snapshot(a).items)
        assertTrue(cache.snapshot(a).loaded)
        assertEquals("1 条", cache.snapshot(a).count)
    }

    @Test fun acknowledgedOrUncertainMutationRetiresWarmSnapshotAndBothReadLanes() {
        val cache = ScopedMemoryCache<String>()
        val cycle = MemoryReadCycle(a)
        cache.adopt(a)
        val warm = cache.beginList(cycle.begin("", a)!!)!!
        cache.publishList(warm, listOf("selected", "keep"), a)
        val old = cycle.begin("", a)!!
        val oldList = cache.beginList(old)!!
        val oldCount = cache.beginCount(old)!!
        cycle.invalidate()
        assertTrue(cache.invalidate(a))
        assertFalse(cycle.current(old, a))
        assertFalse(cache.snapshot(a).loaded)
        assertTrue(cache.snapshot(a).items.isEmpty())
        assertNull(cache.publishList(oldList, listOf("selected"), a))
        assertFalse(cache.publishCount(oldCount, "2 条", a))
        // A late old-scope mutation must not invalidate the new owner's cache.
        cache.adopt(b)
        val current = cache.beginList(MemoryReadCycle(b).begin("", b)!!)!!
        cache.publishList(current, listOf("other"), b)
        assertFalse(cache.invalidate(a))
        assertEquals(listOf("other"), cache.snapshot(b).items)
    }

}
