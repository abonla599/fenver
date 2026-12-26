package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import xyz.fenever.assistant.nativeapp.TaskFollowupChoice

/** The server reference, not a text match, identifies the already sent row.
 * No optimistic/legacy/attachment-only/assistant rows can open this action. */
internal data class ExistingMessageSupplementSource(
    val localId: Long, val ref: String, val text: String,
) {
    fun current(rows: List<UiMsg>): Boolean =
        rows.count { it.messageRef == ref } == 1 &&
            rows.singleOrNull { it.localId == localId }?.let(::capture) == this

    companion object {
        fun capture(row: UiMsg): ExistingMessageSupplementSource? {
            val ref = row.messageRef ?: return null
            if (row.role != "user" || row.transient || row.isServerEvent ||
                row.attachments.isNotEmpty() || row.content.isBlank() || row.content.length > 4000 ||
                !canonicalReceiptRef(ref) ||
                (row.localSend != null && row.localSend.phase != LocalSendPhase.CANONICAL)) return null
            return ExistingMessageSupplementSource(row.localId, ref, row.content)
        }
    }
}

/** One modal's immutable authority. A -> B -> A cannot revive a late callback. */
internal class ExistingMessageSupplementRoute(
    val origin: SessionReadTicket, val identity: RenewalIdentity, val providerId: String,
    val source: ExistingMessageSupplementSource,
) {
    var choices by mutableStateOf<List<TaskFollowupChoice>?>(null)
    var sending by mutableStateOf(false)
}

@Composable
internal fun ExistingMessageSupplementDialog(
    route: ExistingMessageSupplementRoute,
    onClose: () -> Unit,
    onChoose: (TaskFollowupChoice) -> Unit,
) {
    val scheme = MaterialTheme.colorScheme
    Dialog(onDismissRequest = { if (!route.sending) onClose() }) {
        Surface(shape = RoundedCornerShape(22.dp), color = scheme.surface,
            border = BorderStroke(1.dp, scheme.outline)) {
            Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text("补充到任务", style = MaterialTheme.typography.titleMedium,
                        color = scheme.onSurface, modifier = Modifier.weight(1f))
                    ToolBtn(icon = FenverIcon.Close, label = "关闭任务选择", enabled = !route.sending, onClick = onClose)
                }
                Text(route.source.text, style = MaterialTheme.typography.bodySmall,
                    color = scheme.onSurfaceVariant, maxLines = 2, overflow = TextOverflow.Ellipsis)
                val choices = route.choices
                when {
                    route.sending -> Text("正在补充…", color = scheme.onSurfaceVariant)
                    choices == null -> Text("正在查找当前任务…", color = scheme.onSurfaceVariant)
                    choices.isEmpty() -> Text("当前没有可补充的任务", color = scheme.onSurfaceVariant)
                    else -> Column(Modifier.heightIn(max = 320.dp).verticalScroll(rememberScrollState()),
                        verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        choices.forEach { choice ->
                            Surface(shape = RoundedCornerShape(12.dp), color = scheme.surfaceVariant,
                                border = BorderStroke(1.dp, scheme.outline),
                                modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                                    .clickable(role = Role.Button) { onChoose(choice) }) {
                                Text(choice.goal, color = scheme.onSurface, maxLines = 2,
                                    overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(12.dp))
                            }
                        }
                    }
                }
            }
        }
    }
}
