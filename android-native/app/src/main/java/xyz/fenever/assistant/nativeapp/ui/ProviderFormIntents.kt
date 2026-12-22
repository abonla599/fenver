package xyz.fenever.assistant.nativeapp.ui
internal class ProviderFormIntents {
    internal class Ticket(val revision: Long)
    private var mounted = true
    private var revision = 0L
    private var latestResult: Ticket? = null
    private var saving: Ticket? = null
    fun changed() { if (mounted) { revision++; latestResult = null } }
    fun beginTest(): Ticket? = if (mounted) Ticket(revision).also { latestResult = it } else null
    fun beginSave(): Ticket? = if (mounted && saving == null) Ticket(revision).also { saving = it; latestResult = it } else null
    fun currentResult(ticket: Ticket) = mounted && ticket.revision == revision && latestResult === ticket
    fun currentSave(ticket: Ticket) = mounted && ticket.revision == revision && saving === ticket
    fun finishSave(ticket: Ticket) { if (saving === ticket) saving = null }
    fun dispose() { mounted = false; saving = null; latestResult = null }
}
