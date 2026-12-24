package xyz.fenever.assistant.nativeapp.ui

import xyz.fenever.assistant.nativeapp.RenewalIdentity
import java.security.MessageDigest

/** Immutable v1 fallback order matches the server for old servers and old users.
 * New-server registration's persisted random assignment is authoritative. */
internal fun stableAvatarFallback(owner: String): AvatarPreset? {
    if (owner.isBlank()) return null
    val digest = MessageDigest.getInstance("SHA-256").digest(owner.toByteArray(Charsets.UTF_8))
    // First eight bytes, unsigned big-endian, modulo eight.
    return AvatarPreset.entries[(digest[7].toInt() and 0xff) % 8]
}

internal class AvatarEditorTicket internal constructor(internal val identity: RenewalIdentity)
internal class AvatarRequestTicket internal constructor(internal val identity: RenewalIdentity)

/** A mounted account owns the profile and its one editor. Selection is not
 * authorization to save; writes are explicit, single-flight and never replayed. */
internal class AvatarAuthority(private val identity: RenewalIdentity) {
    private var mounted = true
    private var editor: AvatarEditorTicket? = null
    private var read: AvatarRequestTicket? = null
    private var write: AvatarRequestTicket? = null
    fun current(active: RenewalIdentity) = mounted && identity.owner.isNotBlank() &&
        identity.server.isNotBlank() && active == identity

    fun beginRead(active: RenewalIdentity): AvatarRequestTicket? =
        if (current(active) && write == null && editor == null && read == null)
            AvatarRequestTicket(identity).also { read = it } else null
    fun readCurrent(ticket: AvatarRequestTicket, active: RenewalIdentity) =
        current(active) && read === ticket && write == null && editor == null
    fun finishRead(ticket: AvatarRequestTicket) { if (read === ticket) read = null }

    fun openEditor(active: RenewalIdentity, editable: Boolean): AvatarEditorTicket? =
        if (current(active) && editable && editor == null && write == null && read == null)
            AvatarEditorTicket(identity).also { editor = it } else null
    fun editorCurrent(ticket: AvatarEditorTicket, active: RenewalIdentity) =
        current(active) && editor === ticket
    fun selectionCurrent(ticket: AvatarEditorTicket, active: RenewalIdentity) =
        editorCurrent(ticket, active) && write == null
    fun closeEditor(ticket: AvatarEditorTicket): Boolean {
        if (editor !== ticket || write != null) return false
        editor = null
        return true
    }

    fun beginSave(ticket: AvatarEditorTicket, active: RenewalIdentity, editable: Boolean): AvatarRequestTicket? =
        if (editable && selectionCurrent(ticket, active))
            AvatarRequestTicket(identity).also { write = it; read = null } else null
    fun saveCurrent(ticket: AvatarRequestTicket, active: RenewalIdentity) =
        current(active) && write === ticket && editor != null
    fun finishSave(ticket: AvatarRequestTicket, success: Boolean): Boolean {
        if (write !== ticket) return false
        write = null
        if (success) editor = null
        return true
    }
    fun dispose() { mounted = false; editor = null; read = null; write = null }
}
