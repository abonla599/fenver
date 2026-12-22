package xyz.fenever.assistant.nativeapp

import kotlinx.serialization.decodeFromString
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import org.junit.Assert.*
import org.junit.Test

class StartupModelProofTest {
    @Test fun legacySnapshotDecodesWithoutFabricatingOriginOrRole() {
        val legacy = Json.decodeFromString<Prefs.StartupSnapshot>(
            """{"owner":"fake","sessions":[],"models":[],"serverDefault":"fake-model"}""")
        assertEquals("", legacy.modelsOrigin)
        assertNull(legacy.modelsAdmin)
        val sessionsOnly = legacy.copy(owner = "fake", sessions = emptyList())
        assertEquals(legacy.models, sessionsOnly.models)
        assertEquals("fake-model", sessionsOnly.serverDefault)
        assertEquals("", sessionsOnly.modelsOrigin)
        assertNull(sessionsOnly.modelsAdmin)
    }

    @Test fun validProofRoundTripsWithoutPersistingProcessGeneration() {
        val proof = Prefs.StartupSnapshot(owner = "fake", modelsOrigin = "https://one.invalid", modelsAdmin = false)
        val encoded = Json.encodeToString(proof)
        assertFalse(encoded.contains("generation"))
        assertEquals(proof, Json.decodeFromString<Prefs.StartupSnapshot>(encoded))
    }
}
