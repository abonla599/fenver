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
import xyz.fenever.assistant.nativeapp.BuildConfig

/** Independent test picker, not a fallback from strict OPEN_DOCUMENT. */
internal object TransientContentPicker {
    fun newIntent(explicitUserAction: Boolean, mode: TransientContentMode = TransientContentMode.DIRECT): Intent? {
        if (!explicitUserAction || !BuildConfig.STAGING_ONLY) return null
        val target = Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE)
            .setType(if (mode == TransientContentMode.CHOOSER_COMPAT) "text/plain" else "*/*")
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, false)
            .putExtra(Intent.EXTRA_LOCAL_ONLY, true)
        return if (mode == TransientContentMode.CHOOSER_COMPAT)
            Intent.createChooser(target, null) else target
    }

    fun result(resultCode: Int, data: Intent?, mode: TransientContentMode = TransientContentMode.DIRECT): TransientContentResult? =
        (resultDiagnostic(resultCode, data, mode) as? TransientContentParse.Accepted)?.receipt

    fun resultDiagnostic(resultCode: Int, data: Intent?, mode: TransientContentMode = TransientContentMode.DIRECT): TransientContentParse {
        if (!BuildConfig.STAGING_ONLY) return TransientContentParse.Refused(TransientContentRefusal.NOT_STAGING)
        if (resultCode != Activity.RESULT_OK) return TransientContentParse.Refused(TransientContentRefusal.CANCELLED)
        if (data == null) return TransientContentParse.Refused(TransientContentRefusal.MISSING_DATA)
        return try {
            // A second alternative payload is not accepted. No text is stored.
            if (data.hasExtra(Intent.EXTRA_STREAM) || data.hasExtra(Intent.EXTRA_TEXT) ||
                data.hasExtra(Intent.EXTRA_HTML_TEXT)) return TransientContentParse.Refused(TransientContentRefusal.EXTRA_PAYLOAD)
            val clipUris = data.clipData?.let { clip ->
                if (clip.itemCount != 1) return TransientContentParse.Refused(TransientContentRefusal.CLIP_SHAPE)
                val item = clip.getItemAt(0)
                if (item.intent != null || item.text != null || item.htmlText != null)
                    return TransientContentParse.Refused(TransientContentRefusal.CLIP_SHAPE)
                listOf(item.uri?.toString() ?: return TransientContentParse.Refused(TransientContentRefusal.CLIP_SHAPE))
            }
            TransientContentResult.parseDiagnostic(data.data?.toString(), clipUris,
                data.flags and Intent.FLAG_GRANT_READ_URI_PERMISSION != 0,
                data.flags and Intent.FLAG_GRANT_WRITE_URI_PERMISSION != 0,
                data.flags and Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION != 0,
                data.flags and Intent.FLAG_GRANT_PREFIX_URI_PERMISSION != 0, mode)
        } catch (_: RuntimeException) { TransientContentParse.Refused(TransientContentRefusal.MALFORMED_CALLBACK) }
    }
}

/** No reliance on DocumentsContract recognition, no broad provider permission,
 * no file opening. Run only on the bounded worker via the handoff. */
internal class AndroidTransientContentMetadataResolver(private val context: Context,
    private val mode: TransientContentMode = TransientContentMode.DIRECT,
    private val workerLease: () -> Boolean) :
    TransientContentMetadataResolver {
    private fun live(): Boolean = try { workerLease() } catch (_: RuntimeException) { false }

    private fun exact(raw: String): Uri? {
        if (!BuildConfig.STAGING_ONLY || !live() || Looper.myLooper() == Looper.getMainLooper() ||
            TransientContentUri.classifyForMode(raw, mode) != null) return null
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

    override fun queryOpenableMetadata(uri: String): TransientOpenableMetadata? {
        val exact = exact(uri) ?: return null
        if (!hasExactReadGrant(uri)) return null
        val projection = arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE)
        val fields = context.contentResolver.query(exact, projection, null, null, null)?.use { row ->
            if (!hasExactReadGrant(uri) || !row.moveToFirst() || !hasExactReadGrant(uri)) return@use null
            val nameColumn = row.getColumnIndex(OpenableColumns.DISPLAY_NAME)
            if (nameColumn < 0 || row.isNull(nameColumn) || row.getType(nameColumn) != Cursor.FIELD_TYPE_STRING)
                return@use null
            val name = row.getString(nameColumn)
            if (!transientFixtureNameMatches(mode, name)) return@use null
            val sizeColumn = row.getColumnIndex(OpenableColumns.SIZE)
            val size = if (sizeColumn < 0 || row.isNull(sizeColumn)) null else {
                if (row.getType(sizeColumn) != Cursor.FIELD_TYPE_INTEGER) return@use null
                row.getLong(sizeColumn)
            }
            if (!hasExactReadGrant(uri) || row.moveToNext() || !hasExactReadGrant(uri)) null else TransientOpenableMetadata(name, size)
        }
        return fields?.takeIf { hasExactReadGrant(uri) }
    }

    override fun declaredMimeType(uri: String): String? {
        val exact = exact(uri) ?: throw SecurityException("Invalid test locator")
        if (!hasExactReadGrant(uri)) throw SecurityException("Test read grant unavailable")
        val declared = context.contentResolver.getType(exact)
        if (!hasExactReadGrant(uri)) throw SecurityException("Test read grant unavailable")
        return declared
    }
}
