package xyz.fenever.assistant.nativeapp

import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.TaskCreationDraft

class TaskFollowupTest {
    private val owner = RenewalIdentity("owner", "https://fixture.invalid", 9)
    private val task = "00000000-0000-4000-8000-000000000001"
    private val session = "00000000-0000-4000-8000-000000000002"
    private val attempt = "00000000-0000-4000-8000-000000000003"
    private val ref = "00000000-0000-4000-8000-000000000004"
    private val run = "00000000-0000-4000-8000-000000000005"
    private val otherTask = "00000000-0000-4000-8000-000000000006"
    private val otherSession = "00000000-0000-4000-8000-000000000007"
    private val nextAttempt = "00000000-0000-4000-8000-000000000008"
    private val target = TaskFollowupTarget(owner, task, session, "provider", attempt)

    private fun detail(
        id: String = task, sid: String = session, aid: String = attempt,
        principal: String = owner.owner, provider: String = "provider",
        accepting: String = "true", status: String = "running", stop: String = "false",
        followups: String = "[]",
    ) = """{"task_id":"$id","user_id":"$principal","background":true,
       "status":"$status","stop_requested":$stop,"steering":{"session_id":"$sid",
       "provider_id":"$provider","attempt_id":"$aid","accepts_input":$accepting,"followups":$followups}}"""

    private fun intent(association: TaskFollowupAssociation = TaskFollowupAssociation.EXPLICIT) =
        TaskFollowupStartLatch(TaskFollowupRoute(target, association)).take(run, ref)!!

    private fun receipt(intent: TaskFollowupIntent, status: String = "recorded", replayed: Boolean = false) =
        """{"request_id":"${intent.requestId}","message_ref":"${intent.messageRef}",
            "status":"$status","replayed":$replayed}"""

    @Test fun creationCanBindSessionWithoutChangingLegacyAndUnknownRetryKeepsExactScope() = runBlocking {
        val writes = mutableListOf<String>()
        val api = TaskApi(owner, read = { _, _ -> error("unexpected read") },
            write = { path, body, captured ->
                assertEquals("/v1/tasks", path)
                assertEquals(owner, captured)
                writes += checkNotNull(body)
                "{}"
            })
        api.startTask("legacy", "one", "provider")
        assertFalse(Json.parseToJsonElement(writes[0]).jsonObject.containsKey("session_id"))
        val draft = TaskCreationDraft { "submission" }
        val first = draft.prepare(" goal ", "provider", session)
        val retry = draft.prepare("goal", "changed", otherSession)
        assertSame(first, retry)
        api.startTask(first.goal, first.requestId, first.provider, first.sessionId)
        val body = Json.parseToJsonElement(writes[1]).jsonObject
        assertEquals(session, body["session_id"]!!.jsonPrimitive.content)
        assertEquals("provider", body["provider_id"]!!.jsonPrimitive.content)
    }

    @Test fun explicitTargetMustMatchExactOwnerSessionProviderAttemptAndState() {
        val row = detail()
        assertEquals(target, TaskFollowupWire.acceptingTarget(row, owner, task, session, "provider"))
        assertNull(TaskFollowupWire.acceptingTarget(row, owner, otherTask, session, "provider"))
        assertNull(TaskFollowupWire.acceptingTarget(row, owner, task, otherSession, "provider"))
        assertNull(TaskFollowupWire.acceptingTarget(row, owner, task, session, "different"))
        assertNull(TaskFollowupWire.acceptingTarget(detail(principal = "other"), owner, task, session, "provider"))
        assertNull(TaskFollowupWire.acceptingTarget(detail(accepting = "false"), owner, task, session, "provider"))
        assertNull(TaskFollowupWire.acceptingTarget(detail(stop = "true"), owner, task, session, "provider"))
    }

    @Test fun receiptLatchConsumesOnlyServerRefOnceNeverLegacyOrInventedIdentity() {
        val route = TaskFollowupRoute(target, TaskFollowupAssociation.EXPLICIT)
        val old = TaskFollowupStartLatch(route)
        assertNull(old.take(run, null))
        assertNull(old.take(run, ref))
        assertNull(TaskFollowupStartLatch(route).take(run, "user message text"))
        assertNull(TaskFollowupStartLatch(route).take("", ref))
        val live = TaskFollowupStartLatch(route)
        val first = live.take(run, ref)!!
        assertNull(live.take(run, ref))
        assertNull(live.take(run, otherTask))
        assertEquals(first.requestId, TaskFollowupStartLatch(route).take(run, ref)!!.requestId)
        assertEquals(ref, first.messageRef)
        assertEquals(TaskFollowupAssociation.EXPLICIT, first.association)
    }

    @Test fun explicitWritesOneScopedReferenceAndAutoNeverReadsOrWrites() = runBlocking {
        for (kind in TaskFollowupAssociation.entries) {
            val intent = intent(kind)
            var reads = 0
            var writes = 0
            val api = TaskApi(owner, read = { path, expected ->
                assertEquals("/v1/tasks/$task", path); assertEquals(owner, expected)
                reads++
                detail()
            }, write = { path, body, expected ->
                assertEquals("/v1/tasks/$task/followups", path)
                assertEquals(owner, expected)
                val fields = Json.parseToJsonElement(body!!).jsonObject.mapValues { it.value.jsonPrimitive.content }
                assertEquals(mapOf("expected_user_id" to owner.owner, "session_id" to session,
                    "expected_provider_id" to "provider", "expected_attempt_id" to attempt,
                    "message_ref" to ref, "request_id" to intent.requestId,
                    "association" to kind.wire), fields)
                writes++
                receipt(intent)
            })
            val outcome = TaskFollowupRepository(api).deliver(intent) { true }
            if (kind == TaskFollowupAssociation.EXPLICIT) {
                assertEquals(TaskFollowupOutcome.Confirmed(TaskFollowupReceipt(TaskFollowupStatus.RECORDED, false)), outcome)
                assertEquals(1, reads)
                assertEquals(1, writes)
            } else {
                assertEquals(TaskFollowupOutcome.NotSent, outcome)
                assertEquals(0, reads)
                assertEquals(0, writes)
                assertTrue(runCatching { api.addFollowup(intent) }.isFailure)
                assertEquals(0,writes)
            }
        }
    }

    @Test fun changedAttemptOrRetiredAccountCannotDeliverToReplacement() = runBlocking {
        var current = true
        val api = TaskApi(owner, read = { _, _ -> current = false; detail() },
            write = { _, _, _ -> error("retired host wrote") })
        assertEquals(TaskFollowupOutcome.Stale, TaskFollowupRepository(api).deliver(intent()) { current })
        for (wrong in listOf(detail(aid = nextAttempt), detail(sid = otherSession),
            detail(provider = "other"), detail(stop = "true"), detail(status = "completed"))) {
            val mismatch = TaskApi(owner, read = { _, _ -> wrong },
                write = { _, _, _ -> error("unsafe recipient") })
            assertEquals(TaskFollowupOutcome.NotSent,
                TaskFollowupRepository(mismatch).deliver(intent()) { true })
        }
        val replacement = TaskApi(owner.copy(generation = 10), read = { _, _ -> error("wrong account") },
            write = { _, _, _ -> error("wrong account") })
        assertEquals(TaskFollowupOutcome.Stale, TaskFollowupRepository(replacement).deliver(intent()) { true })
    }

    @Test fun lostReceiptReadBackCanConfirmButNeverReplayMutation() = runBlocking {
        val intent = intent()
        for (canonical in listOf(detail(followups = "[${receipt(intent, "included")}]"),
            detail(), detail(aid = nextAttempt, followups = "[${receipt(intent)}]"))) {
            var reads = 0
            var writes = 0
            val api = TaskApi(owner, read = { _, _ ->
                reads++
                if (reads == 1) detail() else canonical
            }, write = { _, _, _ ->
                writes++
                throw java.io.IOException("lost response after write")
            })
            val result = TaskFollowupRepository(api).deliver(intent) { true }
            if (canonical == detail(followups = "[${receipt(intent, "included")}]"))
                assertEquals(TaskFollowupOutcome.Confirmed(TaskFollowupReceipt(TaskFollowupStatus.INCLUDED, false)), result)
            else assertEquals(TaskFollowupOutcome.Unconfirmed, result)
            assertEquals(2, reads)
            assertEquals(1, writes)
        }
    }

    @Test fun localScope409AfterPossiblyOpenedWriteDoesNotClaimRejection() = runBlocking {
        val intent = intent()
        var reads = 0
        var writes = 0
        val api = TaskApi(owner, read = { _, _ ->
            reads++
            if (reads == 1) detail() else detail(followups = "[${receipt(intent)}]")
        }, write = { _, _, _ ->
            writes++
            throw ApiException(409, "unknown after scope change")
        })
        assertEquals(TaskFollowupOutcome.Confirmed(TaskFollowupReceipt(TaskFollowupStatus.RECORDED, false)),
            TaskFollowupRepository(api).deliver(intent) { true })
        assertEquals(1, writes)
        assertEquals(2, reads)
    }

    @Test fun malformedOrMismatchedReplyNeverBecomesDeliveredStatus() = runBlocking {
        val intent = intent()
        for (wrong in listOf(receipt(intent).replace(ref, otherTask),
            receipt(intent).replace("\"recorded\"", "\"completed\""),
            receipt(intent).replace("\"replayed\":false", "\"replayed\":\"false\""))) {
            var writes = 0
            val api = TaskApi(owner, read = { _, _ -> detail() }, write = { _, _, _ -> writes++; wrong })
            assertEquals(TaskFollowupOutcome.Unconfirmed, TaskFollowupRepository(api).deliver(intent) { true })
            assertEquals(1, writes)
        }
    }

    @Test fun retrospectivePickerDoesNotWriteAndRejectsAmbiguousOrForeignRows() = runBlocking {
        val row = detail().replaceFirst("{", "{\"goal\":\"write a report\",")
        val sameIdWrongOwner = detail(principal = "other").replaceFirst("{", "{\"goal\":\"unrelated\",")
        val validOther = detail(id = otherTask).replaceFirst("{", "{\"goal\":\"other task\",")
        val nonmatching = detail(id = nextAttempt, sid = otherSession).replaceFirst("{", "{\"goal\":\"different chat\",")
        val stopped = detail(id = run, status = "completed").replaceFirst("{", "{\"goal\":\"finished\",")
        val wire = """{"tasks":[$row,$sameIdWrongOwner,$validOther,$nonmatching,$stopped]}"""
        var reads = 0
        val api = TaskApi(owner, read = { path, captured ->
            assertEquals("/v1/tasks?mine=true&status=running", path)
            assertEquals(owner, captured)
            reads++
            wire
        }, write = { _, _, _ -> error("discovery cannot write") })
        val choices = TaskFollowupRepository(api).choices(session, "provider") { true }!!
        assertEquals(listOf(otherTask), choices.map { it.target.taskId })
        assertEquals("other task", choices.single().goal)
        assertEquals(1, reads)
        assertEquals(emptyList<TaskFollowupChoice>(),
            TaskFollowupWire.choices("""{"tasks":[{"task_id":"$task"}]}""", owner, session, "provider"))
        assertNull(TaskFollowupRepository(api).choices(session, "provider") { false })
        assertEquals(1, reads)
    }

    @Test fun retrospectiveIntentSharesExactIdAndRechecksSelectionAfterRead() = runBlocking {
        val direct = explicitPersistedTaskFollowup(target, ref)!!
        assertEquals(intent(), direct)
        assertNull(explicitPersistedTaskFollowup(target, "not a server reference"))
        var writes = 0
        var live = true
        val api = TaskApi(owner, read = { _, _ -> live = false; detail() },
            write = { _, _, _ -> writes++; error("stale modal") })
        assertEquals(TaskFollowupOutcome.Stale, TaskFollowupRepository(api).deliver(direct) { live })
        assertEquals(0, writes)
    }
}
