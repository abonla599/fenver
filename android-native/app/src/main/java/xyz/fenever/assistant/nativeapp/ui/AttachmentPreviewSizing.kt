package xyz.fenever.assistant.nativeapp.ui

internal const val ATTACHMENT_PREVIEW_MAX_EDGE = 1024
internal const val ATTACHMENT_PREVIEW_MAX_BYTES = 4 * 1024 * 1024
internal const val ATTACHMENT_PREVIEW_CACHE_BYTES = 16 * 1024 * 1024

/** Match BitmapFactory's power-of-two sample rule, using ceiling dimensions
 * rather than assuming a decoder rounds down. Retain the old minimum 2x
 * sampling, bound both axes, and reject implausibly large source dimensions
 * before allocating pixel data (including malformed or bomb-like headers). */
internal fun attachmentPreviewSample(width: Int, height: Int): Int? {
    if (width !in 1..32768 || height !in 1..32768 ||
        width.toLong() * height > 80_000_000L) return null
    var sample = 2
    while ((width + sample - 1) / sample > ATTACHMENT_PREVIEW_MAX_EDGE ||
        (height + sample - 1) / sample > ATTACHMENT_PREVIEW_MAX_EDGE) sample *= 2
    return sample
}
