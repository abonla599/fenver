package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.onLongClick
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import xyz.fenever.assistant.nativeapp.RenewalIdentity

/** A pending user intention, not an additional UiMsg or a fabricated server
 * message. Only the compact delivery label distinguishes its real state. */
@Composable
internal fun PendingChatMessage(
    row: PendingChatRow<QueuedMsg>,
    active: Boolean,
    thumbnailCache: android.util.LruCache<AttachmentPreviewKey, android.graphics.Bitmap>,
    thumbnailIdentity: RenewalIdentity,
    thumbnailCurrent: () -> Boolean,
    onEdit: (String) -> Boolean,
    onDelete: () -> Unit,
    onRetry: () -> Unit,
) {
    val scheme = MaterialTheme.colorScheme
    val item = row.item
    val mutable = active && row.canEditOrDelete
    var menuOpen by remember(item.id, item.text, mutable) { mutableStateOf(false) }
    var editing by remember(item.id, item.text, mutable) { mutableStateOf(false) }
    var draft by remember(item.id, item.text) { mutableStateOf(item.text) }
    val gesture = if (mutable) Modifier.messageLongPress(item.id to item.text) {
        menuOpen = true
    }.semantics(mergeDescendants = true) {
        onLongClick(label = "待发送消息操作") { menuOpen = true; true }
    } else Modifier
    Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.End,
        verticalArrangement = Arrangement.spacedBy(3.dp)) {
        Column(Modifier.widthIn(max = 320.dp).then(gesture), horizontalAlignment = Alignment.End) {
            if (item.text.isNotBlank()) FenverCard(
                color = scheme.surfaceVariant, shape = RoundedCornerShape(24.dp),
                contentPadding = PaddingValues(horizontal = 16.dp, vertical = 12.dp),
            ) {
                Text(item.text, style = MaterialTheme.typography.bodyLarge, color = scheme.onSurface)
            }
            if (item.attachments.isNotEmpty()) Row(
                Modifier.horizontalScroll(rememberScrollState()).padding(top = 3.dp),
                horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                item.attachments.forEach { attachment ->
                    AttPreview(attachment, thumbnailCache, thumbnailIdentity, active, thumbnailCurrent)
                }
            }
        }
        val status = when (row.phase) {
            PendingChatPhase.WAITING -> "等待发送"
            PendingChatPhase.CLAIMED -> "发送中"
            PendingChatPhase.RETRY_REQUIRED -> if (row.canRetry) "等待重试" else "等待确认"
        }
        // No delivered/read checkmark: this is explicitly local memory until actual admission.
        Text(status, fontSize = 11.sp, modifier = Modifier.padding(end = 6.dp),
            color = scheme.onSurfaceVariant)
    }
    if (mutable && menuOpen) {
        Dialog(onDismissRequest = { menuOpen = false }) {
            Surface(shape = RoundedCornerShape(18.dp), color = scheme.surface,
                border = BorderStroke(1.dp, scheme.outline)) {
                Row(Modifier.padding(4.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    ToolBtn("编辑") { menuOpen = false; editing = true }
                    ToolBtn("删除") { menuOpen = false; onDelete() }
                    if (row.canRetry) ToolBtn("重试") { menuOpen = false; onRetry() }
                }
            }
        }
    }
    if (mutable && editing) {
        Dialog(onDismissRequest = { editing = false }) {
            Surface(shape = RoundedCornerShape(18.dp), color = scheme.surface) {
                Column(Modifier.fillMaxWidth().padding(12.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    OutlinedTextField(draft, { draft = it }, modifier = Modifier.fillMaxWidth(),
                        minLines = 2, maxLines = 5, label = { Text("编辑消息") })
                    Row(Modifier.align(Alignment.End)) {
                        ToolBtn("取消") { editing = false }
                        ToolBtn("保存", enabled = draft.isNotBlank() || item.attachments.isNotEmpty()) {
                            if (onEdit(draft.trim())) editing = false
                        }
                    }
                }
            }
        }
    }
}
