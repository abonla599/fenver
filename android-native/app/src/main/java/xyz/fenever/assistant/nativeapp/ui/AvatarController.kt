package xyz.fenever.assistant.nativeapp.ui

import android.graphics.Bitmap
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import kotlinx.coroutines.CancellationException
import xyz.fenever.assistant.nativeapp.AvatarChoice
import xyz.fenever.assistant.nativeapp.AvatarRepository
import xyz.fenever.assistant.nativeapp.LoadedAvatar
import xyz.fenever.assistant.nativeapp.Prefs
import xyz.fenever.assistant.nativeapp.RenewalIdentity

internal class AvatarDisplay(val preset: AvatarPreset?, val photo: Bitmap? = null) {
    val hasGraphic: Boolean get() = preset != null || photo != null
}

/** One account mount, shared by the top bar and profile/editor. No chat state. */
internal class AvatarController(private val identity: RenewalIdentity) {
    private val authority = AvatarAuthority(identity)
    private val cached = Prefs.cachedAvatar(identity)
    var display by mutableStateOf(AvatarDisplay(
        if (cached != null) AvatarPreset.fromId(cached.preset_id) else stableAvatarFallback(identity.owner)))
        private set
    var editable by mutableStateOf(false)
        private set
    var loading by mutableStateOf(false)
        private set
    var refreshNeeded by mutableStateOf(false)
        private set
    var saving by mutableStateOf(false)
        private set
    var note by mutableStateOf<String?>(null)
        private set
    var editor by mutableStateOf<AvatarEditorTicket?>(null)
        private set

    private fun active() = Prefs.requestIdentity()
    fun selectionCurrent(ticket: AvatarEditorTicket) = authority.selectionCurrent(ticket, active())

    private fun publish(result: LoadedAvatar) {
        val descriptor = result.descriptor
        if (descriptor == null) {
            // Old backend: stable display-only default. Never pretend a local
            // photo/preset selection has been synchronized.
            display = AvatarDisplay(stableAvatarFallback(identity.owner))
            editable = false
            refreshNeeded = false
            note = "当前服务端版本暂不支持修改头像，请更新后再试。"
            return
        }
        // Caller proved mounted read/save ownership immediately before publishing.
        runCatching { Prefs.rememberAvatar(identity, descriptor) }
        display = AvatarDisplay(AvatarPreset.fromId(descriptor.preset_id), result.image)
        editable = descriptor.editable
        refreshNeeded = result.imageUnavailable
        note = when {
            result.imageUnavailable -> "头像照片暂未加载，请刷新。"
            !descriptor.editable -> "当前账号暂不支持修改头像。"
            else -> null
        }
    }

    suspend fun load() {
        val ticket = authority.beginRead(active()) ?: return
        loading = true
        refreshNeeded = false
        editable = false
        note = null
        try {
            val result = AvatarRepository.load(identity)
            if (authority.readCurrent(ticket, active())) publish(result)
        } catch (e: CancellationException) { throw e }
        catch (_: Exception) {
            if (authority.readCurrent(ticket, active())) {
                refreshNeeded = true
                note = "头像暂未加载，请刷新后再试。"
            }
        } finally {
            if (authority.readCurrent(ticket, active())) loading = false
            authority.finishRead(ticket)
        }
    }

    fun openEditor() {
        val ticket = authority.openEditor(active(), editable) ?: return
        editor = ticket
        note = null
    }
    fun closeEditor(ticket: AvatarEditorTicket): Boolean {
        if (!authority.closeEditor(ticket)) return false
        if (editor === ticket) editor = null
        return true
    }

    suspend fun save(ticket: AvatarEditorTicket, choice: AvatarChoice) {
        val operation = authority.beginSave(ticket, active(), editable) ?: return
        saving = true
        note = null
        var success = false
        try {
            val result = AvatarRepository.save(identity, choice)
            if (authority.saveCurrent(operation, active())) {
                publish(result)
                success = true
                if (!result.imageUnavailable) note = "头像已保存。"
            }
        } catch (e: CancellationException) { throw e }
        catch (_: Exception) {
            if (authority.saveCurrent(operation, active())) {
                // An uncertain PUT is never replayed. Close the editor and
                // explicitly refresh before making another edit.
                editable = false
                refreshNeeded = true
                note = "头像保存结果未确认，请返回并刷新后再试。"
            }
        } finally {
            if (authority.saveCurrent(operation, active())) {
                saving = false
                if (success && editor === ticket) editor = null
            }
            authority.finishSave(operation, success)
        }
    }

    fun dispose() {
        authority.dispose()
        editable = false
        loading = false
        saving = false
        editor = null
        display = AvatarDisplay(null)
    }
}
