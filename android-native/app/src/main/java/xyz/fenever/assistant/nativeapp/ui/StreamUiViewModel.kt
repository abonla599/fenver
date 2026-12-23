package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.runtime.State
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.structuralEqualityPolicy
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore

internal data class TraceStats(val size: Int, val chars: Int)
internal data class StreamNotice(val text: String = "", val error: Boolean = false)

/** Mounted presentation owner only. The existing exact run/terminal authority
 * still drives this state. No network work or credentials live in this VM. */
internal class StreamUiViewModel : ViewModel() {
    private var mounted = true
    private val text = mutableStateOf<String?>(null)
    private val active = mutableStateOf(false)
    private val trace = mutableStateOf(emptyList<TraceItem>())
    private val traceOpen = mutableStateOf(true)
    private var touched = false
    private val notice = mutableStateOf(StreamNotice())
    val textState: State<String?> = text
    val activeState: State<Boolean> = active
    val traceState: State<List<TraceItem>> = trace
    val traceOpenState: State<Boolean> = traceOpen
    val visibleState: State<Boolean> = derivedStateOf(structuralEqualityPolicy()) { text.value != null }
    val traceStatsState: State<TraceStats> = derivedStateOf(structuralEqualityPolicy()) {
        TraceStats(trace.value.size, trace.value.sumOf { it.text.length })
    }
    val noticeState: State<StreamNotice> = notice
    val statusState: State<String> = derivedStateOf(structuralEqualityPolicy()) { notice.value.text }
    val statusErrorState: State<Boolean> = derivedStateOf(structuralEqualityPolicy()) { notice.value.error }

    fun begin() {
        if (!mounted) return
        text.value = ""
        active.value = true
        trace.value = emptyList()
        traceOpen.value = true
        touched = false
    }
    fun publishText(value: String) {
        if (mounted && active.value && text.value != null && text.value != value) text.value = value
    }
    fun publishTrace(value: StreamTraceBuffer) {
        if (mounted && active.value && text.value != null) trace.value = value.liveSnapshot()
    }
    fun toggleTrace() {
        if (!mounted || !active.value || text.value == null) return
        touched = true
        traceOpen.value = !traceOpen.value
    }
    fun settledExpanded(): Boolean = touched && traceOpen.value
    fun hideOrphan() {
        if (!mounted) return
        text.value = null
        trace.value = emptyList()
    }
    fun finish() {
        if (!mounted) return
        hideOrphan()
        active.value = false
    }
    fun setStatus(value: String, error: Boolean = false) {
        if (mounted) notice.value = StreamNotice(value, error)
    }
    override fun onCleared() {
        finish()
        mounted = false
        notice.value = StreamNotice()
        super.onCleared()
    }
    companion object {
        fun obtain(store: ViewModelStore): StreamUiViewModel =
            ViewModelProvider(store, object : ViewModelProvider.Factory {
                @Suppress("UNCHECKED_CAST")
                override fun <T : ViewModel> create(modelClass: Class<T>): T {
                    require(modelClass == StreamUiViewModel::class.java)
                    return StreamUiViewModel() as T
                }
            })[StreamUiViewModel::class.java]
    }
}
