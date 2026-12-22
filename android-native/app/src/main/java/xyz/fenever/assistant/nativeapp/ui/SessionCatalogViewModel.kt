package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.runtime.State
import androidx.compose.runtime.mutableStateOf
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import xyz.fenever.assistant.nativeapp.SessionSummary

internal class SessionCatalogViewModel(val identity: RenewalIdentity,
                                       warm: Boolean, initial: List<SessionSummary>) : ViewModel() {
    private val _sessions = mutableStateOf(if (warm) initial.toList() else emptyList())
    val sessionsState: State<List<SessionSummary>> = _sessions
    val catalog = SessionCatalogState<SessionSummary>(identity, warm) { _sessions.value = it }

    override fun onCleared() {
        catalog.dispose()
        super.onCleared()
    }

    companion object {
        fun obtain(store: ViewModelStore, identity: RenewalIdentity, warm: Boolean,
                   initial: List<SessionSummary>): SessionCatalogViewModel {
            val factory = object : ViewModelProvider.Factory {
                @Suppress("UNCHECKED_CAST")
                override fun <T : ViewModel> create(modelClass: Class<T>): T {
                    require(modelClass == SessionCatalogViewModel::class.java)
                    return SessionCatalogViewModel(identity, warm, initial) as T
                }
            }
            return ViewModelProvider(store, factory)[SessionCatalogViewModel::class.java].also {
                check(it.identity == identity)
            }
        }
    }
}
