package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test

class StreamResumePolicyTest {
    @Test fun noInitialOrUnknownCursorCanBeReposted() {
        for (cursor in listOf(null, "", "r", "r:", "other:1", "r:-1", "r:abc", "r:9223372036854775808")) {
            assertFalse(StreamResumePolicy.canResume("r", cursor, true, 0, 5))
        }
        assertFalse(StreamResumePolicy.canResume("", "r:1", true, 0, 5))
    }

    @Test fun cursorNeverMovesBackwardOrReplaysAlreadySeenFrame() {
        assertTrue(StreamResumePolicy.isNewerCursor("r", null, "r:1"))
        assertTrue(StreamResumePolicy.isNewerCursor("r", "r:1", "r:2"))
        assertFalse(StreamResumePolicy.isNewerCursor("r", "r:2", "r:2"))
        assertFalse(StreamResumePolicy.isNewerCursor("r", "r:2", "r:1"))
        assertFalse(StreamResumePolicy.isNewerCursor("r", "r:2", "other:9"))
    }

    @Test fun onlyMatchingValidatedCursorAndBudgetResume() {
        assertEquals("r:7", StreamResumePolicy.cursorFor("r", "r:7"))
        assertTrue(StreamResumePolicy.canResume("r", "r:7", true, 4, 5))
        assertFalse(StreamResumePolicy.canResume("r", "r:7", true, 5, 5))
        assertFalse(StreamResumePolicy.canResume("r", "r:7", false, 0, 5))
    }

    @Test fun explicitRunOrCursorConflictIsRejectedBeforeBinding() {
        assertNull(StreamResumePolicy.frameIdentity("run", "other:2", false, null))
        assertNull(StreamResumePolicy.frameIdentity("run", "run:2", true, "other"))
        assertNull(StreamResumePolicy.frameIdentity("", "run:1", true, "other"))
        assertNull(StreamResumePolicy.frameIdentity("", "malformed", false, null))
        assertNull(StreamResumePolicy.frameIdentity("", "run:bad", false, null))
        assertNull(StreamResumePolicy.frameIdentity("", "", false, null))
        assertNull(StreamResumePolicy.frameIdentity("", "run:1", true, null))
        assertNull(StreamResumePolicy.frameIdentity("", null, true, ""))
        assertEquals(StreamFrameIdentity("run", "run:1"),
            StreamResumePolicy.frameIdentity("", "run:1", true, "run"))
    }

    @Test fun knownRunIdlessTerminalAndTrulyLegacyFramesRemainValid() {
        assertEquals(StreamFrameIdentity("run", null),
            StreamResumePolicy.frameIdentity("run", null, true, "run"))
        assertEquals(StreamFrameIdentity("run", null),
            StreamResumePolicy.frameIdentity("run", null, false, null))
        assertEquals(StreamFrameIdentity("", null),
            StreamResumePolicy.frameIdentity("", null, false, null))
        assertNull(StreamResumePolicy.frameIdentity("run", null, true, "other"))
    }
}
