package xyz.fenever.assistant.nativeapp.ui

import java.util.concurrent.CancellationException
import kotlin.properties.ReadWriteProperty
import kotlin.reflect.KProperty

/** One mounted chat shell's navigation authority. The snapshot storage is supplied
 * by the host (Compose state in production, an in-memory slot in JVM tests).
 * No credentials, Android lifecycle objects or network jobs are retained here.
 * All methods and publication run on the host's main dispatcher. */
internal data class SessionNavigationSnapshot<M>(
    val sessionId: String,
    val epoch: Int = 0,
    val messages: List<M> = emptyList(),
    val loading: Boolean = false,
    val historyAwaitingLoad: Pair<String, Int>? = null,
)

internal data class SessionReadTicket(
    val sessionId: String,
    val epoch: Int,
    val owner: String,
    val server: String,
    val host: Any,
)

internal data class SessionReadResult<M>(val sessionId: String, val messages: List<M>)
internal fun interface SessionReadRepository<M> {
    suspend fun load(ticket: SessionReadTicket): SessionReadResult<M>
}

internal sealed interface SessionReadOutcome {
    data object Applied : SessionReadOutcome
    data object Stale : SessionReadOutcome
    data object MismatchedSession : SessionReadOutcome
    data class Failed(val error: Exception) : SessionReadOutcome
}

internal class SessionNavigation<M>(
    private val owner: String,
    private val server: String,
    private val read: () -> SessionNavigationSnapshot<M>,
    private val write: (SessionNavigationSnapshot<M>) -> Unit,
) {
    private var mounted = true
    private val host = Any()

    fun isMountedCurrent(identityCurrent: () -> Boolean): Boolean = mounted && identityCurrent()

    // Capture a non-read operation without changing the selection or epoch.
    fun capture(): SessionReadTicket = read().let {
        SessionReadTicket(it.sessionId, it.epoch, owner, server, host)
    }

    // Transitional delegates: send/edit/stream still read and mutate the same
    // snapshot; these are aliases, not a second copy of navigation state.
    private fun <V> field(get: (SessionNavigationSnapshot<M>) -> V,
                          set: (SessionNavigationSnapshot<M>, V) -> SessionNavigationSnapshot<M>) =
        object : ReadWriteProperty<Any?, V> {
            override fun getValue(thisRef: Any?, property: KProperty<*>) = get(read())
            override fun setValue(thisRef: Any?, property: KProperty<*>, value: V) {
                if (mounted) write(set(read(), value))
            }
        }

    val sessionId: ReadWriteProperty<Any?, String> = field({ it.sessionId }, { s, v -> s.copy(sessionId = v) })
    val epoch: ReadWriteProperty<Any?, Int> = field({ it.epoch }, { s, v -> s.copy(epoch = v) })
    val messages: ReadWriteProperty<Any?, List<M>> = field({ it.messages }, { s, v -> s.copy(messages = v) })
    val loading: ReadWriteProperty<Any?, Boolean> = field({ it.loading }, { s, v -> s.copy(loading = v) })
    val historyAwaitingLoad: ReadWriteProperty<Any?, Pair<String, Int>?> =
        field({ it.historyAwaitingLoad }, { s, v -> s.copy(historyAwaitingLoad = v) })

    fun beginRead(id: String): SessionReadTicket {
        val next = read().epoch + 1
        val ticket = SessionReadTicket(id, next, owner, server, host)
        if (mounted) write(read().copy(sessionId = id, epoch = next, messages = emptyList(),
            loading = true, historyAwaitingLoad = id to next))
        return ticket
    }

    fun current(ticket: SessionReadTicket, identityCurrent: () -> Boolean): Boolean =
        mounted && ticket.host === host && ticket.owner == owner && ticket.server == server &&
            ticket.epoch == read().epoch && ticket.sessionId == read().sessionId &&
            identityCurrent()

    suspend fun load(ticket: SessionReadTicket, repository: SessionReadRepository<M>,
                     identityCurrent: () -> Boolean): SessionReadOutcome {
        if (!current(ticket, identityCurrent)) return SessionReadOutcome.Stale
        val detail = try {
            repository.load(ticket)
        } catch (ce: CancellationException) {
            throw ce
        } catch (e: Exception) {
            if (!current(ticket, identityCurrent)) return SessionReadOutcome.Stale
            write(read().copy(loading = false))
            // Keep historyAwaitingLoad: an unconfirmed read must never unlock writes.
            return SessionReadOutcome.Failed(e)
        }
        if (!current(ticket, identityCurrent)) return SessionReadOutcome.Stale
        if (detail.sessionId != ticket.sessionId) {
            write(read().copy(loading = false))
            return SessionReadOutcome.MismatchedSession
        }
        write(read().copy(messages = detail.messages, loading = false, historyAwaitingLoad = null))
        return SessionReadOutcome.Applied
    }

    fun dispose() {
        // Even same owner/server/session re-entered in a new host cannot
        // publish a callback from this old mounted owner.
        mounted = false
    }
}
