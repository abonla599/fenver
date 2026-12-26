package xyz.fenever.assistant.nativeapp

import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.core.TaskCenter
import xyz.fenever.assistant.nativeapp.ui.TaskCreationDraft

class TaskApiTest {
    private val owner = RenewalIdentity("u-1", "https://fixture.invalid", 3)

    @Test fun readsBindGenerationAndEncodeTheListAndDetail() = runBlocking {
        val paths = mutableListOf<String>()
        val api = TaskApi(owner, read = { path, captured ->
            assertSame(owner, captured)
            paths.add(path)
            "ok"
        }, write = { _, _, _ -> error("read used write transport") })
        api.listTasks()
        api.taskPage(20, "waiting_user")
        api.taskPage(0, "")
        api.taskActivityPage(40, "completed", "updated")
        api.getTask("a/b?c")
        assertEquals(listOf(
            "/v1/tasks",
            "/v1/tasks?mine=true&limit=${TaskCenter.PAGE_SIZE}&offset=20&status=waiting_user",
            "/v1/tasks?mine=true&limit=${TaskCenter.PAGE_SIZE}&offset=0",
            "/v1/tasks?mine=true&limit=${TaskCenter.PAGE_SIZE}&offset=40&status=completed&activity_sort=updated",
            "/v1/tasks/a%2Fb%3Fc",
        ), paths)
    }

    @Test fun answersAndApprovalsKeepTheirOwnWireShapes() = runBlocking {
        val writes = mutableListOf<Pair<String, Map<String, String>?>>()
        val api = TaskApi(owner, read = { _, _ -> error("write used renewable transport") },
            write = { path, body, captured ->
                assertSame(owner, captured)
                writes += path to body?.let { Json.parseToJsonElement(it).jsonObject
                    .mapValues { field -> field.value.jsonPrimitive.content } }
                "ok"
            })
        api.startTask("目标", "first", "")
        api.startTask("目标", "second", "provider")
        api.resumeTask("a/b", "step")
        api.decideTask("a/b", "stamp", true)
        api.decideTask("a/b", "stamp", false)
        api.stopTask("a/b")
        api.answerTask("目标", "a/b", "答复", "stamp", background = true)
        api.answerTask("目标", "a/b", "答复", "stamp", background = false)
        api.answerTask("目标", "a/b", "答复", "", background = false)
        val resume = "/v1/tasks/a%2Fb/resume"
        val legacy = "/v1/agent/orchestrate"
        val submission = mapOf("goal" to "目标", "expected_user_id" to "u-1")
        val answer = mapOf("goal" to "目标", "task_id" to "a/b", "user_answer" to "答复")
        val stamp = mapOf("expected_waiting_since" to "stamp")
        assertEquals(listOf(
            "/v1/tasks" to submission + ("request_id" to "first"),
            "/v1/tasks" to submission + mapOf("request_id" to "second", "provider_id" to "provider"),
            resume to mapOf("checkpoint_id" to "step"),
            resume to stamp + ("approval_decision" to "allow"),
            resume to stamp + ("approval_decision" to "reject"),
            "/v1/tasks/a%2Fb/cancel" to null,
            resume to stamp + ("user_answer" to "答复"),
            legacy to answer + stamp,
            legacy to answer,
        ), writes)
    }

    @Test fun retryKeepsFirstModelAndIdUntilAnEditOrReceipt() = runBlocking {
        var counter = 0
        val draft = TaskCreationDraft { "req-${++counter}" }
        val first = draft.prepare("  整理文件 ", "original")
        var attempts = 0
        val api = TaskApi(owner, read = { _, _ -> error("no implicit read") },
            write = { _, _, _ -> attempts++; throw ApiException(409, "recheck") })
        val failure = runCatching { api.startTask(first.goal, first.requestId, first.provider) }.exceptionOrNull()
        assertEquals(409, (failure as ApiException).status)
        assertEquals(1, attempts)
        draft.edit("整理文件  ")
        val retry = draft.prepare("整理文件", "changed")
        assertSame(first, retry)
        assertEquals("original", retry.provider)
        draft.edit("新目标")
        val fresh = draft.prepare("新目标", "changed")
        assertEquals("req-2", fresh.requestId)
        assertEquals("changed", fresh.provider)
        draft.clear()
        assertEquals("req-3", draft.prepare("新目标", "changed").requestId)
    }
}
