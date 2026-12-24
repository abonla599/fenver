package xyz.fenever.assistant.nativeapp.ui

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.media.ExifInterface
import android.net.Uri
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import xyz.fenever.assistant.nativeapp.AVATAR_UPLOAD_LIMIT
import xyz.fenever.assistant.nativeapp.AvatarChoice

private const val SOURCE_LIMIT = 16 * 1024 * 1024

/** Called only on IO after a mounted, one-shot picker result is accepted.
 * Never upload original URI bytes, keep its filename, or persist permissions. */
internal fun prepareAvatarPhoto(context: Context, uri: Uri): AvatarChoice.Photo {
    if (uri.scheme != "content") error("图片来源无效")
    val output = ByteArrayOutputStream()
    context.contentResolver.openInputStream(uri)?.use { input ->
        val buffer = ByteArray(8192)
        while (true) {
            val n = input.read(buffer)
            if (n < 0) break
            if (output.size() + n > SOURCE_LIMIT) error("图片太大")
            output.write(buffer, 0, n)
        }
    } ?: error("读取图片失败")
    val source = output.toByteArray()
    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeByteArray(source, 0, source.size, bounds)
    if (bounds.outWidth !in 1..32768 || bounds.outHeight !in 1..32768 ||
        bounds.outWidth.toLong() * bounds.outHeight > 80_000_000L) error("图片尺寸无效")
    var sample = 1
    while ((bounds.outWidth + sample - 1) / sample > 1024 ||
        (bounds.outHeight + sample - 1) / sample > 1024) sample *= 2
    val bitmap = try {
        BitmapFactory.decodeByteArray(source, 0, source.size,
            BitmapFactory.Options().apply {
                inSampleSize = sample
                inPreferredConfig = Bitmap.Config.ARGB_8888
            })
    } catch (_: OutOfMemoryError) {
        // Decode did not yield a bitmap; unwind the input buffer and fail
        // without trying a second decode or retaining any original data.
        throw IllegalArgumentException("图片太大")
    } ?: error("无法解码图片")
    if (bitmap.width !in 1..1024 || bitmap.height !in 1..1024) {
        bitmap.recycle()
        error("图片解码尺寸无效")
    }
    val orientation = runCatching {
        ByteArrayInputStream(source).use { ExifInterface(it).getAttributeInt(
            ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL) }
    }.getOrDefault(ExifInterface.ORIENTATION_NORMAL)
    val matrix = Matrix().apply {
        when (orientation) {
            ExifInterface.ORIENTATION_FLIP_HORIZONTAL -> setScale(-1f, 1f)
            ExifInterface.ORIENTATION_ROTATE_180 -> setRotate(180f)
            ExifInterface.ORIENTATION_FLIP_VERTICAL -> setScale(1f, -1f)
            ExifInterface.ORIENTATION_TRANSPOSE -> { setRotate(90f); postScale(-1f, 1f) }
            ExifInterface.ORIENTATION_ROTATE_90 -> setRotate(90f)
            ExifInterface.ORIENTATION_TRANSVERSE -> { setRotate(-90f); postScale(-1f, 1f) }
            ExifInterface.ORIENTATION_ROTATE_270 -> setRotate(-90f)
        }
    }
    val upright = if (matrix.isIdentity) bitmap
        else Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, matrix, true)
    val side = minOf(upright.width, upright.height)
    val square = Bitmap.createBitmap(upright, (upright.width - side) / 2,
        (upright.height - side) / 2, side, side)
    // Fixed bounded square, no original metadata (including EXIF location).
    val preview = Bitmap.createScaledBitmap(square, 256, 256, true)
    val normalized = ByteArrayOutputStream()
    if (!preview.compress(Bitmap.CompressFormat.PNG, 100, normalized) ||
        normalized.size() !in 1..AVATAR_UPLOAD_LIMIT) error("头像图片太大")
    return AvatarChoice.Photo(normalized.toByteArray(), preview)
}
