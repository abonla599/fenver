package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test

class ReminderPolicyTest {
    private val origin = RenewalIdentity("owner", "https://one.invalid", 1)

    @Test fun mountedOwnerGenerationAndServerMustAllMatch() {
        val page = ReminderPageAuthority(origin)
        assertTrue(page.current(origin,"owner"))
        assertFalse(page.current(origin,"other"))
        assertFalse(page.current(origin,null))
        assertFalse(page.current(origin.copy(owner="other"),"owner"))
        assertFalse(page.current(origin.copy(server="https://other.invalid"),"owner"))
        assertFalse(page.current(origin.copy(generation=2),"owner"))
        page.dispose()
        assertFalse(page.current(origin,"owner"))
    }
    @Test fun exactAndOrdinarySchedulingEachDispatchOnce() {
        var exact = 0; var inexact = 0
        assertTrue(scheduleReminderAlarm(true,{exact++},{inexact++}))
        assertEquals(1,exact); assertEquals(0,inexact)
        assertTrue(scheduleReminderAlarm(false,{exact++},{inexact++}))
        assertEquals(1,exact); assertEquals(1,inexact)
    }
    @Test fun permissionRaceFallsBackOnceButOtherFailuresDoNotReplay() {
        var exact = 0; var inexact = 0
        assertTrue(scheduleReminderAlarm(true,{exact++; throw SecurityException("revoked")},{inexact++}))
        assertEquals(1,exact); assertEquals(1,inexact)
        assertFalse(scheduleReminderAlarm(true,{exact++; throw IllegalStateException("ambiguous")},{inexact++}))
        assertEquals(2,exact); assertEquals(1,inexact)
    }
    @Test fun failedInexactDoesNotReportSuccess() {
        var calls=0
        assertFalse(scheduleReminderAlarm(false,{ fail("not exact") },{calls++; throw SecurityException()}))
        assertEquals(1,calls)
    }
    @Test fun permissionMasterAndChannelAllRequired() {
        for (runtime in listOf(false,true)) for (manager in listOf(false,true)) for (channel in listOf(false,true))
            assertEquals(runtime && manager && channel, reminderNotificationAllowed(runtime,manager,channel))
    }
}
