package xyz.fenever.assistant.nativeapp.ui

import xyz.fenever.assistant.nativeapp.RenewalIdentity

/** Scope captured before microphone, permission or system activity launch.
 * The same immutable ticket accompanies accepted recognition through send
 * preparation. A same-generation token renewal is supported by the existing
 * send scope; a re-login, owner/server switch or navigation change is not. */
internal data class VoiceOrigin(val navigation: SessionReadTicket, val identity: RenewalIdentity) {
    fun current(currentIdentity: RenewalIdentity, navigationCurrent: (SessionReadTicket) -> Boolean): Boolean =
        identity == currentIdentity && navigationCurrent(navigation)
}

/** Late same-origin speech is an editable draft, not authorization to relay. */
internal fun retainVoiceTranscript(existing: String, transcript: String): String = when {
    transcript.isBlank() || existing.trim() == transcript.trim() -> existing
    existing.isEmpty() -> transcript
    else -> existing + "\n" + transcript
}
