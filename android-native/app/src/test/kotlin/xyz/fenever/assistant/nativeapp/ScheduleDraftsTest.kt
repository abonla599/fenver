package xyz.fenever.assistant.nativeapp

import java.util.concurrent.CancellationException
import kotlin.coroutines.Continuation
import kotlin.coroutines.EmptyCoroutineContext
import kotlin.coroutines.resume
import kotlin.coroutines.startCoroutine
import kotlin.coroutines.suspendCoroutine
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.*

class ScheduleDraftsTest {
    private val a = ScheduleScopeKey("owner", "https://one.invalid", 1)
    private val aNew = a.copy(generation = 3)
    private val aOtherServer = a.copy(server = "https://two.invalid", generation = 2)
    private val b = a.copy(owner = "other", generation = 2)
    private val today = "2026-12-22"
    private val tomorrow = "2026-12-23"
    private val old = SchedItem("old", "09:15", false)
    private val typed = SchedItem("draft", "10:30", true)
    private val newer = SchedItem("new edit", "11:00", false)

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

    private class Harness(val scope: ScheduleScopeKey) {
        var state = ScheduleDraftSnapshot()
        val draft = ScheduleDraftController(scope, { state }, { state = it })
        var host = ScheduleHost(scope)
        init { draft.mount(host) }
        fun reopen() {
            draft.unmount(host)
            host = ScheduleHost(scope)
            draft.mount(host)
        }
        fun navigate(target: String?): ScheduleNavigation = draft.navigate(host, scope, target)
        fun load(target: String?, day: String, items: List<SchedItem>, days: List<String> = listOf(day)) {
            val t = (navigate(target) as ScheduleNavigation.Read).ticket
            assertTrue(draft.applyRead(t, scope, ScheduleReadData(day, items, days)))
            assertTrue(draft.finishRead(t, scope))
        }
        fun edit(items: List<SchedItem>, structural: Boolean = items.size != state.items.size) {
            assertTrue(draft.edit(host, scope, state.day, state.structure, structural) { items })
        }
        fun save() = draft.beginSave(host, scope, state.day, state.structure)!!
    }

    @Test fun retainedSlotKeepsOnlySameScopeDraftAndNoOldOriginGenerationCanReadIt() {
        val slot = ScheduleScopeSlot { Harness(it) }
        val first = slot.adopt(a)!!
        first.load(null, today, listOf(old))
        first.edit(listOf(typed))
        first.reopen()
        assertSame(first, slot.adopt(a))
        assertTrue(slot.peek(a)!!.state.dirty)
        assertEquals(listOf(typed), slot.peek(a)!!.state.items)
        for (scope in listOf(b, aOtherServer, aNew)) {
            assertNull(slot.peek(scope))
            val other = slot.adopt(scope)!!
            assertFalse(other.state.dirty)
            assertEquals("", other.state.day)
            assertTrue(other.state.items.isEmpty())
            assertNull(slot.peek(a))
        }
        assertNull(slot.adopt(null))
        assertNull(slot.peek(aNew))
    }

    @Test fun readUsesCapturedTargetNeverWritesAndTodayComesOnlyFromUntargetedGet() {
        val h = Harness(a)
        val calls = mutableListOf<String?>()
        val repository = ScheduleDraftRepository({ day ->
            calls += day
            ScheduleReadData(day ?: today, listOf(old), listOf(today, tomorrow))
        }, { _, _ -> error("read must not PUT") })
        for ((target, expectedDay) in listOf(null to today, tomorrow to tomorrow)) {
            val t = (h.navigate(target) as ScheduleNavigation.Read).ticket
            val result = Run { repository.read(t) { h.draft.readCurrent(t, a) } }.value()!!
            assertTrue(h.draft.applyRead(t, a, result))
            assertTrue(h.draft.finishRead(t, a))
            assertEquals(expectedDay, h.state.day)
            assertEquals(today, h.state.today)
            assertFalse(h.state.dirty)
        }
        assertEquals(listOf(null, tomorrow), calls)
        assertEquals("2 天有安排", h.state.label)
    }

    @Test fun dirtySameDayAndReopenDoNotFetchOrDiscard() {
        val h = Harness(a)
        h.load(null, today, listOf(old))
        h.edit(listOf(typed))
        assertTrue(h.state.dirty)
        assertEquals(ScheduleNavigation.Keep, h.navigate(null))
        assertEquals(ScheduleNavigation.Keep, h.navigate(today))
        h.reopen()
        assertEquals(ScheduleNavigation.Keep, h.navigate(null))
        assertEquals(listOf(typed), h.state.items)
    }

    @Test fun confirmedSwitchBindsRevisionAndOnlySuccessDiscardsOldDraft() {
        val h = Harness(a)
        h.load(null, today, listOf(old))
        h.edit(listOf(typed))
        val earlier = (h.navigate(tomorrow) as ScheduleNavigation.Confirm).ticket
        h.edit(listOf(newer)) // later edit invalidates the old confirmation
        val confirm = h.draft.confirm(h.host, a, earlier) as ScheduleNavigation.Confirm
        assertEquals(today, h.state.day)
        assertEquals(listOf(newer), h.state.items)
        val read = (h.draft.confirm(h.host, a, confirm.ticket) as ScheduleNavigation.Read).ticket
        assertTrue(h.state.loading)
        val previous = h.state
        assertTrue(h.draft.failRead(read, a, "server 400 detail"))
        assertTrue(h.draft.finishRead(read, a))
        assertEquals(previous.items, h.state.items)
        assertEquals(today, h.state.day)
        assertTrue(h.state.dirty)
        assertEquals("server 400 detail", h.state.error)
        assertEquals(ScheduleNavigation.Keep, h.navigate(today))
        assertEquals("", h.state.error)
        val again = (h.navigate(tomorrow) as ScheduleNavigation.Confirm).ticket
        val successful = (h.draft.confirm(h.host, a, again) as ScheduleNavigation.Read).ticket
        assertTrue(h.draft.applyRead(successful, a, ScheduleReadData(tomorrow, listOf(old), listOf(tomorrow))))
        assertTrue(h.draft.finishRead(successful, a))
        assertEquals(today, h.state.today)
        assertEquals(tomorrow, h.state.day)
        assertFalse(h.state.dirty)
    }

    @Test fun staleReadHostAndScopeCannotPublishDelayedReplyOrClearNewLoading() {
        val h = Harness(a)
        h.load(null, today, listOf(old))
        val t = (h.navigate(tomorrow) as ScheduleNavigation.Read).ticket
        lateinit var delayed: Continuation<ScheduleReadData>
        val repository = ScheduleDraftRepository({ suspendCoroutine { delayed = it } }, { _, _ ->
            error("unexpected put")
        })
        var currentScope: ScheduleScopeKey? = a
        val result = Run { repository.read(t) { h.draft.readCurrent(t, currentScope) } }
        assertFalse(result.finished())
        currentScope = aNew
        h.reopen()
        val newRead = (h.navigate(today) as ScheduleNavigation.Read).ticket
        delayed.resume(ScheduleReadData(tomorrow, listOf(typed), listOf(tomorrow)))
        assertNull(result.value())
        assertFalse(h.draft.applyRead(t, a, ScheduleReadData(tomorrow, listOf(typed), listOf(tomorrow))))
        assertFalse(h.draft.finishRead(t, a))
        assertTrue(h.state.loading)
        assertTrue(h.draft.finishRead(newRead, a))
        assertEquals(listOf(old), h.state.items)
    }

    @Test fun wrongDayReplyDoesNotChangeAnchorOrDraft() {
        val h = Harness(a)
        h.load(null, today, listOf(old))
        val t = (h.navigate(tomorrow) as ScheduleNavigation.Read).ticket
        assertFalse(h.draft.applyRead(t, a, ScheduleReadData("2026-12-24", listOf(newer), emptyList())))
        assertTrue(h.draft.finishRead(t, a))
        assertEquals(today, h.state.today)
        assertEquals(today, h.state.day)
        assertEquals(listOf(old), h.state.items)
        assertTrue(h.state.error.isNotEmpty())
    }

    @Test fun saveCapturesDayAndNonblankPayloadAtClickOnlyAndAppliesNormalizedResponse() {
        val h = Harness(a)
        h.load(null, today, listOf(old), listOf(today, tomorrow))
        h.edit(listOf(typed, SchedItem(" ", "", false)))
        val t = h.save()
        assertEquals(today, t.day)
        assertEquals(listOf(typed), t.payload)
        assertNull(h.draft.beginSave(h.host, a, h.state.day, h.state.structure)) // duplicate tap
        assertEquals(ScheduleNavigation.Keep, h.navigate(tomorrow))
        val calls = mutableListOf<Pair<String, List<SchedItem>>>()
        val normalized = SchedItem("server normalized", "10:30", true)
        val repository = ScheduleDraftRepository({ error("save must not GET") }, { day, rows ->
            calls += day to rows
            ScheduleSaveData("", listOf(normalized), 1) // existing empty day reply compatibility
        })
        val response = Run { repository.save(t) { h.draft.saveCurrent(t, a) } }.value()!!
        assertTrue(h.draft.applySave(t, a, response)!!.replacedDraft)
        assertTrue(h.draft.finishSave(t, a))
        assertEquals(listOf(today to listOf(typed)), calls)
        assertEquals(listOf(normalized), h.state.items)
        assertEquals(snapshotOf(listOf(normalized)), h.state.pristine)
        assertEquals(listOf(today, tomorrow), h.state.days)
        assertFalse(h.state.dirty)
        assertEquals(1, h.state.savedTick)
    }

    @Test fun laterEditWhileSaveSuspendsIsNotOverwrittenAndRemainsDirtyAgainstServerResult() {
        val h = Harness(a)
        h.load(null, today, listOf(old))
        h.edit(listOf(typed))
        val t = h.save()
        lateinit var delayed: Continuation<ScheduleSaveData>
        val repository = ScheduleDraftRepository({ error("unexpected get") }, { day, items ->
            assertEquals(today, day)
            assertEquals(listOf(typed), items)
            suspendCoroutine { delayed = it }
        })
        val result = Run { repository.save(t) { h.draft.saveCurrent(t, a) } }
        h.edit(listOf(newer))
        delayed.resume(ScheduleSaveData(today, listOf(typed), 1))
        assertFalse(h.draft.applySave(t, a, result.value()!!)!!.replacedDraft)
        assertTrue(h.draft.finishSave(t, a))
        assertEquals(listOf(newer), h.state.items)
        assertEquals(snapshotOf(listOf(typed)), h.state.pristine)
        assertTrue(h.state.dirty)
        assertEquals(0, h.state.savedTick)
        assertEquals(listOf(newer), h.save().payload)
    }

    @Test fun failureOrWrongDaySavePreservesDirtyAndNoFalseSavedFlash() {
        val h = Harness(a)
        h.load(null, today, listOf(old))
        h.edit(listOf(typed))
        val t = h.save()
        assertTrue(h.draft.failSave(t, a, "verbatim server error"))
        assertTrue(h.draft.finishSave(t, a))
        assertEquals("verbatim server error", h.state.error)
        assertEquals(listOf(typed), h.state.items)
        assertEquals(snapshotOf(listOf(old)), h.state.pristine)
        assertTrue(h.state.dirty)
        val retry = h.save()
        assertNull(h.draft.applySave(retry, a, ScheduleSaveData(tomorrow, listOf(newer), 1)))
        assertTrue(h.draft.finishSave(retry, a))
        assertEquals(today, h.state.day)
        assertEquals(listOf(typed), h.state.items)
        assertTrue(h.state.dirty)
        assertEquals(0, h.state.savedTick)
    }

    @Test fun interruptedSaveReopenKeepsUnknownDirtyNoAutomaticReplayAndOldCompletionGetsDropped() {
        val h = Harness(a)
        h.load(null, today, listOf(old))
        h.edit(listOf(typed))
        val ticket = h.save()
        lateinit var delayed: Continuation<ScheduleSaveData>
        var calls = 0
        val repository = ScheduleDraftRepository({ error("unexpected get") }, { _, _ ->
            calls++
            suspendCoroutine { delayed = it }
        })
        val old = Run { repository.save(ticket) { h.draft.saveCurrent(ticket, a) } }
        h.reopen()
        assertEquals(SCHEDULE_UNKNOWN_SAVE, h.state.error)
        assertTrue(h.state.dirty)
        assertFalse(h.state.saving)
        delayed.resume(ScheduleSaveData(today, listOf(typed), 1))
        assertNull(old.value())
        assertNull(h.draft.applySave(ticket, a, ScheduleSaveData(today, listOf(typed), 1)))
        assertFalse(h.draft.finishSave(ticket, a))
        assertEquals(1, calls)
        assertEquals(0, h.state.savedTick)
    }

    @Test fun staleScopeBeforeDispatchAndCancellationHaveNoAutomaticRetry() {
        val h = Harness(a)
        h.load(null, today, listOf(old))
        h.edit(listOf(typed))
        val ticket = h.save()
        var calls = 0
        val repository = ScheduleDraftRepository({ error("unexpected get") }, { _, _ ->
            calls++
            throw CancellationException("fake cancellation")
        })
        assertNull(Run { repository.save(ticket) { h.draft.saveCurrent(ticket, aOtherServer) } }.value())
        assertEquals(0, calls)
        assertThrows(CancellationException::class.java) {
            Run { repository.save(ticket) { h.draft.saveCurrent(ticket, a) } }.value()
        }
        assertTrue(h.draft.failSave(ticket, a, SCHEDULE_UNKNOWN_SAVE))
        assertTrue(h.draft.finishSave(ticket, a))
        assertEquals(1, calls)
        assertTrue(h.state.dirty)
    }

    @Test fun saveEmptyDayRemovesOnlyCapturedDotAndRespectsLegacyCountFallback() {
        val h = Harness(a)
        h.load(null, today, listOf(old), listOf(today, tomorrow))
        h.edit(emptyList())
        val clear = h.save()
        assertEquals(emptyList<SchedItem>(), clear.payload)
        assertNotNull(h.draft.applySave(clear, a, ScheduleSaveData(today, emptyList(), 0)))
        assertTrue(h.draft.finishSave(clear, a))
        assertEquals(listOf(tomorrow), h.state.days)
        h.edit(listOf(typed))
        val add = h.save()
        assertNotNull(h.draft.applySave(add, a, ScheduleSaveData(today, listOf(typed), 0)))
        assertTrue(h.draft.finishSave(add, a))
        assertEquals(listOf(today, tomorrow), h.state.days)
        assertFalse(h.state.dirty)
    }

    @Test fun oldRowStructureCannotMutateLaterIndexButRepeatedLiveTextEditsWork() {
        val h = Harness(a)
        h.load(null, today, listOf(old, newer))
        val originalStructure = h.state.structure
        for (text in listOf("d", "dr", "draft")) {
            assertTrue(h.draft.edit(h.host, a, today, originalStructure, false) {
                listOf(it[0].copy(text = text), it[1])
            })
        }
        assertEquals("draft", h.state.items[0].text)
        assertEquals(originalStructure, h.state.structure)
        assertTrue(h.draft.edit(h.host, a, today, originalStructure, true) { it.drop(1) })
        assertFalse(h.draft.edit(h.host, a, today, originalStructure, false) { error("must not run") })
        assertEquals(listOf(newer), h.state.items)
        assertNull(h.draft.beginSave(h.host, aOtherServer, h.state.day, h.state.structure))
    }

    @Test fun staleSaveClickCannotWriteDifferentRenderedDayOrStructure() {
        val h = Harness(a)
        h.load(null, today, listOf(old))
        val structure = h.state.structure
        h.edit(listOf(typed, newer)) // new structure since old button rendered
        assertNull(h.draft.beginSave(h.host, a, today, structure))
        assertNull(h.draft.beginSave(h.host, a, tomorrow, h.state.structure))
        assertFalse(h.state.saving)
        assertEquals(listOf(typed, newer), h.save().payload)
    }

    @Test fun dirtyFingerprintRespectsTextTimeDoneAndSeparators() {
        val first = SchedItem("a:1", "09:00", false)
        assertNotEquals(snapshotOf(listOf(first)), snapshotOf(listOf(first.copy(done = true))))
        assertNotEquals(snapshotOf(listOf(first)), snapshotOf(listOf(first.copy(text = "a:1 "))))
        assertNotEquals(snapshotOf(listOf(first)), snapshotOf(listOf(first.copy(at = "09:01"))))
        assertEquals(snapshotOf(listOf(first)), snapshotOf(listOf(first.copy())))
    }
}
