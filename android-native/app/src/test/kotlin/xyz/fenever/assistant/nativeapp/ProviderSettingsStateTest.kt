package xyz.fenever.assistant.nativeapp

import kotlin.coroutines.*
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.*

class ProviderSettingsStateTest {
    private val a = ProviderScopeKey("a", "https://one.invalid", 1, false)
    private val newA = a.copy(generation = 3)
    private class Run<T>(block: suspend () -> T) {
        private var result: Result<T>? = null
        init { block.startCoroutine(object : Continuation<T> {
            override val context = EmptyCoroutineContext
            override fun resumeWith(result: Result<T>) { this@Run.result = result }
        }) }
        fun value(): T = requireNotNull(result).getOrThrow()
    }
    @Test fun readCycleDropsOldResponseAndDoesNotDispatchStaleRead() {
        val cycle = ProviderReadCycle(a); val old = cycle.begin(a)!!
        var scope: ProviderScopeKey? = a
        var calls = 0; lateinit var delayed: Continuation<String>
        val repo = ProviderReadRepository<String> { calls++; suspendCoroutine { delayed = it } }
        val result = Run { repo.read(old) { cycle.current(it, scope) } }
        val newer = cycle.begin(a)!!
        delayed.resume("old fake catalog")
        assertNull(result.value()); assertTrue(cycle.current(newer, a)); assertEquals(1, calls)
        scope = newA
        assertNull(Run { repo.read(newer) { cycle.current(it, scope) } }.value()); assertEquals(1, calls)
        cycle.dispose(); scope = a; assertNull(cycle.begin(a)); assertFalse(cycle.current(newer,a))
    }
    @Test fun cacheLoadedEmptyAndScopeGenerationOriginRoleIsolation() {
        val cache = ScopedProviderCatalog<String,String>(); val cycle=ProviderReadCycle(a); cache.adopt(a)
        val t=cycle.begin(a)!!; assertTrue(cache.begin(t,a))
        assertTrue(cache.publish(t, ProviderCatalogSnapshot(), a)); assertTrue(cache.snapshot(a).loaded)
        assertTrue(cache.snapshot(a).shared.isEmpty()); cache.adopt(a); assertTrue(cache.snapshot(a).loaded)
        val late=cycle.begin(a)!!; cache.begin(late,a)
        for(other in listOf(newA, a.copy(server="https://two.invalid"), a.copy(admin=true), a.copy(owner="b"))) {
            assertFalse(cache.snapshot(other).loaded)
            assertFalse(cache.begin(late,other))
            assertFalse(cache.publish(late, ProviderCatalogSnapshot(shared=listOf("old")), other))
        }
        cache.adopt(newA); assertFalse(cache.snapshot(newA).loaded)
        assertFalse(cache.publish(late, ProviderCatalogSnapshot(), newA)); assertFalse(cache.snapshot(a).loaded)
    }
    @Test fun newestCatalogWinsAndFailedReadKeepsWarmListWithoutAliasing() {
        val cache=ScopedProviderCatalog<String,String>(); val cycle=ProviderReadCycle(a); cache.adopt(a)
        val old=cycle.begin(a)!!;cache.begin(old,a);val newer=cycle.begin(a)!!;cache.begin(newer,a)
        val list=mutableListOf("shared-fake")
        val snap=ProviderCatalogSnapshot(shared=list,mine=listOf("private-fake"),myDefault="private-fake",presets=listOf("preset-fake"))
        assertTrue(cache.publish(newer,snap,a));list.add("bad mutation")
        assertFalse(cache.publish(old,ProviderCatalogSnapshot(),a));assertEquals(listOf("shared-fake"),cache.snapshot(a).shared)
        assertEquals("private-fake",cache.snapshot(a).myDefault)
        val fail=cycle.begin(a)!!;cache.begin(fail,a); val repo=ProviderReadRepository<String>{error("fake failure")}
        assertThrows(IllegalStateException::class.java){Run{repo.read(fail){cycle.current(it,a)}}.value()}
        assertTrue(cache.snapshot(a).loaded); assertEquals(listOf("preset-fake"),cache.snapshot(a).presets)
    }
    @Test fun warmSnapshotRequiresOriginOwnerRoleButRetagsCurrentGeneration() {
        assertTrue(canWarmProviderSnapshot(a.owner,a.server,a.admin,a))
        assertTrue(canWarmProviderSnapshot(a.owner,a.server,a.admin,newA))
        assertFalse(canWarmProviderSnapshot(a.owner,"",a.admin,a))
        assertFalse(canWarmProviderSnapshot(a.owner,a.server,null,a))
        assertFalse(canWarmProviderSnapshot(a.owner,"https://two.invalid",a.admin,a))
        assertFalse(canWarmProviderSnapshot("b",a.server,a.admin,a))
        assertFalse(canWarmProviderSnapshot(a.owner,a.server,true,a))
        assertFalse(canWarmProviderSnapshot(a.owner,a.server,a.admin,null))
        assertNotEquals(a,newA)
    }
    @Test fun roleChangeCanRefreshWithinMountButNeverRebindOldGenerationOrOrigin() {
        assertTrue(a.copy(admin = true).sameMountAs(a))
        assertFalse(newA.sameMountAs(a))
        assertFalse(a.copy(server = "https://two.invalid").sameMountAs(a))
        assertFalse(a.copy(owner = "b").sameMountAs(a))
        assertFalse(a.sameMountAs(null))
    }
}
