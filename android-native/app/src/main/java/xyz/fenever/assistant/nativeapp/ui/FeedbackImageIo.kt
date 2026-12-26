package xyz.fenever.assistant.nativeapp.ui

import java.io.InputStream
import java.util.concurrent.atomic.AtomicBoolean
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import xyz.fenever.assistant.nativeapp.RenewalIdentity

/** Mount retirement is checked from Main and from bounded background reads. */
internal class FeedbackImageLease(private val identity: RenewalIdentity) {
    private val mounted = AtomicBoolean(true)
    fun current(active: RenewalIdentity): Boolean = mounted.get() && active == identity &&
        identity.owner.isNotBlank() && identity.server.isNotBlank()
    fun dispose() { mounted.set(false) }
}

/** Every read must belong to the original mounted account. Never perform IO on Main. */
internal suspend fun <T> feedbackImageIo(current: () -> Boolean,
                                        dispatcher: CoroutineDispatcher = Dispatchers.IO,
                                        read: () -> T): T = withContext(dispatcher) {
    if (!current()) throw CancellationException("feedback selection retired")
    val result = read()
    if (!current()) throw CancellationException("feedback selection retired")
    result
}

internal fun readFeedbackImageBytes(input: InputStream, current: () -> Boolean): ByteArray =
    readBoundedAttachment(input, MAX_ATTACHMENT_BYTES, current)

/** Mirror the upload service's supported image families; unknown content cannot be submitted. */
internal fun feedbackImageMime(bytes: ByteArray): String? {
    fun ascii(offset: Int, signature: String): Boolean =
        bytes.size >= offset + signature.length && signature.indices.all { bytes[offset + it].toInt() and 255 == signature[it].code }
    return when {
        bytes.size >= 8 && bytes[0].toInt() and 255 == 137 && ascii(1, "PNG\r\n\u001a\n") -> "image/png"
        bytes.size >= 3 && bytes[0].toInt() and 255 == 255 && bytes[1].toInt() and 255 == 216 &&
            bytes[2].toInt() and 255 == 255 -> "image/jpeg"
        ascii(0, "GIF87a") || ascii(0, "GIF89a") -> "image/gif"
        ascii(0, "RIFF") && ascii(8, "WEBP") -> "image/webp"
        ascii(0, "BM") -> "image/bmp"
        else -> null
    }
}

internal fun feedbackImageName(displayName: String?, mime: String): String {
    val extension = when (mime) {
        "image/png" -> "png"
        "image/jpeg" -> "jpg"
        "image/gif" -> "gif"
        "image/webp" -> "webp"
        "image/bmp" -> "bmp"
        else -> error("不支持的图片格式")
    }
    val name = displayName.orEmpty().substringAfterLast('/').substringAfterLast('\\')
    val ext = name.substringAfterLast('.', "").lowercase(java.util.Locale.ROOT)
    return name.takeIf { it.isNotBlank() && (ext == extension || mime == "image/jpeg" && ext == "jpeg") }
        ?: "image.$extension"
}
