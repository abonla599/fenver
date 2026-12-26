package xyz.fenever.assistant.nativeapp.ui

import java.util.concurrent.CancellationException
import kotlin.coroutines.*
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.RenewalIdentity

class AccountPageAuthorityTest {
    private val identity = RenewalIdentity("a", "https://one.invalid", 1)
    private val a = LocalAccountRef("a", "first")
    private val b = LocalAccountRef("b", "other")
    private val authority = AccountPageAuthority(identity)
    private var active = identity
    private var rows = listOf(a,b)
    private var callbacks = 0
    private var revokes = 0
    private var pending: Continuation<Unit>? = null
    private var outcome: Result<Boolean>? = null
    private fun current() = authority.matches(active, a, rows, true)
    private fun start(revoke: suspend () -> Unit = { suspendCoroutine<Unit> { pending = it } }) {
        check(authority.claimLogout(active,a))
        val block: suspend () -> Boolean = {
            revokeThenForgetAccount(::current, { revokes++; revoke() }, {
                if (!current()) false else { rows = rows.filterNot { it == a }; callbacks++; true }
            })
        }
        block.startCoroutine(object : Continuation<Boolean> {
            override val context = EmptyCoroutineContext
            override fun resumeWith(result: Result<Boolean>) { outcome = result; authority.finishLogout() }
        })
    }
    @Test fun offlineLogoutOnlyOriginalAccount() {
        start { throw IllegalStateException("offline") }
        assertTrue(outcome!!.getOrThrow()); assertEquals(listOf(b), rows)
        assertEquals(1, revokes); assertEquals(1, callbacks)
    }
    @Test fun accountSwitchDuringRevokeCannotDropOrPublish() {
        start(); active = identity.copy(owner = "b", generation = 2)
        pending!!.resume(Unit)
        assertFalse(outcome!!.getOrThrow()); assertEquals(listOf(a,b), rows); assertEquals(0, callbacks)
    }
    @Test fun sameUidReloginCannotDropReplacement() {
        start(); val replaced = a.copy(addedAt = "new")
        rows = listOf(replaced,b); active = identity.copy(generation = 2)
        pending!!.resume(Unit)
        assertFalse(outcome!!.getOrThrow()); assertEquals(listOf(replaced,b), rows); assertEquals(0, callbacks)
    }
    @Test fun detachedMountCannotPublish() {
        start(); authority.dispose(); pending!!.resume(Unit)
        assertFalse(outcome!!.getOrThrow()); assertEquals(listOf(a,b), rows)
    }
    @Test fun cancellationIsNotOfflineFailure() {
        start(); pending!!.resumeWithException(CancellationException("closed"))
        assertTrue(outcome!!.exceptionOrNull() is CancellationException); assertEquals(listOf(a,b), rows)
    }
    @Test fun duplicatePendingCannotRevokeAgain() {
        start(); assertFalse(authority.claimLogout(active,a)); pending!!.resume(Unit)
        assertEquals(1, revokes); assertEquals(1,callbacks)
    }
    @Test fun onlyExactNoncurrentRowCanBeRemovedOrSwitched() {
        assertTrue(authority.matches(identity,b,rows,false))
        assertFalse(authority.matches(identity,a,rows,false))
        assertFalse(authority.matches(identity,b,listOf(a,b.copy(addedAt="replacement")),false))
        assertFalse(authority.matches(identity,b,listOf(a),false))
        assertFalse(authority.matches(identity.copy(owner="b"),b,rows,false))
    }
    @Test fun noncurrentRemovalNeedsOneExactConfirmation() {
        val forged = AccountRemovalConfirmation(b, "合成乙")
        assertFalse(authority.claimRemoval(identity, forged, rows))
        val offered = authority.requestRemoval(identity, b, rows, "合成乙")!!
        assertEquals(b, offered.target)
        assertEquals("合成乙", offered.displayName)
        assertNull(authority.requestRemoval(identity, b, rows, "合成乙"))
        assertFalse(authority.claimRemoval(identity, forged, rows))
        assertTrue(authority.claimRemoval(identity, offered, rows))
        assertFalse(authority.claimRemoval(identity, offered, rows))
    }

    @Test fun dismissedRemovalCannotBeReusedForReopenedDialog() {
        val first = authority.requestRemoval(identity, b, rows, "合成乙")!!
        authority.dismissRemoval(first)
        assertFalse(authority.claimRemoval(identity, first, rows))
        val second = authority.requestRemoval(identity, b, rows, "合成乙")!!
        authority.dismissRemoval(first)
        assertFalse(authority.claimRemoval(identity, first, rows))
        assertTrue(authority.claimRemoval(identity, second, rows))
    }

    @Test fun removalCannotTargetCurrentAccountOrStaleHost() {
        assertNull(authority.requestRemoval(identity, a, rows, "合成甲"))
        assertNull(authority.requestRemoval(identity.copy(server = "https://two.invalid"), b, rows, "合成乙"))
        assertNull(authority.requestRemoval(identity, b, listOf(a), "合成乙"))
        assertNull(authority.requestRemoval(identity, b, rows, ""))
    }

    @Test fun targetReloginOrIdentityChangeInvalidatesConfirmation() {
        val old = authority.requestRemoval(identity, b, rows, "合成乙")!!
        val replacement = b.copy(addedAt = "new")
        assertFalse(authority.claimRemoval(identity, old, listOf(a, replacement)))
        assertFalse(authority.claimRemoval(identity, old, rows))
        val second = authority.requestRemoval(identity, b, rows, "合成乙")!!
        assertFalse(authority.claimRemoval(identity.copy(generation = 2), second, rows))
        assertFalse(authority.claimRemoval(identity, second, rows))
    }

    @Test fun switchingToTargetInvalidatesConfirmation() {
        val offered = authority.requestRemoval(identity, b, rows, "合成乙")!!
        assertFalse(authority.claimRemoval(identity.copy(owner = "b", generation = 2), offered, rows))
        assertFalse(authority.claimRemoval(identity, offered, rows))
    }

    @Test fun disposedRemovalCannotBeClaimedOrReopened() {
        val offered = authority.requestRemoval(identity, b, rows, "合成乙")!!
        authority.dispose()
        assertFalse(authority.claimRemoval(identity, offered, rows))
        assertNull(authority.requestRemoval(identity, b, rows, "合成乙"))
    }

    @Test fun staleOriginCannotInitiateLogout() {
        active = identity.copy(server="https://other.invalid")
        assertFalse(authority.claimLogout(active,a)); assertEquals(0,revokes)
    }
}
