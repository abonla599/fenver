package xyz.fenever.assistant.nativeapp.ui

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.RenewalIdentity

class ProviderRecordLoaderTest {
    private class Fixture {
        val mount = ProviderScopeKey("owner", "https://one.invalid", 2, true)
        val authority = ModelRecordAuthority(mount)
        var active: ProviderScopeKey? = mount
        var mounted = true
        var records = emptyMap<String, JsonObject>()
        var invalidations = 0
        var publications = 0
        val requests = mutableListOf<RenewalIdentity>()

        suspend fun load(fetch: suspend (RenewalIdentity) -> JsonObject) =
            loadFullProviderRecords(mount, authority, { mounted }, { active },
                recordsPresent = { records.isNotEmpty() },
                invalidateProviderRecords = {
                    invalidations++
                    authority.invalidate()
                    records = emptyMap()
                }, onPublished = { records = it; publications++ },
                fetch = { identity -> requests += identity; fetch(identity) })
    }

    private fun record(id: String, label: String, shared: Boolean = false) = buildJsonObject {
        put("id", id)
        put("label", label)
        put("shared", shared)
        put("base_url", "https://models.invalid")
        put("thinking_profile", "none")
    }
    private fun response(shared: List<JsonObject> = emptyList(), mine: List<JsonObject> = emptyList()) =
        buildJsonObject {
            put("shared", JsonArray(shared))
            put("mine", JsonArray(mine))
        }

    @Test fun fullRecordsRetainOnlyUnambiguousPersonalFieldsAndCapturedGeneration() = runBlocking {
        val f = Fixture()
        val global = record("shared", "global", true)
        val mine = record("mine", "personal")
        val collision = record("shared", "conflicting personal row")
        val malformed = buildJsonObject { put("id", "unknown"); put("shared", "false") }
        val data = buildJsonObject {
            put("shared", JsonArray(listOf(global, record("", "missing id"), JsonPrimitive("ignored"))))
            put("mine", JsonArray(listOf(mine, collision, malformed,
                record("shared-in-mine", "shared", true),
                record("duplicate", "one"), record("duplicate", "two"))))
        }
        f.load { data }
        assertEquals(listOf(RenewalIdentity("owner", "https://one.invalid", 2)), f.requests)
        assertEquals(mapOf("mine" to mine), f.records)
        assertTrue(f.authority.provenFor(f.mount))
        assertEquals(1, f.publications)
        assertEquals(0, f.invalidations)
    }

    @Test fun laterReadWinsOlderResponseCannotOverwriteProvenRecords() = runBlocking {
        val f = Fixture()
        val waiting = CompletableDeferred<JsonObject>()
        val old = launch(start = CoroutineStart.UNDISPATCHED) { f.load { waiting.await() } }
        val newest = record("new", "new")
        f.load { response(mine = listOf(newest)) }
        waiting.complete(response(mine = listOf(record("old", "old"))))
        old.join()
        assertEquals(mapOf("new" to newest), f.records)
        assertEquals(1, f.publications)
        assertEquals(2, f.requests.size)
        assertTrue(f.authority.provenFor(f.mount))
    }

    @Test fun sameScopeFailurePreservesProvenCacheButNewRoleInvalidatesBeforeRead() = runBlocking {
        val f = Fixture()
        val previous = record("personal", "prior")
        f.load { response(mine = listOf(previous)) }
        f.load { error("offline") }
        assertEquals(mapOf("personal" to previous), f.records)
        assertTrue(f.authority.provenFor(f.mount))
        assertEquals(0, f.invalidations)
        f.active = f.mount.copy(admin = false)
        f.load {
            assertTrue(f.records.isEmpty())
            assertFalse(f.authority.provenFor(f.active))
            error("offline")
        }
        assertEquals(1, f.invalidations)
        assertTrue(f.records.isEmpty())
        assertFalse(f.authority.provenFor(f.active))
        val member = record("mine", "personal")
        f.load { response(mine = listOf(member)) }
        assertEquals(mapOf("mine" to member), f.records)
        assertTrue(f.authority.provenFor(f.active))
        assertFalse(f.authority.provenFor(f.mount))
    }

    @Test fun changedOwnerServerGenerationAndUnmountCannotDispatchRead() = runBlocking {
        val scope = Fixture().mount
        for (changed in listOf(scope.copy(owner = "other"), scope.copy(server = "other"),
            scope.copy(generation = 3), null)) {
            val f = Fixture()
            f.active = changed
            f.load { error("must not fetch") }
            assertTrue(f.requests.isEmpty())
            assertEquals(0, f.publications)
        }
        val detached = Fixture().apply { mounted = false; authority.dispose() }
        detached.load { error("must not fetch") }
        assertTrue(detached.requests.isEmpty())
    }

    @Test fun changedRoleOrGenerationOrInvalidatedReadCannotPublish() = runBlocking {
        val f = Fixture()
        f.load {
            f.active = f.mount.copy(admin = false)
            response(shared = listOf(record("old", "old")))
        }
        assertTrue(f.records.isEmpty())
        assertFalse(f.authority.provenFor(f.active))
        val other = Fixture()
        other.load {
            other.active = other.mount.copy(generation = 3)
            response(mine = listOf(record("old", "old")))
        }
        val reset = Fixture()
        reset.load {
            reset.authority.invalidate()
            response(mine = listOf(record("old", "old")))
        }
        val detached = Fixture()
        detached.load {
            detached.mounted = false
            detached.authority.dispose()
            response(mine = listOf(record("old", "old")))
        }
        for (stale in listOf(other, reset, detached)) {
            assertEquals(0, stale.publications)
            assertTrue(stale.records.isEmpty())
        }
    }

    @Test fun cancellationPropagatesWithoutPublishingOrDiscardingSameScopeCache() = runBlocking {
        val f = Fixture()
        val record = record("old", "old")
        f.load { response(mine = listOf(record)) }
        try {
            f.load { throw CancellationException("cancel") }
            fail("must propagate cancellation")
        } catch (_: CancellationException) {
            assertEquals(mapOf("old" to record), f.records)
            assertTrue(f.authority.provenFor(f.mount))
            assertEquals(1, f.publications)
            assertEquals(0, f.invalidations)
        }
    }
}
