package xyz.fenever.assistant.nativeapp

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.async
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.core.DeviceContextPayload

class DeviceContextPrivateFlowTest {
    private class Fixture {
        val identity = RenewalIdentity("owner-a", "https://fixture.invalid", 7)
        val scope = MessageScope(identity.owner, identity.server, RenewalScope(identity, "not-a-real-token"))
        val provider = PrivateDeviceProvider("model-a", "model-name", "QA chosen provider", "low")
        val origin = PrivateContextOrigin(identity, Any(), "session-a", 2, provider)
        var current: PrivateContextOrigin? = origin
        var currentCredentials = true
        val consent = DeviceContextConsent(scope, "fixture-device-id-01", { currentCredentials })
        val ref = "q".repeat(43)
        val bindingRef = "b".repeat(43)
        var bindingBody = """{"binding_ref":"$bindingRef"}"""
        var bindingCache: String? = "no-store"
        var bindingHook: suspend () -> Unit = {}
        val bindings = mutableListOf<String>()
        val posted = mutableListOf<String>()
        val privateQuestions = mutableListOf<String>()
        var reads = 0
        val node = DeviceContextPayload.Node().apply { text = "ordinary screen text" }
        val editable = DeviceContextPayload.Node().apply { text = "private typed data"; editable = true }
        var responseBody = """{"reply":"private answer","message_id":"ephemeral-id","provider":"model-a","model":"model-name","trace":[],"ephemeral":true,"device_context_used":true}"""
        var cacheControl: String? = "no-store"
        var privateHook: suspend () -> Unit = {}
        var uploadHook: suspend () -> Unit = {}
        val contextApi = DeviceContextApi(Json) { path, body, method, s, device, gate ->
            assertEquals("POST", method)
            assertSame(scope, s)
            assertNull(device)
            assertTrue(gate())
            if (path == "/v1/device/context/provider-binding") {
                bindings.add(body!!)
                bindingHook()
                PrivateDeviceResponse(bindingBody, bindingCache)
            } else {
                assertEquals("/v1/device/context", path)
                posted.add(body!!)
                uploadHook()
                PrivateDeviceResponse("""{"ok":true,"ttl_seconds":300,"context_ref":"$ref"}""", "no-store")
            }
        }
        val privateApi = PrivateDeviceQuestionApi(Json) { body, s, gate ->
            assertSame(scope, s)
            assertTrue(gate())
            privateQuestions.add(body)
            privateHook()
            PrivateDeviceResponse(responseBody, cacheControl)
        }
        val flow = DeviceContextPrivateFlow(consent, contextApi, privateApi, origin, { current })
        fun proof(name: String = "a.b", kind: ContextWindowKind = ContextWindowKind.APPLICATION,
                  trust: ContextWindowTrust = ContextWindowTrust.VERIFIED_NON_SECURE,
                  permission: Boolean = true, button: Boolean = true, foreground: Boolean = true) =
            ContextButtonInvocation(name, foreground, kind, trust, permission, button)
        fun read(name: String = "a.b"): ContextWindowSnapshot {
            reads++
            return ContextWindowSnapshot(1, name, "window title", listOf(node, editable))
        }
        suspend fun preview(): DeviceContextConsent.Preview {
            assertTrue(flow.optIn(true))
            assertTrue(flow.prepareProviderBinding(true))
            return flow.fromExplicitButton(proof()) { read() }!!
        }
        suspend fun upload(): DeviceContextConsent.Preview = preview().also { assertTrue(flow.confirmUpload(it, true)) }
    }

    @Test fun noReadsWithoutExplicitTrustedButtonAndOptIn() = runBlocking {
        val f = Fixture()
        assertNull(f.flow.fromExplicitButton(f.proof()) { f.read() })
        assertFalse(f.flow.optIn(false))
        assertTrue(f.flow.optIn(true))
        assertNull(f.flow.providerDisclosure)
        assertFalse(f.flow.prepareProviderBinding(false))
        assertNull(f.flow.fromExplicitButton(f.proof()) { f.read() })
        assertTrue(f.bindings.isEmpty())
        assertTrue(f.flow.prepareProviderBinding(true))
        for (proof in listOf(f.proof(trust = ContextWindowTrust.UNKNOWN), f.proof(trust = ContextWindowTrust.SECURE),
            f.proof(kind = ContextWindowKind.SYSTEM_OR_OVERLAY), f.proof(name = "com.android.systemui"),
            f.proof(name = "xyz.fenever.assistant.native"), f.proof(name = "xyz.fenever.assistant.native.preview"),
            f.proof(permission = false), f.proof(button = false), f.proof(foreground = false),
            f.proof(name = "invalid"), f.proof(name = DeviceContextPayload.REDACTED))) {
            assertNull(f.flow.fromExplicitButton(proof) { f.read() })
        }
        assertEquals(0, f.reads)
        assertTrue(f.posted.isEmpty())
        val proof = f.proof()
        assertNotNull(f.flow.fromExplicitButton(proof) { f.read() })
        assertNull(f.flow.fromExplicitButton(proof) { f.read() })
        assertEquals(1, f.reads)
    }

    @Test fun separatePreviewUploadAndQuestionOneShotNoHistoryOrAttachment() = runBlocking {
        val f = Fixture()
        val preview = f.preview()
        assertTrue(f.flow.providerDisclosure!!.contains("QA chosen provider"))
        assertTrue(f.flow.providerDisclosure!!.contains("无法控制其保留政策"))
        assertEquals(setOf("provider", "model"), Json.parseToJsonElement(f.bindings.single()).jsonObject.keys)
        assertFalse(f.bindings.single().contains("ordinary screen text"))
        assertTrue(preview.json.contains("ordinary screen text"))
        assertEquals(f.bindingRef, Json.parseToJsonElement(preview.json).jsonObject["binding_ref"]!!.jsonPrimitive.content)
        assertFalse(preview.json.contains("private typed data"))
        assertTrue(f.posted.isEmpty())
        assertNull(f.flow.sendQuestion("before upload", true))
        f.node.text = "new unseen value"
        assertTrue(f.flow.confirmUpload(preview, true))
        assertEquals(listOf(preview.json), f.posted)
        assertTrue(f.privateQuestions.isEmpty())
        assertFalse(f.flow.confirmUpload(preview, true))
        assertNull(f.flow.sendQuestion("not explicit", false))
        assertNull(f.flow.sendQuestion(" ", true))
        val answer = f.flow.sendQuestion("My explicit question", true)!!
        assertEquals("private answer", answer.text)
        val sent = Json.parseToJsonElement(f.privateQuestions.single()).jsonObject
        assertEquals(setOf("provider", "model", "session_id", "thinking_level", "messages", "device_context_ref"), sent.keys)
        assertEquals("model-a", sent["provider"]!!.jsonPrimitive.content)
        assertEquals("model-name", sent["model"]!!.jsonPrimitive.content)
        assertEquals("session-a", sent["session_id"]!!.jsonPrimitive.content)
        assertEquals(f.ref, sent["device_context_ref"]!!.jsonPrimitive.content)
        val messages = sent["messages"] as JsonArray
        assertEquals(1, messages.size)
        assertEquals("user", messages.single().jsonObject["role"]!!.jsonPrimitive.content)
        assertEquals("My explicit question", messages.single().jsonObject["content"]!!.jsonPrimitive.content)
        assertNull(f.flow.sendQuestion("retry", true))
        assertEquals(1, f.privateQuestions.size)
    }

    @Test fun staleOwnerHostSessionEpochOrProviderBeforeSendRejectsWithoutPrivateRequest() = runBlocking {
        for (change in listOf("host", "session", "epoch", "owner", "server", "generation", "provider", "lifecycle", "credential")) {
            val f = Fixture()
            f.upload()
            f.current = when (change) {
                "host" -> f.origin.copy(host = Any())
                "session" -> f.origin.copy(sessionId = "other")
                "epoch" -> f.origin.copy(sessionEpoch = 4)
                "owner" -> f.origin.copy(identity = f.identity.copy(owner = "other"))
                "server" -> f.origin.copy(identity = f.identity.copy(server = "https://other.invalid"))
                "generation" -> f.origin.copy(identity = f.identity.copy(generation = 8))
                "provider" -> f.origin.copy(provider = f.provider.copy(providerId = "other"))
                "credential" -> { f.currentCredentials = false; f.origin }
                else -> null
            }
            assertNull(change, f.flow.sendQuestion("my question", true))
            assertTrue(f.privateQuestions.isEmpty())
        }
    }

    @Test fun captureChangedDuringReadAndDelayedUploadOrReplyDiscarded() = runBlocking {
        val changing = Fixture()
        assertTrue(changing.flow.optIn(true))
        assertTrue(changing.flow.prepareProviderBinding(true))
        assertNull(changing.flow.fromExplicitButton(changing.proof()) {
            changing.current = changing.origin.copy(sessionEpoch = 3)
            changing.read()
        })
        assertTrue(changing.posted.isEmpty())
        val upload = Fixture()
        val preview = upload.preview()
        val entered = CompletableDeferred<Unit>()
        val release = CompletableDeferred<Unit>()
        upload.uploadHook = { entered.complete(Unit); release.await() }
        val uploading = async { upload.flow.confirmUpload(preview, true) }
        entered.await()
        upload.current = upload.origin.copy(sessionEpoch = 9)
        release.complete(Unit)
        assertFalse(uploading.await())
        assertNull(upload.flow.sendQuestion("ignored", true))
        val reply = Fixture()
        reply.upload()
        val asking = CompletableDeferred<Unit>()
        val returnResult = CompletableDeferred<Unit>()
        reply.privateHook = { asking.complete(Unit); returnResult.await() }
        val pending = async { reply.flow.sendQuestion("original", true) }
        asking.await()
        reply.flow.abandon()
        returnResult.complete(Unit)
        assertNull(pending.await())
        assertNull(reply.flow.sendQuestion("retry", true))
        assertEquals(1, reply.privateQuestions.size)
    }

    @Test fun normalChatShapeMissingNoStoreWrongProviderOrTraceNeverDisplayedAndConsumed() = runBlocking {
        for (case in listOf("missing-cache", "public-cache", "conflicting-cache", "duplicate-reply", "wrong-provider", "wrong-model", "trace", "normal", "extra", "lost")) {
            val f = Fixture()
            f.upload()
            when (case) {
                "missing-cache" -> f.cacheControl = null
                "public-cache" -> f.cacheControl = "public"
                "conflicting-cache" -> f.cacheControl = "no-store, public"
                "duplicate-reply" -> f.responseBody = f.responseBody.dropLast(1) + ",\"reply\":\"duplicate\"}"
                "wrong-provider" -> f.responseBody = f.responseBody.replace("model-a", "other")
                "wrong-model" -> f.responseBody = f.responseBody.replace("model-name", "other")
                "trace" -> f.responseBody = f.responseBody.replace("[]", "[{}]")
                "normal" -> f.responseBody = f.responseBody.replace("\"ephemeral\":true", "\"ephemeral\":false")
                "extra" -> f.responseBody = f.responseBody.dropLast(1) + ",\"history\":[]}"
                "lost" -> f.privateHook = { throw IllegalStateException("lost response") }
            }
            if (case == "lost") assertTrue(runCatching { f.flow.sendQuestion("question", true) }.isFailure)
            else assertNull(case, f.flow.sendQuestion("question", true))
            assertNull(f.flow.sendQuestion("retry", true))
            assertEquals(1, f.privateQuestions.size)
        }
    }

    @Test fun malformedBindingMissingNoStoreAndStaleRouteNeverReleaseReader() = runBlocking {
        for (case in listOf("ref", "extra", "no-store", "stale")) {
            val f = Fixture()
            assertTrue(f.flow.optIn(true))
            when (case) {
                "ref" -> f.bindingBody = """{"binding_ref":"short"}"""
                "extra" -> f.bindingBody = """{"binding_ref":"${f.bindingRef}","provider":"other"}"""
                "no-store" -> f.bindingCache = "public"
                "stale" -> f.bindingHook = { f.current = f.origin.copy(provider = f.provider.copy(model = "other")) }
            }
            assertFalse(f.flow.prepareProviderBinding(true))
            assertNull(f.flow.providerDisclosure)
            assertNull(f.flow.fromExplicitButton(f.proof()) { f.read() })
            assertEquals(0, f.reads)
            assertTrue(f.posted.isEmpty())
            assertEquals(1, f.bindings.size)
        }
    }

}
