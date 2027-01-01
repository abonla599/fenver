package xyz.fenever.assistant.nativeapp.ui

/** The open drawer owns only metadata. A missing catalogue never hides sessions.
 * Identity is owned by the enclosing keyed composition; tickets are one-shot. */
internal class ArchiveReadTicket(val tick: Int)
internal class ArchiveMutation(val id: String, val archived: Boolean)
internal data class SessionArchiveDrawerState(
    val tick: Int = -1,
    val ids: Set<String>? = null,
    val read: ArchiveReadTicket? = null,
    val mutation: ArchiveMutation? = null,
) {
    fun enter(openTick: Int): SessionArchiveDrawerState =
        if (tick == openTick) this else copy(tick = openTick, ids = null, read = null)

    fun leave(): SessionArchiveDrawerState = copy(tick = -1, ids = null, read = null)

    fun beginRead(ticket: ArchiveReadTicket): SessionArchiveDrawerState =
        if (tick == ticket.tick && mutation == null) copy(ids = null, read = ticket) else this

    fun finishRead(ticket: ArchiveReadTicket, result: Set<String>?): SessionArchiveDrawerState =
        if (read === ticket && tick == ticket.tick && mutation == null)
            copy(ids = result?.toSet(), read = null) else this

    fun known(openTick: Int): Set<String>? = ids.takeIf { tick == openTick && mutation == null }

    fun visible(openTick: Int, id: String, searching: Boolean, archivedOnly: Boolean): Boolean {
        val confirmed = known(openTick) ?: return true
        return searching || ((id in confirmed) == archivedOnly)
    }

    fun beginMutation(openTick: Int, intent: ArchiveMutation): SessionArchiveDrawerState {
        val confirmed = known(openTick) ?: return this
        if ((intent.id in confirmed) == intent.archived) return this
        return copy(ids = null, read = null, mutation = intent)
    }

    // Acknowledgement is not a catalogue. Regardless of outcome, force a fresh read.
    fun finishMutation(intent: ArchiveMutation): SessionArchiveDrawerState =
        if (mutation === intent) copy(ids = null, read = null, mutation = null) else this
}
