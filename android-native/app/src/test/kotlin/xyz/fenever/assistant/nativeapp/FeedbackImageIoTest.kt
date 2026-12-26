package xyz.fenever.assistant.nativeapp.ui

import java.io.ByteArrayInputStream
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.RenewalIdentity

class FeedbackImageIoTest {
    private val identity = RenewalIdentity("owner-fixture", "https://example.invalid", 12)

    @Test fun sameOwnerReentryAndOtherAccountsInvalidateLease() {
        val lease = FeedbackImageLease(identity)
        assertTrue(lease.current(identity))
        assertFalse(lease.current(identity.copy(generation = 13)))
        assertFalse(lease.current(identity.copy(owner = "other-fixture")))
        assertFalse(lease.current(identity.copy(server = "https://else.invalid")))
        lease.dispose()
        assertFalse(lease.current(identity))
    }

    @Test fun backgroundReadAndPostReadRetirementAreEnforced() = runBlocking {
        val lease = FeedbackImageLease(identity)
        val caller = Thread.currentThread()
        Executors.newSingleThreadExecutor().asCoroutineDispatcher().use { worker ->
            val result = feedbackImageIo({ lease.current(identity) }, worker) {
                assertNotSame(caller, Thread.currentThread()); "synthetic"
            }
            assertEquals("synthetic", result)
            try {
                feedbackImageIo({ lease.current(identity) }, worker) { lease.dispose(); "stale" }
                fail("disposed result escaped")
            } catch (_: CancellationException) { }
            try {
                feedbackImageIo({ lease.current(identity) }, worker) { fail("retired scope read data") }
                fail("retired scope accepted")
            } catch (_: CancellationException) { }
        }
    }

    @Test fun originalUploadLimitAndMidReadRetirementAreBounded() {
        val valid = ByteArray(MAX_ATTACHMENT_BYTES)
        assertEquals(MAX_ATTACHMENT_BYTES, readFeedbackImageBytes(ByteArrayInputStream(valid)) { true }.size)
        try {
            readFeedbackImageBytes(ByteArrayInputStream(ByteArray(MAX_ATTACHMENT_BYTES + 1))) { true }
            fail("oversized upload accepted")
        } catch (_: AttachmentTooLargeException) { }
        val active = AtomicBoolean(true)
        val stream = object : ByteArrayInputStream(ByteArray(100_000)) {
            override fun read(b: ByteArray, off: Int, len: Int): Int {
                val n = super.read(b, off, len); active.set(false); return n
            }
        }
        try {
            readFeedbackImageBytes(stream, active::get); fail("retired bytes accepted")
        } catch (_: CancellationException) { }
    }

    @Test fun detectedImageFamiliesAndNamesMatchServerRules() {
        assertEquals("image/png", feedbackImageMime(byteArrayOf(137.toByte()) + "PNG\r\n\u001a\n".toByteArray()))
        assertEquals("image/jpeg", feedbackImageMime(byteArrayOf(255.toByte(), 216.toByte(), 255.toByte())))
        assertEquals("image/gif", feedbackImageMime("GIF89a".toByteArray()))
        assertEquals("image/webp", feedbackImageMime("RIFF0000WEBP".toByteArray()))
        assertEquals("image/bmp", feedbackImageMime("BM".toByteArray()))
        assertNull(feedbackImageMime("not an image".toByteArray()))
        assertNull(feedbackImageMime(byteArrayOf(137.toByte())))
        assertEquals("fixture.JPEG", feedbackImageName("fixture.JPEG", "image/jpeg"))
        assertEquals("image.webp", feedbackImageName("fixture.txt", "image/webp"))
    }
}
