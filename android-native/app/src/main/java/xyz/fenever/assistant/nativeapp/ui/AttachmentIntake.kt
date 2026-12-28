package xyz.fenever.assistant.nativeapp.ui

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import xyz.fenever.assistant.nativeapp.Api
import xyz.fenever.assistant.nativeapp.MessageScope
import xyz.fenever.assistant.nativeapp.UploadInfo

internal data class AttachmentLaunch(
    val navigation: SessionReadTicket,
    val scope: MessageScope,
    val imageHint: Boolean = false,
    // Bound to the exact visible composer before a picker opens; reply focus
    // can change without navigation changing. Once a result is accepted, IO
    // uses only the original reserved row token, not this editor activation.
    val editorLease: Any,
)
internal data class AttachmentPayload(val bytes: ByteArray, val name: String, val mime: String)
internal data class AttachmentPick(
    val label: String,
    val image: Boolean,
    val grantCurrent: () -> Boolean,
    val read: (() -> Boolean) -> AttachmentPayload,
)

/** Reserve exactly one platform-result slot before launching. The host supplies
 * its current mounted navigation/identity guard and is responsible for disposing
 * the slot on unmount. A stale request cannot report an error into a new host. */
internal fun launchAttachmentPicker(slot: ExternalInputSlot<AttachmentLaunch>, ticket: AttachmentLaunch,
                                    attachmentCurrent: (AttachmentLaunch) -> Boolean,
                                    launch: () -> Unit, onFailure: (Exception) -> Unit) {
    if (!attachmentCurrent(ticket) || !slot.begin(ticket)) return
    try {
        launch()
    } catch (e: Exception) {
        slot.cancel(ticket)
        if (attachmentCurrent(ticket)) onFailure(e)
    }
}

/** Complete one consumed picker/camera callback, never replay it and never
 * resolve credentials from the new current account. Caller-owned publication
 * checks stay on Main; only the immutable transport lease is checked on the IO
 * dispatcher before interpreting the selected bytes. The API transport itself
 * independently rechecks the captured lease at its I/O boundary.
 *
 * The host still owns the draft and may append only through onAccepted, called
 * synchronously after a fresh authority check. Every error is also scope-gated.
 */
internal suspend fun completeAttachmentUpload(
    ticket: AttachmentLaunch,
    attachmentCurrent: (AttachmentLaunch) -> Boolean,
    read: () -> AttachmentPayload,
    onAccepted: (AttItem) -> Unit,
    onFailure: (Exception) -> Unit,
    scopeCurrent: (MessageScope) -> Boolean = { it.current() },
    transport: suspend (AttachmentPayload, MessageScope) -> UploadInfo = { payload, scope ->
        Api.upload(payload.bytes, payload.name, payload.mime, scope)
    },
    ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
    onPrepared: (AttachmentPayload) -> Unit = {},
    grantCurrent: () -> Boolean = { true },
) {
    if (!attachmentCurrent(ticket)) return
    try {
        val payload = withContext(ioDispatcher) {
            if (!scopeCurrent(ticket.scope)) throw CancellationException("attachment scope changed")
            read()
        }
        if (!attachmentCurrent(ticket)) return
        onPrepared(payload)
        if (!attachmentCurrent(ticket)) return
        val u = transport(payload, ticket.scope)
        // A provider can revoke access while the response waits for Main.
        if (!attachmentCurrent(ticket)) return
        if (!grantCurrent()) throw SecurityException("attachment grant retired")
        if (attachmentCurrent(ticket)) onAccepted(AttItem(u.id, u.name, u.kind, u.size))
    } catch (e: CancellationException) {
        throw e
    } catch (e: Exception) {
        if (attachmentCurrent(ticket)) onFailure(e)
    }
}
