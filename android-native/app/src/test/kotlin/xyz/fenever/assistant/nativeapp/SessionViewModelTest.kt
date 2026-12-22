package xyz.fenever.assistant.nativeapp.ui

import androidx.lifecycle.ViewModelStore
import org.junit.Assert.*
import org.junit.Test

/** Real lifecycle store behavior, not a stand-in store or duplicate UI state. */
class SessionViewModelTest {
    @Test fun clearingStoreInvalidatesOldHostAndRemountsFresh() {
        val store = ViewModelStore()
        val first = SessionViewModel.obtain<String>(store, "owner", "server", "last")
        assertSame(first, SessionViewModel.obtain<String>(store, "owner", "server", "ignored"))
        var oldMessages by first.navigation.messages
        var oldSid by first.navigation.sessionId
        val ticket = first.navigation.beginRead("A")
        oldMessages = listOf("private")
        store.clear()
        assertFalse(first.navigation.current(ticket) { true })
        assertTrue(oldMessages.isEmpty())
        oldMessages = listOf("late")
        oldSid = "late"
        assertTrue(oldMessages.isEmpty())
        assertEquals("", oldSid)
        val freshStore = ViewModelStore()
        val fresh = SessionViewModel.obtain<String>(freshStore, "owner", "server", "last")
        assertNotSame(first, fresh)
        val newTicket = fresh.navigation.beginRead("A")
        assertTrue(fresh.navigation.current(newTicket) { true })
        assertFalse(first.navigation.current(ticket) { true })
        freshStore.clear()
    }

    @Test fun storeCannotBeReusedForOtherIdentity() {
        val store = ViewModelStore()
        SessionViewModel.obtain<String>(store, "a", "server", "first")
        assertThrows(IllegalStateException::class.java) {
            SessionViewModel.obtain<String>(store, "b", "server", "other")
        }
        assertThrows(IllegalStateException::class.java) {
            SessionViewModel.obtain<String>(store, "a", "different", "other")
        }
        store.clear()
    }
}
