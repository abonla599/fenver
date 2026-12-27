package xyz.fenever.assistant.nativeapp.ui

import android.graphics.Bitmap
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import kotlinx.coroutines.CancellationException
import xyz.fenever.assistant.nativeapp.AvatarChoice
import xyz.fenever.assistant.nativeapp.AvatarRepository
import xyz.fenever.assistant.nativeapp.AvatarRevisionImage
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
    private val presentation = AvatarPresentation(AvatarDisplay(
        if (cached != null) AvatarPreset.fromId(cached.preset_id) else stableAvatarFallback(identity.owner)))
    private var confirmedImage: AvatarRevisionImage<Bitmap>? = null
    private var mountedDisplay by mutableStateOf(presentation.display)
    // Account changes can precede Compose disposal of the previous mount.
    var display: AvatarDisplay
        get() = if (authority.current(active())) mountedDisplay else AvatarDisplay(null)
        private set(value) { mountedDisplay = value }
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

    private fun publish(result: LoadedAvatar, operation: AvatarRequestTicket? = null): Boolean {
        val descriptor = result.descriptor
        val confirmed = if (descriptor == null) AvatarDisplay(stableAvatarFallback(identity.owner))
            else AvatarDisplay(AvatarPreset.fromId(descriptor.preset_id), result.image)
        val accepted = if (operation == null) presentation.publishRead(confirmed)
            else presentation.confirm(operation, confirmed)
        if (!accepted) return false
        display = presentation.display
        confirmedImage = if (descriptor?.custom == true && result.image != null && !result.imageUnavailable)
            AvatarRevisionImage(identity, descriptor.revision, result.image) else null
        if (descriptor == null) {
            // Old backend: stable display-only default. Never pretend a local
            // photo/preset selection has been synchronized.
            editable = false
            refreshNeeded = false
            note = "当前服务端版本暂不支持修改头像，请更新后再试。"
            return true
        }
        // Caller proved mounted read/save ownership immediately before publishing.
        runCatching { Prefs.rememberAvatar(identity, descriptor) }
        editable = descriptor.editable
        refreshNeeded = result.imageUnavailable
        note = when {
            result.imageUnavailable -> "头像照片暂未加载，请刷新。"
            !descriptor.editable -> "当前账号暂不支持修改头像。"
            else -> null
        }
        return true
    }

    suspend fun load() {
        val ticket = authority.beginRead(active()) ?: return
        loading = true
        refreshNeeded = false
        editable = false
        note = null
        try {
            val result = AvatarRepository.load(identity, confirmedImage)
            if (authority.readCurrent(ticket, active())) publish(result)
        } catch (e: CancellationException) { throw e }
        catch (_: Exception) {
            if (authority.readCurrent(ticket, active())) {
                refreshNeeded = true
                note = "头像暂未加载，请刷新后再试。"
            }
        } finally {
            val current = active()
            if (!authority.current(current)) dispose()
            else if (authority.readCurrent(ticket, current)) loading = false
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
        val preview = when (choice) {
            is AvatarChoice.Preset -> AvatarDisplay(choice.value)
            is AvatarChoice.Photo -> AvatarDisplay(null, choice.preview)
        }
        if (!presentation.begin(operation, preview)) {
            authority.finishSave(operation, success = false)
            return
        }
        saving = true
        display = presentation.display
        note = "头像保存中（预览）…"
        // The mounted authority still owns the single write until settlement.
        // The parent chat's scope survives the editor dialog, so the user can
        // return to account details immediately instead of waiting on IO.
        if (editor === ticket) editor = null
        var success = false
        try {
            val result = AvatarRepository.save(identity, choice)
            if (authority.saveCurrent(operation, active())) {
                success = publish(result, operation)
                if (success && !result.imageUnavailable) note = "头像已保存。"
            }
        } catch (e: CancellationException) { throw e }
        catch (_: Exception) {
            // Handled together with cancellation below: a PUT whose reply did
            // not arrive is uncertain, not permission to send it again.
        } finally {
            val current = active()
            if (!authority.current(current)) dispose()
            else if (authority.saveCurrent(operation, current)) {
                if (!success) {
                    presentation.rollback(operation)
                    display = presentation.display
                    editable = false
                    refreshNeeded = true
                    note = "头像保存结果未确认，请刷新后再试。"
                }
                saving = false
            }
            // The visible editor has already closed. Release its exact
            // authority ticket on failure too, so the user can refresh.
            if (authority.finishSave(operation, success) && !success)
                authority.closeEditor(ticket)
        }
    }

    fun dispose() {
        authority.dispose()
        note = null
        refreshNeeded = false
        editable = false
        loading = false
        saving = false
        editor = null
        confirmedImage = null
        presentation.clear(AvatarDisplay(null))
        display = AvatarDisplay(null)
    }
}
