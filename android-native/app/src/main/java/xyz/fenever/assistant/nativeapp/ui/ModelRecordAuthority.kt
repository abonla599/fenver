package xyz.fenever.assistant.nativeapp.ui
internal class ModelRecordTicket(val scope: ProviderScopeKey)
internal class ModelRecordAuthority(private val mount: ProviderScopeKey?) {
    private var mounted = true
    private var latest: ModelRecordTicket? = null
    private var proof: ProviderScopeKey? = null
    fun begin(active: ProviderScopeKey?): ModelRecordTicket? {
        if (!mounted || active == null || !active.sameMountAs(mount)) return null
        return ModelRecordTicket(active).also { latest = it }
    }
    fun current(ticket: ModelRecordTicket, active: ProviderScopeKey?) = mounted && latest === ticket && ticket.scope == active && ticket.scope.sameMountAs(mount)
    fun publish(ticket: ModelRecordTicket, active: ProviderScopeKey?): Boolean {
        if (!current(ticket, active)) return false
        proof = ticket.scope; latest = null; return true
    }
    fun provenFor(active: ProviderScopeKey?) = mounted && active != null && proof == active
    fun invalidate() { latest = null; proof = null }
    fun dispose() { mounted = false; invalidate() }
}
