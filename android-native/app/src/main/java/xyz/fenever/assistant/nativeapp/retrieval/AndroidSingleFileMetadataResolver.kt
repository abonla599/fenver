package xyz.fenever.assistant.nativeapp.retrieval

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.database.Cursor
import android.net.Uri
import android.os.Looper
import android.os.Process
import android.provider.OpenableColumns

/** Explicit system chooser only; no implicit fallback and no broader permissions. */
internal object SingleFileMetadataPicker {
    fun newIntent(explicit: Boolean): Intent? {
        if (!explicit) return null
        val target = Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE)
            .setType("*/*").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, false)
            .putExtra(Intent.EXTRA_LOCAL_ONLY, true)
        // LOCAL_ONLY is a provider hint, not a guarantee of local provenance.
        return Intent.createChooser(target, null)
    }

    fun result(resultCode: Int, data: Intent?): SingleFileReceipt? {
        if (resultCode != Activity.RESULT_OK || data == null) return null
        return try {
            if (data.hasExtra(Intent.EXTRA_STREAM) || data.hasExtra(Intent.EXTRA_TEXT) ||
                data.hasExtra(Intent.EXTRA_HTML_TEXT)) return null
            val clipUris = data.clipData?.let { clip ->
                if (clip.itemCount != 1) return null
                val item = clip.getItemAt(0)
                if (item.intent != null || item.text != null || item.htmlText != null) return null
                listOf(item.uri?.toString() ?: return null)
            }
            SingleFileReceipt.parse(data.data?.toString(), clipUris,
                data.flags and Intent.FLAG_GRANT_READ_URI_PERMISSION != 0,
                data.flags and Intent.FLAG_GRANT_WRITE_URI_PERMISSION != 0,
                data.flags and Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION != 0,
                data.flags and Intent.FLAG_GRANT_PREFIX_URI_PERMISSION != 0)
        } catch (_: RuntimeException) { null }
    }
}

/** Metadata-only Android port. Worker lease includes foreground, identity,
 * route/mount and monotonic deadline. Every provider operation is checked
 * before and after using the same exact selected URI, never broad permission. */
internal class AndroidSingleFileMetadataResolver(private val context: Context,
    private val workerLease: () -> Boolean) : SingleFileMetadataResolver {
    private fun live(): Boolean = try { workerLease() } catch (_: RuntimeException) { false }

    private fun exact(raw: String): Uri? {
        if (!live() || Looper.myLooper() == Looper.getMainLooper() || !SingleFileUri.valid(raw)) return null
        val uri = Uri.parse(raw)
        if (uri.toString() != raw || uri.authority?.startsWith(context.packageName, ignoreCase = true) != false)
            return null
        return uri
    }

    override fun hasExactReadGrant(uri: String): Boolean {
        val exact = exact(uri) ?: return false
        return context.checkUriPermission(exact, Process.myPid(), Process.myUid(),
            Intent.FLAG_GRANT_READ_URI_PERMISSION) == PackageManager.PERMISSION_GRANTED && live()
    }

    override fun queryOpenableMetadata(uri: String): SingleFileOpenableMetadata? {
        val exact = exact(uri) ?: return null
        if (!hasExactReadGrant(uri)) return null
        val projection = arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE)
        val fields = context.contentResolver.query(exact, projection, null, null, null)?.use { row ->
            if (!hasExactReadGrant(uri) || !row.moveToFirst() || !hasExactReadGrant(uri)) return@use null
            val nameColumn = row.getColumnIndex(OpenableColumns.DISPLAY_NAME)
            if (nameColumn < 0 || row.isNull(nameColumn) || row.getType(nameColumn) != Cursor.FIELD_TYPE_STRING)
                return@use null
            if (!hasExactReadGrant(uri)) return@use null
            val name = row.getString(nameColumn)
            if (!hasExactReadGrant(uri) || !SingleFileMetadataValidator.validName(name) ||
                !SingleFileUri.matchesDeclaredName(uri, name)) return@use null
            val sizeColumn = row.getColumnIndex(OpenableColumns.SIZE)
            val size = if (sizeColumn < 0 || row.isNull(sizeColumn)) null else {
                if (row.getType(sizeColumn) != Cursor.FIELD_TYPE_INTEGER || !hasExactReadGrant(uri)) return@use null
                row.getLong(sizeColumn)
            }
            if (!hasExactReadGrant(uri) || row.moveToNext() || !hasExactReadGrant(uri)) null
            else SingleFileOpenableMetadata(name, size)
        }
        return fields?.takeIf { hasExactReadGrant(uri) }
    }

    override fun declaredMimeType(uri: String): String? {
        val exact = exact(uri) ?: throw SecurityException("Metadata selection unavailable")
        if (!hasExactReadGrant(uri)) throw SecurityException("Metadata selection unavailable")
        val declared = context.contentResolver.getType(exact)
        if (!hasExactReadGrant(uri)) throw SecurityException("Metadata selection unavailable")
        return declared
    }
}
