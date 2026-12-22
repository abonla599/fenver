package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.runtime.State
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.structuralEqualityPolicy
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore
import kotlinx.coroutines.Job
import xyz.fenever.assistant.nativeapp.MessageScope

/** One mounted exact turn gate. Legacy stream coroutine still owns canonical
 * terminal policy; no second busy/preparing state is written by the UI. */
internal class StreamExecutionViewModel(val identity: TurnIdentity) : ViewModel() {
    private val phase = mutableStateOf<TurnPhase?>(null)
    val lifecycle = StreamTurnLifecycle(identity) { phase.value = it }
    val busyState: State<Boolean> = derivedStateOf(structuralEqualityPolicy()) {
        phase.value == TurnPhase.OPENING_OR_STREAMING || phase.value == TurnPhase.RECONCILING
    }
    val preparingState: State<Boolean> = derivedStateOf(structuralEqualityPolicy()) {
        phase.value == TurnPhase.PREPARING
    }
    private val approval = mutableStateOf<ApprovalState?>(null)
    val approvalState: State<ApprovalState?> = approval
    val actions = StreamExecutionActions<MessageScope, Job> { approval.value = it }
    override fun onCleared() {
        actions.dispose()
        lifecycle.dispose()
        super.onCleared()
    }
    companion object {
        fun obtain(store: ViewModelStore, owner: String, server: String): StreamExecutionViewModel =
            ViewModelProvider(store, object : ViewModelProvider.Factory {
                @Suppress("UNCHECKED_CAST")
                override fun <T : ViewModel> create(modelClass: Class<T>): T {
                    require(modelClass == StreamExecutionViewModel::class.java)
                    return StreamExecutionViewModel(newTurnIdentity(owner, server)) as T
                }
            })[StreamExecutionViewModel::class.java]
    }
}
