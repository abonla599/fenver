package xyz.fenever.assistant.nativeapp

import kotlin.coroutines.Continuation
import kotlin.coroutines.EmptyCoroutineContext
import kotlin.coroutines.startCoroutine
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.*
import org.junit.Test

class ScheduledManualCreationTest {
    private val identity = RenewalIdentity("owner", "https://fixture.invalid", 3)
    private val sid = "session-one"
    private val pid = "11111111-1111-1111-1111-111111111111"
    private val aid = "22222222-2222-2222-2222-222222222222"
    private val rid = "33333333-3333-3333-3333-333333333333"
    private val due = "2030-01-01T09:00:00+00:00"
    private val cap = """{"reminder":true,"search_sources":["tavily"],"max_runs":30,"max_manual_runs":30,
        "daily_search_cap":7,"global_daily_search_cap":96,
        "recurrences":["once","periodic","daily","weekdays","weekly","monthly"],"delivery":"related_chat"}"""
    private val spec = ScheduledSpec(ScheduledKind.Reminder, "Study", "Review notes", due,
        null, null, null, null, 1, recurrence = ScheduledRecurrence.Once,
        timezone = "UTC", notificationEnabled = false)
    private fun response(session: String = sid, messageId: String = "null", requestId: String = rid,
                         status: String = "pending", automationId: String = "null",
                         title: String = "Study") =
        """{"proposal_id":"$pid","session_id":"$session","request_id":"$requestId","assistant_message_id":$messageId,
        "kind":"reminder","title":"$title","text":"Review notes","due_at":"$due","interval_minutes":null,
        "query":null,"match_text":null,"source":null,"max_runs":1,"recurrence":"once","timezone":"UTC",
        "notification_enabled":false,"status":"$status","expires_at":"$due","automation_id":$automationId}"""

    private fun <T> run(action: suspend () -> T): T {
        var result: Result<T>? = null
        action.startCoroutine(object : Continuation<T> {
            override val context = EmptyCoroutineContext
            override fun resumeWith(value: Result<T>) { result = value }
        })
        return requireNotNull(result).getOrThrow()
    }

    @Test fun capabilityDiscoveryControlsWhatConfigCanBeCreated() {
        val parsed = ScheduledWire.capabilities(cap)
        assertTrue(parsed.reminder)
        assertTrue(parsed.canMonitor)
        assertEquals(listOf("tavily"),parsed.searchSources)
        assertEquals(7,parsed.dailySearchCap)
        val disabled = ScheduledWire.capabilities(cap.replace("[\"tavily\"]","[]"))
        assertFalse(disabled.canMonitor)
        val now = ScheduleDates.instant("2030-01-01T00:00:00Z")
        assertNull(newScheduledConfig(disabled,ScheduledKind.SearchMonitor,"tavily","UTC",now))
        assertNull(newScheduledConfig(parsed,ScheduledKind.SearchMonitor,"bocha","UTC",now))
        val monitor = newScheduledConfig(parsed,ScheduledKind.SearchMonitor,"tavily","UTC",now)!!
        assertEquals(60,monitor.intervalMinutes)
        assertEquals("tavily",monitor.source)
        assertEquals(30,monitor.maxRuns)
        assertEquals(7,monitor.dailySearchCap)
        val reminder = newScheduledConfig(parsed,ScheduledKind.Reminder,null,"UTC",now)!!
        assertNull(reminder.intervalMinutes)
        assertEquals(ScheduledRecurrence.Once,reminder.recurrence)
        assertTrue(ScheduledEditDraft.from(reminder).copy(title="Test",text="Study")
            .config(reminder,now,creating=true).dueAt > "2030-01-01")
        assertThrows(IllegalArgumentException::class.java) {
            ScheduledWire.capabilities(cap.replace("tavily","arbitrary-http"))
        }
        assertThrows(IllegalArgumentException::class.java) {
            ScheduledWire.capabilities(cap.replace("related_chat","system_push"))
        }
    }

    @Test fun stagedManualConfigurationIsNotAnAutomationAndUsesScopedMutation() {
        val tickets = ManualScheduledProposalTickets { rid }
        val command = tickets.claim(identity,sid,spec)!!
        assertSame(command,tickets.claim(identity,sid,spec))
        assertNull(tickets.claim(identity,sid,spec.copy(title="changed")))
        assertNull(tickets.pending(identity.copy(generation=4),sid))
        assertNull(tickets.pending(identity,"different-session"))
        val writes = mutableListOf<String>()
        val repo = ScheduledActionRepository(identity,{ path, captured ->
            assertSame(identity,captured)
            assertEquals("/v1/automations/capabilities",path)
            cap
        }, { path,body,captured ->
            assertSame(identity,captured)
            val data=Json.parseToJsonElement(body!!).jsonObject
            assertEquals("owner",data["expected_user_id"]!!.jsonPrimitive.content)
            assertEquals(sid,data["session_id"]!!.jsonPrimitive.content)
            writes += path
            if (path=="/v1/automations/proposals") {
                assertEquals(rid,data["request_id"]!!.jsonPrimitive.content)
                assertFalse(data["notification_enabled"]!!.jsonPrimitive.content.toBoolean())
                response()
            } else {
                assertEquals("/v1/automations/proposals/$pid/confirm",path)
                assertEquals("allow",data["decision"]!!.jsonPrimitive.content)
                """{"proposal_id":"$pid","status":"confirmed","automation_id":"$aid","replayed":false}"""
            }
        })
        assertTrue(run { repo.capabilities { true } }.canMonitor)
        val draft = run { repo.createManualProposal(command) { true } }
        assertEquals(ProposalState.Pending,draft.state)
        assertNull(draft.automationId)
        assertNull(draft.assistantMessageId)
        assertEquals(listOf("/v1/automations/proposals"),writes)
        assertThrows(IllegalArgumentException::class.java) {
            run { repo.confirm(draft,ProposalDecision.Allow) { true } }
        }
        tickets.complete(command)
        assertNull(tickets.pending(identity,sid))
        val confirmed = run { repo.confirmManual(draft,sid,ProposalDecision.Allow) { true } }
        assertEquals(aid,confirmed.automationId)
        assertEquals(2,writes.size)
    }

    @Test fun wrongSessionAssistantOrRequestCannotMasqueradeAsManualProposal() {
        val command = ManualScheduledProposalCommand(identity,sid,rid,spec)
        assertThrows(IllegalArgumentException::class.java) {
            ScheduledWire.createdManualProposal(response(session="other"),command)
        }
        assertThrows(IllegalArgumentException::class.java) {
            ScheduledWire.createdManualProposal(response(messageId="\"assistant-one\""),command)
        }
        assertThrows(IllegalArgumentException::class.java) {
            ScheduledWire.createdManualProposal(response(requestId=pid),command)
        }
        assertThrows(IllegalArgumentException::class.java) {
            ScheduledWire.createdManualProposal(response(title="different"),command)
        }
        var calls=0
        val repo=ScheduledActionRepository(identity,{ _,_->error("unexpected") },{ _,_,_->calls++;response() })
        assertThrows(IllegalStateException::class.java) {
            run { repo.createManualProposal(command) { false } }
        }
        val draft = ScheduledWire.createdManualProposal(response(),command)
        assertThrows(IllegalArgumentException::class.java) {
            run { repo.confirmManual(draft,"other",ProposalDecision.Allow) { true } }
        }
        assertEquals(0,calls)
    }

    @Test fun recurrenceControlsSupportActualWallCalendarAndManualNotificationChoice() {
        val now = ScheduleDates.instant("2030-01-01T00:00:00Z")
        val cap = ScheduledWire.capabilities(cap)
        val initial = newScheduledConfig(cap,ScheduledKind.SearchMonitor,"tavily","UTC",now)!!
        val model = ScheduledEditDraft.from(initial).copy(title="Observe",text="Check",query="release",
            matchText="new",notify=false).choose(ScheduledRecurrence.Weekly,60)
        val config = model.config(initial,now,creating=true)
        assertEquals(ScheduledRecurrence.Weekly,config.recurrence)
        assertNull(config.intervalMinutes)
        assertEquals("UTC",config.timezone)
        assertEquals(false,config.notificationEnabled)
        assertEquals("release",config.query)
    }

    @Test fun pollingIsBoundedByActualProposalAndPageStateAndTerminalCardsCannotRegress() {
        val proposal = ScheduledWire.proposals("""{"proposals":[${response(messageId="\"assistant\"")}]}""",sid).single()
        assertEquals(15_000L,scheduledCardPollMs(ScheduledCardSnapshot(listOf(proposal))))
        assertNull(scheduledCardPollMs(ScheduledCardSnapshot(listOf(proposal.copy(assistantMessageId=null)))))
        val done = proposal.copy(state=ProposalState.Confirmed,automationId=aid,automationState=ScheduledState.Completed)
        assertNull(scheduledCardPollMs(ScheduledCardSnapshot(listOf(done))))
        val active = done.copy(automationState=ScheduledState.Active)
        assertEquals(30_000L,scheduledCardPollMs(ScheduledCardSnapshot(listOf(active))))
        val row = ScheduledAutomation(aid,sid,spec,ScheduledState.Active,due,null,0,
            ConfirmationDelivery("published","ref"))
        assertEquals(30_000L,scheduledPagePollMs(emptyList(),null,false))
        assertNull(scheduledPagePollMs(null,null,false))
        assertEquals(30_000L,scheduledPagePollMs(null,row,true))
        assertEquals(3_000L,scheduledPagePollMs(null,row.copy(lastRun=
            ScheduledRun("run","running",due,null,false,null,null)),true))
        assertNull(scheduledPagePollMs(null,row.copy(state=ScheduledState.Completed),true))

        var snapshot = ScheduledCardSnapshot()
        val book = ScheduledProposalBook(sid) { snapshot = it }
        assertTrue(book.acceptRead(book.beginRead(true)!!,listOf(active),true))
        val ticket = book.beginRead(true)!!
        assertFalse(book.acceptRead(ticket,listOf(proposal),true))
        assertTrue(book.readCurrent(ticket,true))
        assertEquals(active,snapshot.proposals.single())
        book.dispose()
        assertFalse(book.readCurrent(ticket,true))
    }
}
