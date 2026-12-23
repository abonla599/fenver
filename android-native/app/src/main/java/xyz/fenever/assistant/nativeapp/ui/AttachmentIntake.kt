package xyz.fenever.assistant.nativeapp.ui

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import xyz.fenever.assistant.nativeapp.Api
import xyz.fenever.assistant.nativeapp.MessageScope
import xyz.fenever.assistant.nativeapp.UploadInfo

internal data class AttachmentLaunch(val navigation: SessionReadTicket, val scope: MessageScope)
internal data class AttachmentPayload(val bytes: ByteArray, val name: String, val mime: String)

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
 * resolve credentials from the new current account. Navigation checks stay
 * on the caller's dispatcher; only the transport lease is checked on the IO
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
) {
    if (!attachmentCurrent(ticket)) return
    try {
        val payload = withContext(ioDispatcher) {
            if (!scopeCurrent(ticket.scope)) throw CancellationException("attachment scope changed")
            read()
        }
        if (!attachmentCurrent(ticket)) return
        val u = transport(payload, ticket.scope)
        if (attachmentCurrent(ticket)) onAccepted(AttItem(u.id, u.name, u.kind, u.size))
    } catch (e: CancellationException) {
        throw e
    } catch (e: Exception) {
        if (attachmentCurrent(ticket)) onFailure(e)
    }
}
