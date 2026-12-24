package xyz.fenever.assistant.nativeapp.retrieval

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.database.Cursor
import android.net.Uri
import android.os.Looper
import android.os.Build
import android.os.Process
import android.provider.DocumentsContract
import android.provider.OpenableColumns
import xyz.fenever.assistant.nativeapp.BuildConfig

/**
 * Dormant staging-only SAF adapter; NO caller, launcher registration or actual user-data
 * access in B2. Future activation requires separate consent and physical acceptance.
 * Real provider work MUST run on a bounded worker, never Compose/main. No URI is logged.
 */
internal object DormantSafPicker {
    /** Construct the one-document picker intent; deliberately never launch it here. */
    fun newIntent(explicitUserAction: Boolean): Intent? =
        if (!explicitUserAction || !BuildConfig.STAGING_ONLY) null else
            Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType("*/*").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, false)

    /** Explicit multiple selection; intent construction only, no launcher. */
    fun newMultipleIntent(explicitUserAction: Boolean): Intent? =
        if (!explicitUserAction || !BuildConfig.STAGING_ONLY) null else
            Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType("*/*").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)

    /** A clip is the complete selected list. A separately supplied data URI must agree
     * with the first entry, not silently append an unrelated URI. */
    fun batchResult(resultCode: Int, data: Intent?): ExactDocumentBatchResult? {
        if (!BuildConfig.STAGING_ONLY || resultCode != Activity.RESULT_OK || data == null) return null
        return try {
            ExactDocumentBatchParser.picker(data.data?.toString(), clipUris(data),
                data.flags and Intent.FLAG_GRANT_READ_URI_PERMISSION != 0,
                data.flags and Intent.FLAG_GRANT_PREFIX_URI_PERMISSION != 0)
        } catch (_: RuntimeException) { null }
    }

    // A malformed clip must fail closed, not become “no clip”.
    private fun clipUris(data: Intent): List<String>? {
        val clip = data.clipData ?: return null
        check(clip.itemCount in 1..MAX_EXACT_DOCUMENT_BATCH)
        return (0 until clip.itemCount).map { checkNotNull(clip.getItemAt(it).uri).toString() }
    }

    /** Dormant, explicit in-memory share handoff. No receiver registration or invocation.
     * Require matching documented stream/clip payloads; never read extra text or file data.
     * Non-document FileProvider shares are deliberately rejected by the pure parser. */
    @Suppress("DEPRECATION")
    fun shareResult(explicitUserAction: Boolean, data: Intent?): ExactDocumentBatchResult? {
        if (!explicitUserAction || !BuildConfig.STAGING_ONLY || data == null) return null
        return try {
            val streams: List<Uri> = when (data.action) {
                Intent.ACTION_SEND -> listOf(
                    (if (Build.VERSION.SDK_INT >= 33) data.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java)
                     else data.getParcelableExtra<Uri>(Intent.EXTRA_STREAM)) ?: return null)
                Intent.ACTION_SEND_MULTIPLE -> {
                    val entries = (if (Build.VERSION.SDK_INT >= 33)
                        data.getParcelableArrayListExtra(Intent.EXTRA_STREAM, Uri::class.java)
                        else data.getParcelableArrayListExtra<Uri>(Intent.EXTRA_STREAM)) ?: return null
                    if (entries.size !in 1..MAX_EXACT_DOCUMENT_BATCH) return null
                    entries.toList()
                }
                else -> return null
            }
            ExactDocumentBatchParser.share(explicitUserAction, data.action == Intent.ACTION_SEND_MULTIPLE,
                streams.map { it.toString() }, data.data?.toString(), clipUris(data),
                data.flags and Intent.FLAG_GRANT_READ_URI_PERMISSION != 0,
                data.flags and Intent.FLAG_GRANT_PREFIX_URI_PERMISSION != 0)
        } catch (_: RuntimeException) { null } // malformed Parcelable, wrong types or ClipData
    }

    fun result(resultCode: Int, data: Intent?): ExactPickerResult? {
        if (!BuildConfig.STAGING_ONLY || resultCode != Activity.RESULT_OK || data == null) return null
        return try {
            val raw = data.data?.toString() ?: return null
            // Reject a second/alternate/malformed ClipData payload. Never read text.
            val clip = clipUris(data)
            if (clip != null && clip != listOf(raw)) return null
            val read = data.flags and Intent.FLAG_GRANT_READ_URI_PERMISSION != 0
            val prefix = data.flags and Intent.FLAG_GRANT_PREFIX_URI_PERMISSION != 0
            if (!read || prefix || !ExactDocumentSelection.validExactDocumentUri(raw)) return null
            ExactPickerResult(raw, read, prefix, true)
        } catch (_: RuntimeException) { null }
    }
}

internal class DormantSafMetadataResolver(private val context: Context) : ExactDocumentMetadataResolver {
    private fun workerDocument(raw: String): Uri? {
        if (!BuildConfig.STAGING_ONLY || Looper.myLooper() == Looper.getMainLooper() ||
            !ExactDocumentSelection.validExactDocumentUri(raw)) return null
        val uri = Uri.parse(raw)
        if (DocumentsContract.isTreeUri(uri) || !DocumentsContract.isDocumentUri(context, uri)) return null
        return uri
    }

    override fun hasExactReadGrant(uri: String): Boolean {
        val exact = workerDocument(uri) ?: return false
        // Explicit URI permission, not a broad provider/file permission. Never take persistable grant.
        return context.checkUriPermission(exact, Process.myPid(), Process.myUid(),
            Intent.FLAG_GRANT_READ_URI_PERMISSION) == PackageManager.PERMISSION_GRANTED
    }

    override fun queryMetadata(uri: String): SelectedDocumentMetadata? {
        val exact = workerDocument(uri) ?: return null
        if (!hasExactReadGrant(uri)) return null
        val projection = arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE,
            DocumentsContract.Document.COLUMN_MIME_TYPE, DocumentsContract.Document.COLUMN_LAST_MODIFIED)
        return context.contentResolver.query(exact, projection, null, null, null)?.use { row ->
            if (!row.moveToFirst()) return@use null
            fun column(name: String): Int = row.getColumnIndex(name)
            fun string(name: String): String? {
                val i = column(name)
                if (i < 0 || row.isNull(i)) return null
                check(row.getType(i) == Cursor.FIELD_TYPE_STRING)
                return row.getString(i)
            }
            fun number(name: String): Long? {
                val i = column(name)
                if (i < 0 || row.isNull(i)) return null
                check(row.getType(i) == Cursor.FIELD_TYPE_INTEGER)
                return row.getLong(i)
            }
            val name = string(OpenableColumns.DISPLAY_NAME) ?: return@use null
            val result = SelectedDocumentMetadata(name,
                string(DocumentsContract.Document.COLUMN_MIME_TYPE),
                number(OpenableColumns.SIZE), number(DocumentsContract.Document.COLUMN_LAST_MODIFIED))
            if (row.moveToNext()) null else result
        }
    }
}
