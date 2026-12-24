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


/** This accepted speech owns at most one draft recovery, never another send.
 * A blank draft may move only with the original preparation ticket and a
 * successfully published, still-current creation in the same mounted host.
 * A user edit during the await is not a different composer: keep its text.
 */
internal class VoicePreparationDraft(private val origin: VoiceOrigin,
                                     private val preparation: TurnTicket,
                                     private val transcript: String) {
    private val original = origin.navigation
    private var destination = original
    private var finished = false
    private val validPreparation = original.owner.isNotBlank() && original.server.isNotBlank() &&
        original.owner == origin.identity.owner &&
        original.server == origin.identity.server &&
        preparation.scope.identity.owner == original.owner &&
        preparation.scope.identity.server == original.server &&
        preparation.scope.sessionId == original.sessionId &&
        preparation.scope.epoch == original.epoch

    fun bindCreatedSession(rebound: TurnTicket, created: SessionReadTicket,
                           currentIdentity: RenewalIdentity,
                           navigationCurrent: (SessionReadTicket) -> Boolean): Boolean {
        if (finished || !validPreparation || destination != original ||
            original.sessionId.isNotEmpty() || created.sessionId.isBlank() ||
            origin.identity != currentIdentity || created.host !== original.host ||
            created.owner != original.owner || created.server != original.server ||
            created.epoch != original.epoch ||
            rebound != preparation.copy(scope = preparation.scope.copy(sessionId = created.sessionId)) ||
            !navigationCurrent(created)) return false
        destination = created
        return true
    }

    /** Null means do not touch the composer. Once a transport may have started,
     * or this action's scope is stale, even a second recovery attempt is inert.
     */
    fun restoreBeforeTransport(transportStarted: Boolean, currentIdentity: RenewalIdentity,
                               navigationCurrent: (SessionReadTicket) -> Boolean,
                               composerOwned: Boolean, existing: String): String? {
        if (finished) return null
        finished = true
        if (transportStarted || !validPreparation || !composerOwned ||
            origin.identity != currentIdentity || !navigationCurrent(destination)) return null
        return retainVoiceTranscript(existing, transcript)
    }
}
