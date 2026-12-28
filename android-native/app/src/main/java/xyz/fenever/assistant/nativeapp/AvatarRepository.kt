package xyz.fenever.assistant.nativeapp

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.decodeFromString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import okhttp3.OkHttpClient
import java.net.URLEncoder
import java.util.concurrent.TimeUnit
import xyz.fenever.assistant.nativeapp.ui.AvatarPreset

@Serializable
internal data class AvatarDescriptor(val preset_id: String, val custom: Boolean,
                                     val revision: String, val editable: Boolean) {
    fun valid(): Boolean = preset_id.matches(Regex("[a-z0-9_-]{1,48}")) &&
        (revision == "p-$preset_id" && !custom || revision.matches(Regex("r-[0-9a-f]{32}")))
}

/** Photo bytes are not auth DTO data and never part of a printable data class. */
internal class LoadedAvatar(val descriptor: AvatarDescriptor?, val image: Bitmap? = null,
                           val imageUnavailable: Boolean = false)
internal sealed interface AvatarChoice {
    data class Preset(val value: AvatarPreset) : AvatarChoice
    class Photo(bytes: ByteArray, val preview: Bitmap) : AvatarChoice {
        val bytes: ByteArray = bytes.copyOf()
    }
}

/** No calls to chat attachments, model APIs or generic auth-retrying requests. */
internal object AvatarRepository {
    private val json = Json { ignoreUnknownKeys = true }
    // Unlike the editor's mount-local authority, this lane survives account
    // remounts. A second edit by the same owner cannot overtake an in-flight PUT just
    // because the old dialog has already closed. Revalidate the scope only
    // after admission; cancellation while waiting cannot send a stale write.
    private val writes = AvatarWriteLane()
    private val transport = AvatarTransport(OkHttpClient.Builder()
        .stagingBoundary()
        .connectTimeout(10, TimeUnit.SECONDS).readTimeout(15, TimeUnit.SECONDS)
        .writeTimeout(15, TimeUnit.SECONDS).callTimeout(30, TimeUnit.SECONDS).build())

    private fun scope(identity: RenewalIdentity): MessageScope {
        val captured = Prefs.latestRenewalScope(identity) ?: throw AvatarRequestFailed()
        return MessageScope(identity.owner, identity.server, captured)
    }
    private fun get(path: String, scope: MessageScope) =
        transport.exchange(path, null, null, scope.server, scope.token, scope::current)

    private fun descriptor(response: AvatarResponse): AvatarDescriptor {
        if (response.status != 200) throw AvatarRequestFailed()
        val value = json.decodeFromString<AvatarDescriptor>(response.bytes.decodeToString())
        if (!value.valid()) throw AvatarRequestFailed()
        return value
    }

    private fun canonicalImage(value: AvatarDescriptor, scope: MessageScope): Bitmap {
        val revision = URLEncoder.encode(value.revision, "UTF-8")
        val response = get("$AVATAR_IMAGE_PATH?revision=$revision", scope)
        if (response.status != 200 || response.mime != "image/png" ||
            response.revision != value.revision || response.bytes.isEmpty()) throw AvatarRequestFailed()
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(response.bytes, 0, response.bytes.size, bounds)
        if (bounds.outWidth !in 1..512 || bounds.outHeight !in 1..512)
            throw AvatarRequestFailed()
        return BitmapFactory.decodeByteArray(response.bytes, 0, response.bytes.size)
            ?: throw AvatarRequestFailed()
    }

    private fun loadImage(value: AvatarDescriptor, scope: MessageScope,
                          verifiedImage: Bitmap? = null): LoadedAvatar {
        if (!value.custom) return LoadedAvatar(value)
        if (verifiedImage != null) {
            if (!scope.current()) throw AvatarRequestFailed()
            return LoadedAvatar(value, verifiedImage)
        }
        val image = try { canonicalImage(value, scope) }
        catch (e: CancellationException) { throw e }
        catch (_: Exception) {
            if (!scope.current()) throw AvatarRequestFailed()
            return LoadedAvatar(value, imageUnavailable = true)
        }
        return LoadedAvatar(value, image)
    }

    suspend fun load(identity: RenewalIdentity, previous: AvatarRevisionImage<Bitmap>? = null): LoadedAvatar =
        withContext(Dispatchers.IO) {
            val captured = scope(identity)
            val response = get(AVATAR_PATH, captured)
            if (response.status == 404) return@withContext LoadedAvatar(null)
            val value = descriptor(response)
            // Still fetch the owner's metadata each time. A changed or
            // unconfirmed revision always requires the canonical image GET.
            val verifiedImage = previous?.reuse(identity, value.revision, value.custom)
            loadImage(value, captured, verifiedImage)
        }

    suspend fun save(identity: RenewalIdentity, choice: AvatarChoice): LoadedAvatar = writes.run(identity.owner) {
        withContext(Dispatchers.IO) {
            val captured = scope(identity)
            val response = when (choice) {
                is AvatarChoice.Preset -> transport.exchange(AVATAR_PATH,
                    buildJsonObject { put("preset_id", choice.value.id) }.toString().toByteArray(),
                    "application/json", captured.server, captured.token, captured::current)
                is AvatarChoice.Photo -> transport.exchange(AVATAR_IMAGE_PATH, choice.bytes,
                    "image/png", captured.server, captured.token, captured::current)
            }
            val saved = descriptor(response)
            if (choice is AvatarChoice.Preset && (saved.custom || saved.preset_id != choice.value.id) ||
                choice is AvatarChoice.Photo && !saved.custom) throw AvatarRequestFailed()
            // Use the canonical saved revision; do not claim a locally prepared
            // photo is the currently server-confirmed avatar without fetching it.
            loadImage(saved, captured)
        }
    }
}
