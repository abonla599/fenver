package xyz.fenever.assistant.nativeapp.ui

data class ApprovalState(
    val ticketId: String,
    val toolName: String,
    val planSummary: String,
    val expiresAt: Double,
    val resolved: Boolean = false,
    val decision: String = "",  // "allow" / "reject" / "timeout" / "unknown"
    val submitting: Boolean = false,
)

internal class ApprovalCommand<S : Any, J : Any>(
    val owner: StreamControlSlot.Owner<S, J>,
    val rendered: ApprovalState,
    val submitting: ApprovalState,
    val decision: String,
)

/** The existing synchronized run slot is the single job/run owner. Main owns
 * presentation and action claims, IO may publish run ID through the slot.
 * No request is dispatched here; network and terminal policy remain scoped. */
internal class StreamExecutionActions<S : Any, J : Any>(
    private val publish: (ApprovalState?) -> Unit,
) {
    private val slot = StreamControlSlot<S, J>()
    val active get() = slot.active
    private var approval: ApprovalState? = null
    private fun present(value: ApprovalState?) { approval = value; publish(value) }
    fun begin(scope: S, job: J, sid: String, epoch: Int): StreamControlSlot.Owner<S, J> {
        val owner = slot.begin(scope, job, sid, epoch)
        try { present(null) } catch (e: Exception) { slot.release(owner); throw e }
        return owner
    }
    fun current(owner: StreamControlSlot.Owner<S, J>) = slot.current(owner)
    fun observeRun(owner: StreamControlSlot.Owner<S, J>, id: String) = slot.observeRun(owner, id)
    fun claimStop(owner: StreamControlSlot.Owner<S, J>) = slot.claimStop(owner)
    fun detach(owner: StreamControlSlot.Owner<S, J>): J? = slot.detach(owner)
    fun clearApproval(owner: StreamControlSlot.Owner<S, J>) {
        if (current(owner)) present(null)
    }
    fun observeApproval(owner: StreamControlSlot.Owner<S, J>, value: ApprovalState) {
        if (current(owner) && owner.observeApproval(value.ticketId)) present(value)
    }
    private fun owns(owner: StreamControlSlot.Owner<S, J>, rendered: ApprovalState) =
        current(owner) && owner.isApproval(rendered.ticketId) && approval === rendered
    fun claimApproval(owner: StreamControlSlot.Owner<S, J>, rendered: ApprovalState,
                      decision: String, nowMs: Long, scopeCurrent: Boolean): ApprovalCommand<S, J>? {
        if (!owns(owner, rendered) || rendered.resolved || rendered.submitting) return null
        if (decision == "__timeout__") {
            if (owner.claimApproval(rendered.ticketId)) present(rendered.copy(resolved = true, decision = "timeout"))
            return null
        }
        if (decision != "allow" && decision != "reject") return null
        if (nowMs >= rendered.expiresAt * 1000) {
            if (owner.claimApproval(rendered.ticketId)) present(rendered.copy(resolved = true, decision = "timeout"))
            return null
        }
        if (!scopeCurrent || !owner.claimApproval(rendered.ticketId)) return null
        val submitting = rendered.copy(submitting = true)
        present(submitting)
        return ApprovalCommand(owner, rendered, submitting, decision)
    }
    fun owns(command: ApprovalCommand<S, J>) = owns(command.owner, command.submitting)
    fun completeApproval(command: ApprovalCommand<S, J>, confirmed: Boolean) {
        if (owns(command)) present(command.rendered.copy(resolved = true,
            decision = if (confirmed) command.decision else "unknown"))
    }
    fun end(owner: StreamControlSlot.Owner<S, J>) {
        if (current(owner)) {
            try { present(null) } finally { slot.release(owner) }
        }
    }
    fun dispose() { slot.dispose(); present(null) }
}
