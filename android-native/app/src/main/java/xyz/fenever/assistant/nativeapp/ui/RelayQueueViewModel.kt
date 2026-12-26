package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.runtime.mutableStateMapOf
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore
import xyz.fenever.assistant.nativeapp.RenewalIdentity

internal data class QueueOrigin(val identity: RenewalIdentity, val ticket: SessionReadTicket, val key: String)

internal class RelayQueueViewModel : ViewModel() {
    val queue = RelayQueueBuckets(
        mutableStateMapOf<String, List<QueuedMsg>>(), mutableStateMapOf<String, Boolean>(),
        QueuedMsg::id, { it.text.length })
    val dispatch = RelayDispatchSlot<QueuedMsg, QueueOrigin>()
    fun claim(item: QueuedMsg, origin: QueueOrigin, head: Boolean): RelayDispatch<QueuedMsg, QueueOrigin>? {
        val claim = dispatch.claim(item, origin) ?: return null
        if (!(if (head) queue.takeHead(origin.key, item) else queue.take(origin.key, item))) {
            dispatch.restoreUnaccepted(claim)
            return null
        }
        return claim
    }
    fun restore(claim: RelayDispatch<QueuedMsg, QueueOrigin>) {
        if (dispatch.restoreUnaccepted(claim)) queue.retain(claim.origin.key, claim.item)
    }
    fun restoreBeforeNetwork(claim: RelayDispatch<QueuedMsg, QueueOrigin>): Boolean {
        if (!dispatch.restoreAcceptedBeforeNetwork(claim)) return false
        queue.retain(claim.origin.key, claim.item)
        return true
    }
    fun reserveInterrupt(item: QueuedMsg, origin: QueueOrigin, turn: TurnTicket): Boolean {
        val claim = dispatch.reserveInterrupt(item, origin, turn) ?: return false
        if (!queue.take(origin.key, item)) {
            dispatch.takeInterrupt(turn)
            return false
        }
        return true
    }
    fun clear() { dispatch.clear(); queue.clear() }
    override fun onCleared() {
        clear()
        super.onCleared()
    }
    companion object {
        fun obtain(store: ViewModelStore): RelayQueueViewModel =
            ViewModelProvider(store, object : ViewModelProvider.Factory {
                @Suppress("UNCHECKED_CAST")
                override fun <T : ViewModel> create(modelClass: Class<T>): T {
                    require(modelClass == RelayQueueViewModel::class.java)
                    return RelayQueueViewModel() as T
                }
            })[RelayQueueViewModel::class.java]
    }
}
