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
            lane.run("a") {
                events += "first PUT"
                firstMayFinish.await()
                events += "first response"
            }
        }
        val second = launch(start = CoroutineStart.UNDISPATCHED) {
            lane.run("a") { events += "next mount PUT" }
        }
        val cancelled = launch(start = CoroutineStart.UNDISPATCHED) {
            lane.run("a") { events += "retired mount PUT" }
        }
        assertEquals(listOf("first PUT"), events)
        cancelled.cancelAndJoin()
        firstMayFinish.complete(Unit)
        first.join()
        second.join()
        assertEquals(listOf("first PUT", "first response", "next mount PUT"), events)
    }

    @Test fun differentOwnerCanSaveWhileOldOwnerResponseIsPending() = runBlocking<Unit> {
        val lane = AvatarWriteLane()
        val firstMayFinish = CompletableDeferred<Unit>()
        val events = mutableListOf<String>()
        val first = launch(start = CoroutineStart.UNDISPATCHED) {
            lane.run("a") {
                events += "owner A PUT"
                firstMayFinish.await()
                events += "owner A response"
            }
        }
        val newOwner = launch(start = CoroutineStart.UNDISPATCHED) {
            lane.run("b") { events += "owner B PUT" }
        }
        try {
            assertEquals(listOf("owner A PUT", "owner B PUT"), events)
        } finally {
            firstMayFinish.complete(Unit)
            first.join()
            newOwner.join()
        }
        assertEquals(listOf("owner A PUT", "owner B PUT", "owner A response"), events)
    }

    @Test fun cancellingAnOwnerWaiterDoesNotRetireItsInFlightLane() = runBlocking<Unit> {
        val lane = AvatarWriteLane()
        val firstMayFinish = CompletableDeferred<Unit>()
        val events = mutableListOf<String>()
        val first = launch(start = CoroutineStart.UNDISPATCHED) {
            lane.run("a") {
                events += "first A PUT"
                firstMayFinish.await()
                events += "first A response"
            }
        }
        val cancelled = launch(start = CoroutineStart.UNDISPATCHED) {
            lane.run("a") { events += "retired A PUT" }
        }
        cancelled.cancelAndJoin()
        val next = launch(start = CoroutineStart.UNDISPATCHED) {
            lane.run("a") { events += "next A PUT" }
        }
        val other = launch(start = CoroutineStart.UNDISPATCHED) {
            lane.run("b") { events += "B PUT" }
        }
        try {
            assertTrue(other.isCompleted)
            assertEquals(listOf("first A PUT", "B PUT"), events)
        } finally {
            firstMayFinish.complete(Unit)
            first.join()
            next.join()
        }
        assertEquals(listOf("first A PUT", "B PUT", "first A response", "next A PUT"), events)
        assertEquals("completed", lane.run("b") { "completed" })
    }

    @Test fun uncertainFailureReleasesLaneButNeverReplaysWrite() = runBlocking<Unit> {
        val lane = AvatarWriteLane()
        var attempts = 0
        val result = runCatching { lane.run("a") { attempts++; error("lost response") } }
        assertTrue(result.isFailure)
        assertEquals(1, attempts)
        assertEquals("new operation", lane.run("a") { "new operation" })
        assertEquals(1, attempts)
    }
}
