package xyz.fenever.assistant.nativeapp

import kotlin.coroutines.Continuation
import kotlin.coroutines.EmptyCoroutineContext
import kotlin.coroutines.startCoroutine
import org.junit.Assert.*
import org.junit.Test
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

class ScheduledActionsTest {
    private val pid = "11111111-1111-1111-1111-111111111111"
    private val aid = "22222222-2222-2222-2222-222222222222"
    private val request = "33333333-3333-3333-3333-333333333333"
    private val runId = "44444444-4444-4444-4444-444444444444"
    private val sid = "session-one"
    private val mid = "assistant-one"
    private val due = "2026-12-26T12:30:00+00:00"
    private val identity = RenewalIdentity("u", "https://fixture.invalid", 2)

    private fun spec() = """
        "kind":"reminder","title":"Reminder", "text":"Review notes", "due_at":"$due",
        "interval_minutes":null, "query":null, "match_text":null, "source":null, "max_runs":1
    """.trimIndent()
    private fun proposal(session: String = sid, status: String = "pending", id: String = pid,
                         automation: String = "null") =
        """{${spec()}, "proposal_id":"$id","session_id":"$session","assistant_message_id":"$mid","status":"$status","expires_at":"$due","automation_id":$automation}"""
    private fun proposals(vararg rows: String) = """{"proposals":[${rows.joinToString(",")}]}"""
    private fun row(state: String = "active", started: Int = 0, session: String = sid, extra: String = "") =
        """{${spec()}, "automation_id":"$aid","session_id":"$session","status":"$state","next_run_at":"$due","runs_started":$started,"last_run":null,"confirmation_delivery":{"status":"pending","message_ref":null}$extra}"""
    private fun receipt(status: String = "confirmed", automationId: String = "\"$aid\"") =
        """{"proposal_id":"$pid","status":"$status","automation_id":$automationId,"replayed":false}"""
    private fun manualReceipt(requestId: String = request) = row(
        state = "completed", started = 1,
        extra = ""","manual_run":{"request_id":"$requestId","run_id":"$runId","status":"succeeded","started_at":"$due","finished_at":"$due","notified":false,"message_ref":null,"reason":null},"replayed":false""")
    private fun parsedProposal() = ScheduledWire.proposals(proposals(proposal()), sid).single()
    private fun parsedRow() = ScheduledWire.automations("""{"automations":[${row()}]}""").single()

    private fun <T> run(block: suspend () -> T): T {
        var result: Result<T>? = null
        block.startCoroutine(object : Continuation<T> {
            override val context = EmptyCoroutineContext
            override fun resumeWith(value: Result<T>) { result = value }
        })
        return requireNotNull(result).getOrThrow()
    }

    @Test fun onlyCanonicalAssistantMessageCanHostTrustedProposal() {
        val p = parsedProposal()
        assertTrue(p.belongsTo(sid, "assistant", mid, false))
        assertFalse(p.belongsTo("other", "assistant", mid, false))
        assertFalse(p.belongsTo(sid, "user", mid, false))
        assertFalse(p.belongsTo(sid, "assistant", "not-same-message", false))
        assertFalse(p.belongsTo(sid, "assistant", mid, true))
        assertTrue(ScheduledWire.proposals(proposals(proposal("other")), sid).isEmpty())
        assertTrue(ScheduledWire.proposals(proposals(proposal(), proposal()), sid).isEmpty())
    }

    @Test fun malformedOrUnsupportedObjectsNeverBecomeExecutableCards() {
        val json = proposal()
        val invalid = listOf(
            json.replace("\"reminder\"", "\"execute_command\""),
            json.replace(pid, "https://evil.invalid/run"),
            json.replace(pid, "../arbitrary"),
            json.replace(due, "2026-99-99T12:00:00Z"),
            json.replace(due, "2026-12-26T12:30:00"),
            json.replace("\"max_runs\":1", "\"max_runs\":31"),
            json.replace("\"interval_minutes\":null", "\"interval_minutes\":2"),
            json.replace("\"source\":null", "\"source\":\"arbitrary\""),
            json.replace("\"pending\"", "\"confirmed\""),
        )
        assertTrue(ScheduledWire.proposals(proposals(*invalid.toTypedArray()), sid).isEmpty())
        val withCommand = json.dropLast(1) + ""","action":"https://evil.invalid/run","command":"shell"}"""
        val card = ScheduledWire.proposals(proposals(withCommand), sid).single()
        assertEquals(pid, card.proposalId)
        assertEquals(ScheduledKind.Reminder, card.spec.kind)
    }

    @Test fun searchMonitorChecksRealFrequencySourceAndObservationBudget() {
        val valid = proposal().replace("\"reminder\"", "\"search_monitor\"")
            .replace("\"interval_minutes\":null", "\"interval_minutes\":60")
            .replace("\"query\":null", "\"query\":\"release\"")
            .replace("\"match_text\":null", "\"match_text\":\"release\"")
            .replace("\"source\":null", "\"source\":\"bocha\"")
            .replace("\"max_runs\":1", "\"max_runs\":30")
        assertEquals(ScheduledKind.SearchMonitor, ScheduledWire.proposals(proposals(valid), sid).single().spec.kind)
        assertTrue(ScheduledWire.proposals(proposals(valid.replace("\"interval_minutes\":60", "\"interval_minutes\":59")),sid).isEmpty())
        assertTrue(ScheduledWire.proposals(proposals(valid.replace("\"max_runs\":30", "\"max_runs\":2")),sid).isEmpty())
        assertTrue(ScheduledWire.proposals(proposals(valid.replace("bocha", "custom-http")),sid).isEmpty())
    }

    @Test fun confirmationRequiresExactReceiptAndCapturedIdentityWithFixedPost() {
        val p = parsedProposal()
        val calls = mutableListOf<Pair<String, String?>>()
        val api = ScheduledActionRepository(identity, { _, _ -> error("unexpected read") },
            { path, body, id ->
                assertSame(identity, id)
                calls += path to body
                receipt()
            })
        val accepted = run { api.confirm(p, ProposalDecision.Allow) { true } }
        assertEquals(aid, accepted.automationId)
        val (path, body) = calls.single()
        assertEquals("/v1/automations/proposals/$pid/confirm", path)
        assertEquals(mapOf("expected_user_id" to "u", "session_id" to sid, "decision" to "allow"),
            Json.parseToJsonElement(body!!).jsonObject.mapValues { it.value.jsonPrimitive.content })
        assertThrows(IllegalArgumentException::class.java) {
            ScheduledWire.confirm(receipt().replace(pid, aid), p, ProposalDecision.Allow)
        }
        assertThrows(IllegalArgumentException::class.java) {
            ScheduledWire.confirm(receipt("rejected", "null"), p, ProposalDecision.Allow)
        }
        assertThrows(IllegalArgumentException::class.java) {
            ScheduledWire.confirm(receipt("confirmed", "null"), p, ProposalDecision.Allow)
        }
        assertThrows(IllegalArgumentException::class.java) {
            ScheduledWire.confirm(receipt().replace("false", "\"false\""), p, ProposalDecision.Allow)
        }
        assertThrows(IllegalStateException::class.java) {
            run { api.confirm(p, ProposalDecision.Allow) { false } }
        }
        assertEquals(1, calls.size)
    }

    @Test fun lateMutationResultIsNotPublishedOrReplayedAndReadIsScoped() {
        val p = parsedProposal()
        var current = true
        var writes = 0
        val api = ScheduledActionRepository(identity, { path,id ->
            assertSame(identity, id)
            assertEquals("/v1/automations/proposals?session_id=$sid",path)
            proposals(proposal())
        }, { _, _, _ ->
            writes++; current = false; receipt()
        })
        assertEquals(1, run { api.proposals(sid) { current } }.size)
        assertThrows(IllegalStateException::class.java) {
            run { api.confirm(p, ProposalDecision.Allow) { current } }
        }
        assertEquals(1, writes)
        assertThrows(IllegalArgumentException::class.java) {
            run { api.proposals("../other") { true } }
        }
    }

    @Test fun manualRunNeedsExactRequestReceiptAndRetriesKeepPreviousRequest() {
        val starting = parsedRow()
        val tickets = ScheduledManualRunTickets { request }
        val req = requireNotNull(tickets.claim(identity, starting))
        assertEquals(req, tickets.claim(identity, starting))
        val posted = mutableListOf<String>()
        val api = ScheduledActionRepository(identity, { _,_ -> error("no read") }, { path,body,id ->
            assertSame(identity,id)
            assertEquals("/v1/automations/$aid/state",path)
            val data = Json.parseToJsonElement(body!!).jsonObject
            assertEquals("run_now",data["action"]!!.jsonPrimitive.content)
            posted += data["request_id"]!!.jsonPrimitive.content
            manualReceipt()
        })
        val result = run { api.transition(starting,ScheduledAction.RunNow,req) { true } }
        assertEquals(ScheduledState.Completed,result.state)
        assertEquals(runId,result.confirmedManualRun!!.runId)
        assertEquals(listOf(request),posted)
        assertThrows(IllegalArgumentException::class.java) {
            ScheduledWire.manualRun(manualReceipt(pid),aid,sid,req)
        }
        assertEquals(null,tickets.pending(identity.copy(generation=3),starting))
        tickets.complete(identity, starting, pid)
        assertEquals(req,tickets.pending(identity,starting))
        tickets.complete(identity,starting,req)
        assertEquals(null,tickets.pending(identity,starting))
    }

    @Test fun listDetailAndTransitionValidateOwnerBoundSessionAndServerState() {
        val starting = parsedRow()
        val api = ScheduledActionRepository(identity, { path, captured ->
            assertSame(identity,captured)
            if (path == "/v1/automations") """{"automations":[${row()}]}"""
            else row(session="other")
        }, { path,body,id ->
            assertSame(identity,id)
            assertEquals("/v1/automations/$aid/state",path)
            assertEquals("pause",Json.parseToJsonElement(body!!).jsonObject["action"]!!.jsonPrimitive.content)
            row(state="paused")
        })
        assertEquals(listOf(aid),run { api.list { true } }.map { it.automationId })
        assertThrows(IllegalArgumentException::class.java) { run { api.detail(starting) { true } } }
        assertEquals(ScheduledState.Paused,run { api.transition(starting,ScheduledAction.Pause) { true } }.state)
        assertFalse(starting.copy(state=ScheduledState.Completed).permits(ScheduledAction.Pause))
    }

    @Test fun bookSuppressesDoubleClicksAndOldReadsCannotUndoRealConfirmation() {
        val p = parsedProposal()
        var view = ScheduledCardSnapshot()
        val book = ScheduledProposalBook(sid) { view = it }
        assertTrue(book.acceptRead(book.beginRead(true)!!,listOf(p),true))
        val late = book.beginRead(true)!!
        val cmd = book.begin(p,ProposalDecision.Allow,true)!!
        assertEquals(setOf(pid),view.pending)
        assertNull(book.begin(p,ProposalDecision.Allow,true))
        assertFalse(book.acceptRead(late,listOf(p),true))
        assertTrue(book.settle(cmd,ScheduledWire.confirm(receipt(),p,ProposalDecision.Allow),true))
        book.finish(cmd,true)
        assertEquals(ProposalState.Confirmed,view.proposals.single().state)
        assertFalse(book.acceptRead(late,listOf(p),true))
        assertNull(book.begin(p,ProposalDecision.Allow,true))
        book.dispose()
        assertNull(book.beginRead(true))
    }

    @Test fun failureDoesNotInventSuccessAndCanonicalReadSettlesLostResponse() {
        val p = parsedProposal()
        var view = ScheduledCardSnapshot()
        val book = ScheduledProposalBook(sid) { view = it }
        assertTrue(book.acceptRead(book.beginRead(true)!!,listOf(p),true))
        val cmd = book.begin(p,ProposalDecision.Allow,true)!!
        book.fail(cmd,true)
        book.finish(cmd,true)
        assertEquals(ProposalState.Pending,view.proposals.single().state)
        assertNull(view.proposals.single().automationId)
        assertTrue(view.errors.containsKey(pid))
        val confirmed = p.copy(state=ProposalState.Confirmed,automationId=aid)
        assertTrue(book.acceptRead(book.beginRead(true)!!,listOf(confirmed),true))
        assertEquals(aid,view.proposals.single().automationId)
        assertTrue(view.errors.isEmpty())
        assertFalse(book.acceptRead(book.beginRead(true)!!,listOf(p.copy(sessionId="other")),true))
    }

    @Test fun previouslyVerifiedTerminalsCannotReappearAsPendingAfterOmission() {
        val pending = parsedProposal()
        for (terminal in listOf(
            pending.copy(state=ProposalState.Confirmed, automationId=aid),
            pending.copy(state=ProposalState.Rejected),
            pending.copy(state=ProposalState.Expired),
        )) {
            var view = ScheduledCardSnapshot()
            val book = ScheduledProposalBook(sid) { view = it }
            assertTrue(book.acceptRead(book.beginRead(true)!!,listOf(terminal),true))
            // A filtered, incomplete or stale list may omit the proposal.
            assertTrue(book.acceptRead(book.beginRead(true)!!,emptyList(),true))
            assertTrue(view.proposals.isEmpty())
            val before = view
            assertFalse(book.acceptRead(book.beginRead(true)!!,listOf(pending),true))
            assertEquals(before,view)
            assertNull(book.begin(pending,ProposalDecision.Allow,true))
            assertTrue(book.acceptRead(book.beginRead(true)!!,listOf(terminal),true))
        }
    }

    @Test fun verifiedConfirmationSurvivesAnInterveningEmptyList() {
        val pending = parsedProposal()
        var view = ScheduledCardSnapshot()
        val book = ScheduledProposalBook(sid) { view = it }
        assertTrue(book.acceptRead(book.beginRead(true)!!,listOf(pending),true))
        val command = book.begin(pending,ProposalDecision.Allow,true)!!
        assertTrue(book.settle(command,ScheduledWire.confirm(receipt(),pending,ProposalDecision.Allow),true))
        book.finish(command,true)
        assertTrue(book.acceptRead(book.beginRead(true)!!,emptyList(),true))
        assertFalse(book.acceptRead(book.beginRead(true)!!,listOf(pending),true))
        assertTrue(view.proposals.isEmpty())
    }

    @Test fun uncertainConfirmationDoesNotUnlockUntilFreshReadVerifiesTheProposal() {
        val p = parsedProposal()
        val other = p.copy(proposalId=request)
        val book = ScheduledProposalBook(sid) { }
        assertTrue(book.acceptRead(book.beginRead(true)!!,listOf(p,other),true))
        val command = book.begin(p,ProposalDecision.Allow,true)!!
        book.fail(command,true)
        book.finish(command,true)
        // A failed request may have committed. Neither decision is available
        // until a fresh authenticated read proves this exact proposal pending.
        assertNull(book.begin(p,ProposalDecision.Allow,true))
        assertNull(book.begin(p,ProposalDecision.Reject,true))
        val stale = book.beginRead(true)!!
        assertFalse(book.acceptRead(stale,listOf(p.copy(sessionId="other")),true))
        assertNull(book.begin(p,ProposalDecision.Reject,true))
        // A separate verified card is still independent.
        val independent = book.begin(other,ProposalDecision.Reject,true)!!
        book.finish(independent,true)
        assertFalse(book.acceptRead(stale,listOf(p),true))
        assertNull(book.begin(p,ProposalDecision.Reject,true))
        assertTrue(book.acceptRead(book.beginRead(true)!!,emptyList(),true))
        assertTrue(book.acceptRead(book.beginRead(true)!!,listOf(p),true))
        assertNotNull(book.begin(p,ProposalDecision.Reject,true))
    }

    private fun configuredRow(recurrence: String = "once", interval: String = "null",
                              max: Int = 1, timezone: String = "Asia/Shanghai",
                              revision: Int = 1, notify: Boolean = true): String {
        val base = row().replace("\"interval_minutes\":null", "\"interval_minutes\":$interval")
            .replace("\"max_runs\":1", "\"max_runs\":$max")
        return base.dropLast(1) + ""","recurrence":"$recurrence","timezone":"$timezone","notification_enabled":$notify,"revision":$revision,"manual_runs_started":0,"can_run_now":true}"""
    }

    @Test fun oneTimeCalendarAndConditionalMonitorUseDistinctRealRules() {
        val once = ScheduledWire.automation(configuredRow(revision=0),aid,sid)
        assertEquals(0,once.revision)
        assertEquals(ScheduledRecurrence.Once,once.spec.recurrence)
        assertEquals("Asia/Shanghai",once.spec.timezone)
        assertEquals(true,once.spec.notificationEnabled)
        val now = ScheduleDates.instant("2026-12-25T00:00:00Z")
        val draft = ScheduledEditDraft.from(once.spec)
        val revisedDate = ScheduleDates.change(once.spec.dueAt,once.spec.timezone,
            year=2026,month=11,day=28,hour=9,minute=0)!!
        val changed = draft.copy(dueAt=revisedDate,notify=false).choose(ScheduledRecurrence.Weekly,5)
            .config(once.spec,now)
        assertEquals("2026-12-28T09:00:00+08:00",changed.dueAt)
        assertEquals(ScheduledRecurrence.Weekly,changed.recurrence)
        assertNull(changed.intervalMinutes)
        assertEquals(false,changed.notificationEnabled)
        assertEquals(30,changed.maxRuns)
        val monitor = once.spec.copy(kind=ScheduledKind.SearchMonitor,recurrence=ScheduledRecurrence.Periodic,
            intervalMinutes=60,query="release",matchText="new",source="tavily",maxRuns=30)
        val monitorDraft = ScheduledEditDraft.from(monitor).copy(interval="120")
        val config = monitorDraft.config(monitor,now)
        assertEquals(120,config.intervalMinutes)
        assertEquals("2026-12-25T10:00:00+08:00",config.dueAt)
        assertThrows(IllegalArgumentException::class.java) {
            monitorDraft.choose(ScheduledRecurrence.Once,60).config(monitor,now)
        }
        // Content-only edits preserve old start/next schedule, even if original due is in the past.
        val afterOriginal = ScheduleDates.instant("2027-01-01T00:00:00Z")
        assertEquals(once.spec.dueAt,draft.copy(title="New").config(once.spec,afterOriginal).dueAt)
        assertThrows(IllegalArgumentException::class.java) {
            draft.copy(dueAt="2026-12-25T00:00:00Z").config(once.spec,afterOriginal)
        }
    }

    @Test fun planTimesFollowSavedZoneAcrossMidnightAndRepeatedHours() {
        val previous = java.util.TimeZone.getDefault()
        try {
            java.util.TimeZone.setDefault(java.util.TimeZone.getTimeZone("America/Los_Angeles"))
            val raw = "2032-02-28T16:05:07.123456Z"
            val row = ScheduledWire.automation(configuredRow().replace(due, raw), aid, sid)
            val saved = ScheduledEditDraft.from(row.spec).copy(title = "Edited").config(row.spec, 0L)
            val expected = "2032-02-29 00:05:07.123456 +08:00（Asia/Shanghai）"
            assertEquals(expected, saved.planTime(saved.dueAt))
            assertEquals(expected, row.spec.planTime(requireNotNull(row.nextRunAt)))
            val changed = requireNotNull(ScheduleDates.change(raw, saved.timezone, hour = 1))
            val edited = ScheduledEditDraft.from(saved).copy(dueAt = changed).config(saved, 0L)
            val updated = configuredRow(revision = 2).replace(due, "2032-02-28T17:05:00Z")
            val list = ScheduledWire.automations("""{"automations":[$updated]}""").single()
            assertEquals("2032-02-29 01:05:00 +08:00（Asia/Shanghai）", edited.planTime(edited.dueAt))
            assertEquals(edited.planTime(edited.dueAt), list.spec.planTime(requireNotNull(list.nextRunAt)))
            val ny = saved.copy(timezone = "America/New_York")
            assertEquals("2026-11-01 01:30:00 -04:00（America/New_York）", ny.planTime("2026-11-01T05:30:00Z"))
            assertEquals("2026-11-01 01:30:00 -05:00（America/New_York）", ny.planTime("2026-11-01T06:30:00Z"))
            assertEquals("$raw（原始时间，计划时区：Fake/Zone）", saved.copy(timezone = "Fake/Zone").planTime(raw))
            val card = parsedProposal().copy(state = ProposalState.Confirmed, automationId = aid,
                spec = saved, nextRunAt = raw, automationRevision = 0)
            assertEquals(expected, card.nextTime())
            assertEquals("$raw（原始时间）", card.copy(automationRevision = 1).nextTime())
            assertEquals("$raw（原始时间）", card.copy(automationRevision = null).nextTime())
            assertNull(card.copy(nextRunAt = null).nextTime())
        } finally {
            java.util.TimeZone.setDefault(previous)
        }
    }

    @Test fun calendarPickerRejectsNonexistentLocalDatesAndTimes() {
        assertNull(ScheduleDates.change("2026-03-07T12:00:00Z","America/New_York",
            year=2026,month=2,day=8,hour=2,minute=30))
        assertNull(ScheduleDates.change("2026-02-01T10:00:00Z","Asia/Shanghai",year=2026,month=1,day=31))
        assertNull(ScheduleDates.calendar(due,"Fake/Zone"))
    }

    @Test fun editUsesExactRevisionAndIdempotencyAndCanonicalConfiguration() {
        val old = ScheduledWire.automation(configuredRow(),aid,sid)
        val config = ScheduledEditDraft.from(old.spec).copy(title="Edited",notify=false)
            .config(old.spec,ScheduleDates.instant("2027-01-01T00:00:00Z"))
        val tickets = ScheduledEditTickets { request }
        val command = requireNotNull(tickets.claim(identity,old,config))
        assertSame(command,tickets.claim(identity,old,config))
        assertNull(tickets.claim(identity,old,config.copy(title="Unrelated")))
        assertNull(tickets.pending(identity.copy(generation=3),old))
        var raw = configuredRow(revision=2,notify=false).replace("\"Reminder\"", "\"Edited\"")
        raw = raw.dropLast(1) + ""","request_id":"$request","applied_revision":2,"replayed":true}"""
        val api = ScheduledActionRepository(identity, { _,_ -> error("not read") }, { path,body,id ->
            assertSame(identity,id)
            assertEquals("/v1/automations/$aid/edit",path)
            val data = Json.parseToJsonElement(body!!).jsonObject
            assertEquals("1",data["expected_revision"]!!.jsonPrimitive.content)
            assertEquals(request,data["request_id"]!!.jsonPrimitive.content)
            assertEquals("false",data["config"]!!.jsonObject["notification_enabled"]!!.jsonPrimitive.content)
            assertEquals("once",data["config"]!!.jsonObject["recurrence"]!!.jsonPrimitive.content)
            raw
        })
        val edited = run { api.edit(command) { true } }
        assertEquals(2,edited.revision)
        assertEquals("Edited",edited.spec.title)
        assertEquals(false,edited.spec.notificationEnabled)
        assertThrows(IllegalArgumentException::class.java) {
            ScheduledWire.edit(raw.replace(request, pid),command)
        }
        tickets.complete(command)
        assertNull(tickets.pending(identity,edited))
    }

    @Test fun unknownManualRetryCannotTargetAnEditedConfiguration() {
        val before = ScheduledWire.automation(configuredRow(revision=0),aid,sid)
        val after = ScheduledWire.automation(configuredRow(revision=1)
            .replace("\"active\"", "\"paused\"")
            .replace("\"Reminder\"", "\"Changed\""),aid,sid)
        assertTrue(before.sameMutationScope(before))
        assertFalse(before.sameMutationScope(after))
        assertFalse(before.sameMutationScope(before.copy(state=ScheduledState.Paused)))
        val tickets = ScheduledManualRunTickets { request }
        assertEquals(request,tickets.claim(identity,before))
        assertEquals(request,tickets.claim(identity,after))
        val captured = tickets.captured(identity,after,request)!!
        assertEquals(0,captured.expectedRevision)
        assertEquals(ScheduledState.Active,captured.expectedState)
        assertNull(tickets.captured(identity.copy(generation=3),after,request))
        val raw = configuredRow(revision=1).replace("\"active\"", "\"paused\"").dropLast(1) +
            ""","manual_run":{"request_id":"$request","run_id":"$runId","status":"succeeded",
            "started_at":"$due","finished_at":"$due","notified":false,"message_ref":null,"reason":null},"replayed":true}"""
        val repository = ScheduledActionRepository(identity,{ _,_->error("unexpected")
        },{ path,body,_ ->
            val data=Json.parseToJsonElement(body!!).jsonObject
            assertEquals("/v1/automations/$aid/state",path)
            assertEquals("0",data["expected_revision"]!!.jsonPrimitive.content)
            assertEquals("active",data["expected_state"]!!.jsonPrimitive.content)
            assertEquals(request,data["request_id"]!!.jsonPrimitive.content)
            raw
        })
        val replay=run { repository.transition(after,ScheduledAction.RunNow,request,
            expectedRevision=captured.expectedRevision, expectedState=captured.expectedState) { true } }
        assertEquals(1,replay.revision)
        assertEquals(runId,replay.confirmedManualRun?.runId)
        tickets.complete(identity,after,request)
        assertNull(tickets.pending(identity,before))
    }

}
