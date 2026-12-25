package xyz.fenever.assistant.nativeapp

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

class AvatarWriteLaneTest {
    @Test fun remountedOwnerCannotOvertakePriorWriteAndCancelledWaitingWriteNeverRuns() = runBlocking<Unit> {
        val lane = AvatarWriteLane()
        val firstMayFinish = CompletableDeferred<Unit>()
        val events = mutableListOf<String>()
        val first = launch(start = CoroutineStart.UNDISPATCHED) {
            lane.run {
                events += "first PUT"
                firstMayFinish.await()
                events += "first response"
            }
        }
        val second = launch(start = CoroutineStart.UNDISPATCHED) {
            lane.run { events += "next mount PUT" }
        }
        val cancelled = launch(start = CoroutineStart.UNDISPATCHED) {
            lane.run { events += "retired mount PUT" }
        }
        assertEquals(listOf("first PUT"), events)
        cancelled.cancelAndJoin()
        firstMayFinish.complete(Unit)
        first.join()
        second.join()
        assertEquals(listOf("first PUT", "first response", "next mount PUT"), events)
    }

    @Test fun uncertainFailureReleasesLaneButNeverReplaysWrite() = runBlocking<Unit> {
        val lane = AvatarWriteLane()
        var attempts = 0
        val result = runCatching { lane.run { attempts++; error("lost response") } }
        assertTrue(result.isFailure)
        assertEquals(1, attempts)
        assertEquals("new operation", lane.run { "new operation" })
        assertEquals(1, attempts)
    }
}
