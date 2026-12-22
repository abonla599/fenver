package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.RenewalIdentity

class AuthFormAuthorityTest {
    private val anonymous = RenewalIdentity("", "https://one.invalid", 1)
    private val auth = AuthFormAuthority(anonymous)

    @Test fun anonymousLeaseAndSingleRequest() {
        val lease = auth.begin(anonymous)!!
        assertTrue(auth.current(lease,anonymous))
        assertNull(auth.begin(anonymous))
        assertTrue(auth.finish(lease))
        assertNotNull(auth.begin(anonymous))
    }
    @Test fun lateResponseOtherOriginOwnerOrSameUidGenerationDenied() {
        val lease = auth.begin(anonymous)!!
        assertFalse(auth.current(lease,anonymous.copy(server="https://other.invalid")))
        assertFalse(auth.current(lease,anonymous.copy(owner="other")))
        assertFalse(auth.current(lease,anonymous.copy(generation=2)))
    }
    @Test fun backInvalidatesAcceptanceAndKeepsSlotUntilExactFinish() {
        val reset = auth.begin(anonymous)!!
        auth.invalidate()
        assertFalse(auth.current(reset,anonymous))
        assertNull(auth.begin(anonymous))
        assertTrue(auth.finish(reset))
        val login = auth.begin(anonymous)!!
        assertFalse(auth.finish(reset))
        assertTrue(auth.current(login,anonymous))
    }
    @Test fun explicitIdleServerRebindOnly() {
        val prior = auth.begin(anonymous)!!
        val next = anonymous.copy(server="https://other.invalid", generation=2)
        assertFalse(auth.rebind(anonymous,next))
        auth.finish(prior)
        assertTrue(auth.rebind(anonymous,next))
        assertNull(auth.begin(anonymous))
        assertNotNull(auth.begin(next))
    }
    @Test fun disposalAndNewMountRejectOldLease() {
        val prior = auth.begin(anonymous)!!
        auth.dispose()
        assertFalse(auth.current(prior,anonymous))
        assertNull(auth.begin(anonymous))
        val next = AuthFormAuthority(anonymous)
        next.begin(anonymous)
        assertFalse(next.current(prior,anonymous))
    }
    @Test fun staleResetCannotAuthorizeAutoLogin() {
        val reset = auth.begin(anonymous)!!
        var followup = 0
        if (auth.current(reset,anonymous.copy(generation=3))) followup++
        auth.invalidate()
        if (auth.current(reset,anonymous)) followup++
        assertEquals(0,followup)
    }
}
