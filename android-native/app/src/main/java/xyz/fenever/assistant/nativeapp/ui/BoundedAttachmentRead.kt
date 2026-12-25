package xyz.fenever.assistant.nativeapp.ui

import java.io.ByteArrayOutputStream
import java.io.InputStream
import java.util.concurrent.CancellationException

// Backend's largest permitted original file: images/documents 10 MiB.
// Text-specific server validation still applies; do not broaden server policy.
internal const val MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024

internal class AttachmentTooLargeException : IllegalArgumentException("文件超过 10 MB 上传上限")

internal class BoundedAttachmentBuffer(
    private val maximum: Int = MAX_ATTACHMENT_BYTES,
    private val current: () -> Boolean,
) : ByteArrayOutputStream(8192) {
    private fun ensureRoom(length: Int) {
        if (!current()) throw CancellationException("attachment selection retired")
        if (length < 0 || length > maximum - size()) throw AttachmentTooLargeException()
    }
    override fun write(b: Int) {
        ensureRoom(1)
        super.write(b)
    }
    override fun write(b: ByteArray, off: Int, len: Int) {
        ensureRoom(len)
        super.write(b, off, len)
    }
}

internal fun readBoundedAttachment(input: InputStream, maximum: Int = MAX_ATTACHMENT_BYTES,
                                   current: () -> Boolean): ByteArray {
    val output = BoundedAttachmentBuffer(maximum, current)
    val buffer = ByteArray(64 * 1024)
    while (true) {
        if (!current()) throw CancellationException("attachment selection retired")
        // Read at most one byte beyond the accepted ceiling to detect oversize.
        val n = input.read(buffer, 0, minOf(buffer.size, maximum - output.size() + 1))
        if (n < 0) break
        if (n == 0) {
            val one = input.read()
            if (one < 0) break
            output.write(one)
        } else output.write(buffer, 0, n)
    }
    if (!current()) throw CancellationException("attachment selection retired")
    return output.toByteArray()
}
