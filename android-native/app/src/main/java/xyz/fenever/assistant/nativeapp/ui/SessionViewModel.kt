package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.runtime.mutableStateOf
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore

/** Owns only the screen's single navigation snapshot. The store is scoped to the
 * currently mounted chat host; it is not Activity-global or persisted to SavedState.
 * Existing composition-scoped effects remain with their current lifecycle. */
internal class SessionViewModel<M> private constructor(
    private val owner: String,
    private val server: String,
    initialSessionId: String,
) : ViewModel() {
    private val snapshot = mutableStateOf(SessionNavigationSnapshot<M>(initialSessionId))
    val navigation = SessionNavigation(owner, server, { snapshot.value }, { snapshot.value = it })

    override fun onCleared() {
        navigation.dispose()
        snapshot.value = SessionNavigationSnapshot("", epoch = snapshot.value.epoch + 1)
        super.onCleared()
    }

    companion object {
        @Suppress("UNCHECKED_CAST")
        fun <M> obtain(
            store: ViewModelStore, owner: String, server: String, initialSessionId: String,
        ): SessionViewModel<M> {
            val factory = object : ViewModelProvider.Factory {
                override fun <T : ViewModel> create(modelClass: Class<T>): T {
                    require(modelClass == SessionViewModel::class.java)
                    return SessionViewModel<M>(owner, server, initialSessionId) as T
                }
            }
            val vm = ViewModelProvider(store, factory)[SessionViewModel::class.java] as SessionViewModel<M>
            check(vm.owner == owner && vm.server == server)
            return vm
        }
    }
}
