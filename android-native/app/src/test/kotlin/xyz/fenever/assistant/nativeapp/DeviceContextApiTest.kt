package xyz.fenever.assistant.nativeapp

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.async
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.core.DeviceContextPayload

class DeviceContextApiTest {
    private class Fixture {
        val identity = RenewalIdentity("owner", "https://fixture.invalid", 1)
        val scope = MessageScope(identity.owner, identity.server, RenewalScope(identity, "not-a-real-token"))
        var activeIdentity = identity
        var credentialsCurrent = true
        var now = 100L
        val consent = DeviceContextConsent(scope, "fixture-device-id-01", { s ->
            s === scope && activeIdentity == identity && credentialsCurrent
        }, { now })
        val node = DeviceContextPayload.Node().apply { text = "ordinary visible text" }
        fun preview(permission: String = "accessibility") = consent.prepare(1, "a.b", "Window", permission, listOf(node))
        fun approved(): DeviceContextConsent.ShareLease {
            assertTrue(consent.optIn(true))
            return consent.confirm(preview()!!, true)!!
        }
    }
    private val ref = "a".repeat(43)
    private fun response(ref: String = this.ref) = "{\"ok\":true,\"ttl_seconds\":300,\"context_ref\":\"$ref\"}"

    @Test fun defaultOffExactPreviewAndConsentOnce() = runBlocking {
        val f = Fixture()
        var calls = 0
        var bodySent: String? = null
        val api = DeviceContextApi(Json) { path, body, method, scope, deviceId, current ->
            calls++
            assertEquals("/v1/device/context", path)
            assertEquals("POST", method)
            assertNull(deviceId)
            assertSame(f.scope, scope)
            assertTrue(current())
            bodySent = body
            PrivateDeviceResponse(response(), "no-store")
        }
        assertNull(f.preview())
        assertFalse(f.consent.optIn(false))
        assertNull(f.preview())
        assertTrue(f.consent.optIn(true))
        assertNull(f.preview("notification"))
        val cancelled = f.preview()!!
        assertNull(f.consent.confirm(cancelled, false))
        assertNull(f.consent.confirm(cancelled, true))
        val old = f.preview()!!
        val preview = f.preview()!!
        assertNull(f.consent.confirm(old, true))
        assertEquals(0, calls)
        f.node.text = "later unseen screen data"
        val lease = f.consent.confirm(preview, true)!!
        assertNull(f.consent.confirm(preview, true))
        val receipt = api.upload(f.consent, lease)!!
        assertEquals(preview.json, bodySent)
        assertTrue(bodySent!!.contains("ordinary visible text"))
        assertFalse(bodySent!!.contains("later unseen"))
        assertEquals(ref, receipt.contextRef)
        assertTrue(f.consent.receiptCurrent(receipt))
        assertNull(f.consent.claimPrivateReceipt(receipt, PrivateDeviceProvider("p", "m", "name"))) // legacy unbound metadata grant cannot dispatch
        assertNull(api.upload(f.consent, lease))
        assertEquals(1, calls)
        f.now += 300_000
        assertFalse(f.consent.receiptCurrent(receipt))
    }

    @Test fun staleIdentityOrGenerationOrTokenBeforeConfirmationNeverUploads() = runBlocking {
        for (change in listOf("owner", "server", "generation", "token", "expiry", "disable")) {
            val f = Fixture()
            val approved = f.approved()
            when (change) {
                "owner" -> f.activeIdentity = f.identity.copy(owner = "other")
                "server" -> f.activeIdentity = f.identity.copy(server = "https://other.invalid")
                "generation" -> f.activeIdentity = f.identity.copy(generation = 2)
                "token" -> f.credentialsCurrent = false
                "expiry" -> f.now += 300_000
                "disable" -> f.consent.disable()
            }
            val api = DeviceContextApi(Json) { _, _, _, _, _, _ -> error("stale $change reached transport") }
            assertNull(change, api.upload(f.consent, approved))
        }
    }

    @Test fun disableDuringPostCannotReviveReceiptOrStartSecondUploadOrRaceRevoke() = runBlocking {
        val f = Fixture()
        val lease = f.approved()
        val arrived = CompletableDeferred<Unit>()
        val finish = CompletableDeferred<Unit>()
        var calls = 0
        val api = DeviceContextApi(Json) { path, _, method, _, deviceId, current ->
            calls++
            if (method == "POST") {
                assertTrue(current())
                arrived.complete(Unit)
                finish.await()
                assertFalse(current())
                PrivateDeviceResponse(response(), "no-store") // even a late successful response has no authority
            } else {
                assertEquals("/v1/device/context", path)
                assertEquals("fixture-device-id-01", deviceId)
                assertTrue(current())
                PrivateDeviceResponse("{\"ok\":true,\"revoked\":1}", "no-store")
            }
        }
        val sending = async { api.upload(f.consent, lease) }
        arrived.await()
        assertFalse(api.revoke(f.consent) { f.activeIdentity == f.identity && f.credentialsCurrent }) // disable locally; do not issue racing DELETE
        assertFalse(f.consent.optIn(true))
        assertNull(f.preview())
        finish.complete(Unit)
        assertNull(sending.await())
        assertTrue(api.revoke(f.consent) { f.activeIdentity == f.identity && f.credentialsCurrent })
        assertEquals(2, calls)
        assertNull(api.upload(f.consent, lease))
    }

    @Test fun malformedReceiptAndFailedPostAreNeverReplayed() = runBlocking {
        for (bad in listOf(response("x".repeat(42)), response("x".repeat(42) + "!"),
                "{\"ok\":\"true\",\"ttl_seconds\":300,\"context_ref\":\"$ref\"}",
                "{\"ok\":true,\"ttl_seconds\":\"300\",\"context_ref\":\"$ref\"}",
                "{\"ok\":true,\"ttl_seconds\":299,\"context_ref\":\"$ref\"}",
                "{\"ok\":true,\"ttl_seconds\":300,\"context_ref\":\"$ref\",\"text\":\"unexpected\"}")) {
            val f = Fixture()
            val lease = f.approved()
            var calls = 0
            val api = DeviceContextApi(Json) { _, _, _, _, _, _ -> calls++; PrivateDeviceResponse(bad, "no-store") }
            assertNull(api.upload(f.consent, lease))
            assertNull(api.upload(f.consent, lease))
            assertEquals(1, calls)
        }
        val f = Fixture()
        val lease = f.approved()
        var calls = 0
        val api = DeviceContextApi(Json) { _, _, _, _, _, _ -> calls++; throw IllegalStateException("lost response") }
        assertTrue(runCatching { api.upload(f.consent, lease) }.isFailure)
        assertNull(api.upload(f.consent, lease))
        assertEquals(1, calls)
    }

    @Test fun metadataIsStrictAndNeverReturnsContentOrContextRef() = runBlocking {
        val f = Fixture()
        val response = "{\"enabled\":true,\"active\":true,\"snapshot_count\":1,\"last_received_age_seconds\":0,\"expires_in_seconds\":300}"
        val api = DeviceContextApi(Json) { path, body, method, scope, deviceId, _ ->
            assertEquals("/v1/device/context", path)
            assertNull(body)
            assertEquals("GET", method)
            assertNull(deviceId)
            assertSame(f.scope, scope)
            PrivateDeviceResponse(response, "no-store")
        }
        val metadata = api.metadata(f.scope) { true }!!
        assertTrue(metadata.active)
        assertEquals(1, metadata.snapshotCount)
        var extra = response.dropLast(1) + ",\"context_ref\":\"$ref\"}"
        val invalid = DeviceContextApi(Json) { _, _, _, _, _, _ -> PrivateDeviceResponse(extra, "no-store") }
        assertNull(invalid.metadata(f.scope) { true })
        extra = response.dropLast(1) + ",\"enabled\":true}"
        assertNull(invalid.metadata(f.scope) { true })
        extra = response.replace("300", "301")
        assertNull(invalid.metadata(f.scope) { true })
        assertNull(api.metadata(f.scope) { false })
    }
    @Test fun allContextReceiptsRequireExclusiveNoStore() = runBlocking {
        val meta = """{"enabled":true,"active":true,"snapshot_count":1,"last_received_age_seconds":0,"expires_in_seconds":300}"""
        for (header in listOf(null, "public", "no-store, public", "no-store, no-store", "no-store, max-age=120")) {
            val f = Fixture()
            val lease = f.approved()
            var posts = 0
            val api = DeviceContextApi(Json) { _, _, method, _, _, _ ->
                when (method) {
                    "GET" -> PrivateDeviceResponse(meta, header)
                    "POST" -> { posts++; PrivateDeviceResponse(response(), header) }
                    "DELETE" -> PrivateDeviceResponse("""{"ok":true,"revoked":1}""", header)
                    else -> error("unexpected request")
                }
            }
            assertNull(api.metadata(f.scope) { true })
            assertNull(api.upload(f.consent, lease))
            assertNull(api.upload(f.consent, lease))
            assertEquals(1, posts)
            assertFalse(api.revoke(f.consent) { true })
            assertFalse(f.consent.canPrepare())
        }
    }

    @Test fun privateJsonRejectsRepeatedEscapedKeysAndDeepShapes() {
        assertNull(strictPrivateObject(Json, """{"binding_ref":"a","binding_ref":"b"}""", 4096))
        assertNull(strictPrivateObject(Json, """{"reply":"a","\u0072eply":"b"}""", 4096))
        assertNull(strictPrivateObject(Json, """{"trace":${"[".repeat(10)}0${"]".repeat(10)}}""", 4096))
        assertNull(strictPrivateObject(Json, """{"reply":"${"中".repeat(2000)}"}""", 4096))
        val ordinary = strictPrivateObject(Json, """{"reply":"a, {x} [y] \"quote\"","trace":[]}""", 4096)
        assertNotNull(ordinary)
        assertEquals(setOf("reply", "trace"), ordinary!!.keys)
    }

}
