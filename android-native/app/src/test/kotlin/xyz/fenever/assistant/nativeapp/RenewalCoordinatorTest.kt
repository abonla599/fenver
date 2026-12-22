package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test
import java.util.concurrent.CancellationException
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference
import kotlin.concurrent.thread

class RenewalCoordinatorTest {
    private class Store : RenewalStore {
        var identity = RenewalIdentity("A", "https://a.invalid", 1)
        var token = "fake-A"
        var deviceSecret = "fake-A-secret"
        var commits = 0
        var drops = 0
        fun scope() = RenewalScope(identity, token)
        override fun current(scope: RenewalScope) = scope.identity == identity && scope.token == token
        override fun secret(scope: RenewalScope): String? = if (current(scope)) deviceSecret else null
        override fun commit(scope: RenewalScope, token: String, oldSecret: String?, newSecret: String?): RenewalScope? {
            if (!current(scope) || oldSecret != null && deviceSecret != oldSecret) return null
            this.token = token
            if (newSecret != null) deviceSecret = newSecret
            commits++
            return scope()
        }
        override fun dropExpiredSecret(scope: RenewalScope, oldSecret: String) {
            if (current(scope) && deviceSecret == oldSecret) { deviceSecret = ""; drops++ }
        }
        fun switch(owner: String = "B", origin: String = "https://b.invalid") {
            identity = RenewalIdentity(owner, origin, identity.generation + 1)
            token = "fake-new-token"
            deviceSecret = "fake-new-secret"
        }
    }

    private class Fixture {
        val store = Store()
        var clock = 100L
        var calls = 0
        var answer: (RenewalScope, String?) -> RenewalReply = { _, _ ->
            RenewalReply(200, "fresh-token", "fresh-secret", "999999")
        }
        val coordinator = RenewalCoordinator(store, RenewalExchange { scope, secret ->
            calls++
            answer(scope, secret)
        }) { clock }
        fun due(scope: RenewalScope = store.scope()) = coordinator.noteExpiry(scope, "1", 200)
    }

    @Test fun delayedRenewDoesNotOverwriteNewIdentityOrExpiry() {
        val f = Fixture()
        val a = f.store.scope()
        f.due(a)
        f.answer = { scope, secret ->
            assertSame(a, scope); assertNull(secret)
            f.store.switch()
            RenewalReply(200, "old-A-response", expires = "1")
        }
        f.coordinator.renewIfDue(a)
        assertEquals("fake-new-token", f.store.token)
        assertEquals(0, f.store.commits)
        f.coordinator.renewIfDue(f.store.scope())
        assertEquals(1, f.calls) // old expiry must not make B due
    }

    @Test fun reauthAnd410NeverMutateNewOriginEvenSameUid() {
        for (code in listOf(200, 410)) {
            val f = Fixture()
            val a = f.store.scope()
            f.answer = { scope, secret ->
                assertSame(a, scope); assertEquals("fake-A-secret", secret)
                f.store.switch("A")
                RenewalReply(code, "old-A-response", "old-A-secret")
            }
            assertEquals(ReauthOutcome.Stale, f.coordinator.reauth(a))
            assertEquals("fake-new-token", f.store.token)
            assertEquals("fake-new-secret", f.store.deviceSecret)
            assertEquals(0, f.store.commits)
            assertEquals(0, f.store.drops)
        }
    }

    @Test fun abaIdentityGenerationInvalidatesOldResponse() {
        val f = Fixture()
        val a = f.store.scope()
        f.due(a)
        f.answer = { _, _ ->
            f.store.switch(); f.store.switch("A", a.identity.server)
            f.store.token = a.token
            RenewalReply(200, "stale")
        }
        f.coordinator.renewIfDue(a)
        assertEquals(a.token, f.store.token)
        assertEquals(0, f.store.commits)
    }

    @Test fun sameScopeRenewAndReauthRotateOnlyTheirOwnCredentials() {
        val f = Fixture()
        val a = f.store.scope()
        f.due(a)
        f.coordinator.renewIfDue(a)
        assertEquals("fresh-token", f.store.token)
        assertEquals("fake-A-secret", f.store.deviceSecret)
        val current = f.store.scope()
        f.answer = { scope, secret ->
            assertEquals(current.token, scope.token)
            assertEquals("fake-A-secret", secret)
            RenewalReply(200, "fresh-reauth-token", "rotated-secret", "999999")
        }
        val fresh = f.coordinator.reauth(current) as ReauthOutcome.Recovered
        assertEquals(current.identity, fresh.scope.identity)
        assertEquals("fresh-reauth-token", f.store.token)
        assertEquals("rotated-secret", f.store.deviceSecret)
        assertEquals(2, f.store.commits)
    }

    @Test fun unknownExpiryStreamsAndCooldownPreventExtraCalls() {
        val f = Fixture()
        val a = f.store.scope()
        f.coordinator.renewIfDue(a)
        f.coordinator.noteExpiry(a, "1", 429)
        f.coordinator.renewIfDue(a)
        f.coordinator.noteExpiry(a, (RenewalCoordinator.THRESHOLD_SECONDS+1).toString(), 200)
        f.coordinator.renewIfDue(a)
        f.due(a)
        assertTrue(f.coordinator.streamOpen(a))
        f.coordinator.renewIfDue(a)
        assertEquals(0, f.calls)
        f.coordinator.streamClose(a)
        f.answer = { _, _ -> RenewalReply(503) }
        f.coordinator.renewIfDue(a)
        f.coordinator.renewIfDue(a)
        assertEquals(1, f.calls)
        f.clock += RenewalCoordinator.COOLDOWN_MS
        f.coordinator.renewIfDue(a)
        assertEquals(2, f.calls)
    }

    @Test fun noSecretPartialReauthAndDefinitive410AreSafe() {
        val f = Fixture()
        val a = f.store.scope()
        f.store.deviceSecret = ""
        assertEquals(ReauthOutcome.Terminal, f.coordinator.reauth(a)); assertEquals(0, f.calls)
        f.store.deviceSecret = "old"
        f.answer = { _, _ -> RenewalReply(200, "new", "") }
        assertEquals(ReauthOutcome.RetryLater, f.coordinator.reauth(a))
        assertEquals("fake-A", f.store.token)
        assertEquals("old", f.store.deviceSecret)
        f.clock += RenewalCoordinator.COOLDOWN_MS
        f.answer = { _, _ -> RenewalReply(410) }
        assertEquals(ReauthOutcome.Terminal, f.coordinator.reauth(a))
        assertEquals("", f.store.deviceSecret)
        assertEquals(1, f.store.drops)
    }

    @Test fun nestedAttemptIsSingleFlightAndCancellationPropagates() {
        val f = Fixture()
        val a = f.store.scope()
        f.due(a)
        f.answer = { _, _ ->
            assertEquals(ReauthOutcome.RetryLater, f.coordinator.reauth(a))
            f.coordinator.renewIfDue(a)
            throw CancellationException("fixture")
        }
        try { f.coordinator.renewIfDue(a); fail("expected cancellation") }
        catch (_: CancellationException) {}
        assertEquals(1, f.calls)
        f.clock += RenewalCoordinator.COOLDOWN_MS
        f.answer = { _, _ -> RenewalReply(200, "rotated") }
        f.coordinator.renewIfDue(a)
        assertEquals(2, f.calls)
        assertEquals("rotated", f.store.token)
    }

    @Test fun twoConcurrent401sDoNotTurnInFlightRecoveryIntoLogout() {
        val f = Fixture()
        val a = f.store.scope()
        val entered = CountDownLatch(1)
        val release = CountDownLatch(1)
        val outcome = AtomicReference<ReauthOutcome>()
        f.answer = { _, _ ->
            entered.countDown()
            check(release.await(2, TimeUnit.SECONDS))
            RenewalReply(200, "fresh-token", "fresh-secret", "999999")
        }
        val first = thread(start = true) { outcome.set(f.coordinator.reauth(a)) }
        try {
            assertTrue(entered.await(2, TimeUnit.SECONDS))
            assertEquals(ReauthOutcome.RetryLater, f.coordinator.reauth(a))
            assertEquals(1, f.calls)
            assertEquals("fake-A", f.store.token)
        } finally {
            release.countDown()
            first.join(2000)
        }
        assertFalse(first.isAlive)
        assertTrue(outcome.get() is ReauthOutcome.Recovered)
        assertEquals("fresh-token", f.store.token)
        assertEquals("fresh-secret", f.store.deviceSecret)
        assertEquals(ReauthOutcome.Stale, f.coordinator.reauth(a))
        assertEquals(1, f.calls)
    }

    @Test fun uncertainTransportAndCooldownAreNotTerminal() {
        val f = Fixture()
        val a = f.store.scope()
        f.answer = { _, _ -> throw java.io.IOException("fixture") }
        assertEquals(ReauthOutcome.RetryLater, f.coordinator.reauth(a))
        assertEquals(ReauthOutcome.RetryLater, f.coordinator.reauth(a))
        assertEquals(1, f.calls)
        f.clock += RenewalCoordinator.COOLDOWN_MS
        f.answer = { _, _ -> RenewalReply(429) }
        assertEquals(ReauthOutcome.RetryLater, f.coordinator.reauth(a))
        assertEquals("fake-A", f.store.token)
        f.clock += RenewalCoordinator.COOLDOWN_MS
        f.answer = { _, _ -> RenewalReply(401) }
        assertEquals(ReauthOutcome.Terminal, f.coordinator.reauth(a))
        assertEquals(3, f.calls)
    }

    @Test fun oldScopeStreamCloseNeverReleasesNewScopeLease() {
        val f = Fixture()
        val a = f.store.scope()
        f.due(a)
        assertTrue(f.coordinator.streamOpen(a))
        f.store.switch()
        val b = f.store.scope()
        f.due(b)
        assertTrue(f.coordinator.streamOpen(b))
        f.coordinator.streamClose(a)
        f.coordinator.renewIfDue(a)
        f.coordinator.renewIfDue(b)
        assertEquals(0, f.calls)
        f.coordinator.streamClose(b)
        f.coordinator.renewIfDue(b)
        assertEquals(1, f.calls)
    }

    @Test fun staleCaptureCannotOpenLease() {
        val f = Fixture()
        val a = f.store.scope()
        f.store.switch()
        assertFalse(f.coordinator.streamOpen(a))
        val b = f.store.scope()
        f.due(b)
        f.coordinator.renewIfDue(b)
        assertEquals(1, f.calls)
    }
}
