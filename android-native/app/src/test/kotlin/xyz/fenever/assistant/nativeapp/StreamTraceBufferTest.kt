package xyz.fenever.assistant.nativeapp

import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.core.TaskCard
import xyz.fenever.assistant.nativeapp.ui.StreamTraceBuffer
import xyz.fenever.assistant.nativeapp.ui.StreamUiViewModel
import xyz.fenever.assistant.nativeapp.ui.traceFromStored
import xyz.fenever.assistant.nativeapp.ui.traceToJson

class StreamTraceBufferTest {
    private fun call(id: String) = ChatEvent.ToolCall(id, "tool", "", emptyMap(), null)
    private fun result(id: String, summary: String = "ok") =
        ChatEvent.ToolResult(id, "", true, summary, 120, true)

    @Test fun adjacentThinkingMergesOnlyWithinOneRunAndSnapshotsStayImmutable() {
        val buffer = StreamTraceBuffer()
        assertFalse(buffer.accept(ChatEvent.Thinking("")))
        assertTrue(buffer.accept(ChatEvent.Thinking("甲")))
        val previous = buffer.liveSnapshot()
        assertTrue(buffer.accept(ChatEvent.Thinking("乙")))
        assertEquals("甲", previous.single().text)
        assertEquals("甲乙", buffer.liveSnapshot().single().text)
        buffer.accept(call("id"))
        buffer.accept(ChatEvent.Thinking("丙"))
        assertEquals(listOf("thinking", "tool", "thinking"), buffer.liveSnapshot().map { it.kind })
        assertTrue(StreamTraceBuffer().liveSnapshot().isEmpty())
    }

    @Test fun explicitToolIdsNeverCompleteUnrelatedPendingCallsAndLegacyIdlessDoes() {
        val buffer = StreamTraceBuffer()
        buffer.accept(call("a"))
        buffer.accept(call("b"))
        val previous = buffer.liveSnapshot()
        buffer.accept(result("unknown"))
        assertTrue(buffer.liveSnapshot().filter { it.id != "unknown" }.all { it.pending })
        buffer.accept(result("a"))
        val matched = buffer.liveSnapshot().first()
        assertFalse(matched.pending)
        assertEquals("tool", matched.name)
        assertTrue(matched.ok)
        assertTrue(matched.truncated)
        assertEquals(120, matched.elapsedMs)
        assertTrue(buffer.liveSnapshot()[1].pending)
        buffer.accept(result(""))
        assertFalse(buffer.liveSnapshot()[1].pending)
        assertTrue(previous.all { it.pending })
    }

    @Test fun completedTraceIsCanonicalAndLegacyEmptyDoneUsesClosedLiveTrace() {
        val buffer = StreamTraceBuffer()
        buffer.accept(call("pending"))
        val legacy = ChatEvent.Done("", "message", "model", "completed", "", false)
        assertFalse(buffer.accept(legacy))
        val fallback = buffer.settledTrace().single()
        assertFalse(fallback.pending)
        assertFalse(fallback.ok)
        assertEquals("没等到这一步的结果", fallback.summary)
        assertTrue(buffer.liveSnapshot().single().pending)
        val serverTrace = listOf(buildJsonObject {
            put("kind", "omitted")
            put("count", 3)
        }, buildJsonObject {
            put("kind", "tool")
            put("id", "server")
            put("pending", true)
        })
        assertFalse(buffer.accept(legacy.copy(trace = serverTrace)))
        val settled = buffer.settledTrace()
        assertEquals(listOf("omitted", "tool"), settled.map { it.kind })
        assertEquals(3, settled[0].omitted)
        assertEquals("server", settled[1].id)
        assertFalse(settled[1].pending)
        assertFalse(buffer.accept(legacy))
        assertEquals(settled, buffer.settledTrace())
        assertEquals(settled, traceFromStored(traceToJson(settled)))
    }

    @Test fun searchSourceAndUnknownStoredKindSurviveAndTaskHintDoesNotLeakBetweenRuns() {
        val buffer = StreamTraceBuffer()
        assertFalse(buffer.accept(ChatEvent.Content("answer")))
        assertFalse(buffer.accept(ChatEvent.Unknown("event")))
        assertFalse(buffer.accept(ChatEvent.ApprovalRequest("ticket", "tool", "plan", 1.0)))
        assertFalse(buffer.sawSuspend)
        buffer.accept(ChatEvent.Search("s", "query", listOf(SearchHit("Title", "https://example.test", "snippet")), "fallback"))
        buffer.accept(result("suspend", TaskCard.SUSPEND_PREFIX + " fixture"))
        assertTrue(buffer.sawSuspend)
        assertFalse(StreamTraceBuffer().sawSuspend)
        val trace = buffer.settledTrace()
        assertEquals("fallback", trace.first().source)
        assertEquals("https://example.test", trace.first().results.single().url)
        val unknown = traceFromStored(listOf(buildJsonObject {
            put("kind", "future-kind")
            put("summary", "raw")
        })).single()
        assertEquals("raw", unknown.text)
        assertEquals(trace + unknown, traceFromStored(traceToJson(trace + unknown)))
    }

    @Test fun onlyMountedLivePresentationAcceptsReducerSnapshot() {
        val buffer = StreamTraceBuffer()
        val vm = StreamUiViewModel()
        vm.begin()
        buffer.accept(ChatEvent.Thinking("甲"))
        vm.publishTrace(buffer)
        val rendered = vm.traceState.value
        buffer.accept(ChatEvent.Thinking("乙"))
        assertEquals("甲", rendered.single().text)
        vm.publishTrace(buffer)
        assertEquals("甲乙", vm.traceState.value.single().text)
        vm.hideOrphan()
        vm.publishTrace(buffer)
        assertTrue(vm.traceState.value.isEmpty())
        vm.finish()
        vm.publishTrace(buffer)
        assertTrue(vm.traceState.value.isEmpty())
    }
}
