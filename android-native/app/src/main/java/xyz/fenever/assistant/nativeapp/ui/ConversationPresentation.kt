package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.State
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.onClick
import androidx.compose.ui.semantics.onLongClick
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.platform.LocalTextToolbar
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import xyz.fenever.assistant.nativeapp.Api
import xyz.fenever.assistant.nativeapp.Prefs
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import xyz.fenever.assistant.nativeapp.MESSAGE_REACTIONS
import xyz.fenever.assistant.nativeapp.theme.FenverTokens
import xyz.fenever.assistant.nativeapp.theme.text3Color

/*
 * Conversation presentation shared by settled and streaming rows.
 * ChatScreen retains identity/owner authority, list item keys, cache lifetime,
 * approval execution and every mutation callback. Only existing rendering and
 * local interaction state (menu, edit draft, animation and thumbnail preview)
 * are located here; no new surface, policy or effect scheduling is introduced.
 */
/* ---------------- 消息行：正文、附件、回应徽标；操作统一收进长按菜单 ----------------
 * 「重新生成」只在最后一条助手消息上出现，👍/👎 反馈只属于助手。
 * 正在编辑时保留保存/取消，退回阅读态后不再占用消息下面的空间。 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun MessageRow(m: UiMsg, active: Boolean, retryUnanswered: Boolean,
                       replaceAnswered: Boolean, currentChatReplacement: Boolean, editAnswered: Boolean, editing: Boolean,
                       streaming: Boolean, seedDraft: String?,
                       showMessageTime: Boolean, copyTip: String?,
                       thumbnailCache: android.util.LruCache<AttachmentPreviewKey, android.graphics.Bitmap>,
                       thumbnailIdentity: RenewalIdentity, thumbnailEligible: Boolean,
                       thumbnailCurrent: () -> Boolean,
                       onCancelEdit: () -> Unit,
                       onSaveEdit: (String) -> Unit,
                       onDraftEdit: (String) -> Unit, onStartEdit: () -> Unit,
                       reactionPending: Boolean, onReply: () -> Unit, onReaction: (String) -> Unit,
                       onCopy: (Boolean) -> Unit, onDelete: () -> Unit,
                       onRegen: () -> Unit, onRequestReplacement: suspend (Any) -> Unit,
                       onDismissReplacement: (Any) -> Unit, onReplaceAnswer: () -> Unit,
                       feedbackAvailable: Boolean, feedbackEnabled: Boolean,
                       onFeedback: (Int) -> Unit,
                       readAloudAvailable: Boolean, readingAloud: Boolean, onReadAloud: () -> Unit,
                       answerDownloadAvailable: Boolean, onDownloadAnswer: () -> Unit,
                       onToggleTrace: () -> Unit, onOpenUrl: (String) -> Unit) {
    val mine = m.role == "user"
    val scheme = MaterialTheme.colorScheme
    val clipboard = LocalClipboardManager.current
    var draft by remember(editing) { mutableStateOf(seedDraft ?: m.content) }
    var menuOpen by remember(m.localId, active) { mutableStateOf(false) }
    var selectionOpen by remember(m.localId, active) { mutableStateOf(false) }
    // Answer quality feedback is independent of the message reaction. Reset the
    // disclosure whenever the addressed row or eligibility changes.
    var feedbackOpen by remember(m.localId, m.messageRef, m.messageId, m.content, active, feedbackAvailable) {
        mutableStateOf(false)
    }
    fun copyText() {
        val ok = runCatching { clipboard.setText(AnnotatedString(m.content)); true }.getOrDefault(false)
        onCopy(ok)
    }
    // The menu is intentionally long-press only: a tap simply leaves the message alone.
    // Feed pointer and accessibility long-click into the same state, without a fake click.
    // Slop-aware long press also retires an unconsumed timestamp reveal drag.
    val messageGesture = if (active && !editing) Modifier
        .messageLongPress(m.localId) { menuOpen = true }
        .semantics(mergeDescendants = true) {
            onLongClick(label = "消息操作") { menuOpen = true; true }
        } else Modifier
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.Top) {
    Column(Modifier.weight(1f),
        horizontalAlignment = if (mine) Alignment.End else Alignment.Start,
        verticalArrangement = Arrangement.spacedBy(5.dp)) {
        ConversationRoleLabel(if (mine) "我" else "助手" + (m.model?.let { " · $it" } ?: ""), mine)
        m.replyTo?.let { quoted ->
            Text((if (quoted.role == "user") "回复你自己：" else "回复助手：") + quoted.excerpt,
                color = scheme.onSurfaceVariant, fontSize = 12.sp, maxLines = 3,
                overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(horizontal = 12.dp))
        }
        if (editing) {
            // .edit-box：accent 描边、圆角 10、surface 底；Enter 保存 / Esc 取消
            // 第 15 轮：编辑框同款工具条（和聊天输入框一个病、一个药）；
            // 第 17 轮：同款换紧凑胶囊壳、跟光标（配色也走 inverseSurface 对）
            // LocalView.current 是组合读取，必须留在 remember 计算体外（CI 编译判例）
            val editView = LocalView.current
            val editTbBg = scheme.inverseSurface.toArgb()
            val editTbFg = scheme.inverseOnSurface.toArgb()
            CompositionLocalProvider(LocalTextToolbar provides
                remember(editView, editTbBg, editTbFg) {
                    PopupTextToolbar(editView, editTbBg, editTbFg)
                }) {
            BasicTextField(
                value = draft, onValueChange = { draft = it; onDraftEdit(it) },
                textStyle = TextStyle(fontSize = 15.sp, lineHeight = 24.sp,
                    color = scheme.onSurface),
                cursorBrush = SolidColor(scheme.primary),
                modifier = Modifier.fillMaxWidth().widthIn(max = 320.dp)
                    .background(scheme.surface, RoundedCornerShape(10.dp))
                    .border(BorderStroke(1.dp, scheme.primary), RoundedCornerShape(10.dp))
                    .padding(horizontal = 12.dp, vertical = 9.dp),
                // 网页 Enter 保存/Esc 取消；手机对位 Done 键保存（空稿=取消）
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                keyboardActions = KeyboardActions(onDone = {
                    val t = draft.trim()
                    if (t.isNotEmpty()) onSaveEdit(t) else onCancelEdit()
                }),
            )
            }
        } else {
            // 两种消息都有实体气泡；助手使用较低饱和的 surface，与用户底色区分。
            if (mine) {
                // An attachment-only message has a real interactive preview,
                // not an empty text bubble whose long-press target is invisible.
                if (m.content.isNotEmpty() || m.attachments.isEmpty()) FenverCard(
                    modifier = Modifier.widthIn(max = 320.dp).then(messageGesture),
                    color = scheme.surfaceVariant,
                    shape = RoundedCornerShape(24.dp),
                    contentPadding = PaddingValues(horizontal = 16.dp, vertical = 12.dp),
                ) {
                    Text(m.content, style = MaterialTheme.typography.bodyLarge,
                        color = scheme.onSurface)
                }
            } else {
                // 过程面板仍在正文上方，保持独立点击和滚动，不属于气泡的长按区域。
                if (m.trace.isNotEmpty())
                    TracePanel(m.trace, m.traceExpanded, null, onToggleTrace, onOpenUrl)
                WorkspaceResponse(messageGesture) {
                    RichText(m.content, scheme.onSurface)
                }
                if (m.role == "assistant" && !m.transient && !m.isServerEvent) {
                    ReadonlyDisplayDisclosure(m.readonlyDisplaySource)
                }
            }
        }
        // .msg-atts：图片缩略（≤240×168，圆角 10 描边）或 📄 胶囊；只挂在用户侧
        if (m.attachments.isNotEmpty()) {
            Row(Modifier.widthIn(max = if (mine) 320.dp else 560.dp)
                .heightIn(min = 48.dp).then(messageGesture)
                .padding(horizontal = 4.dp).horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalAlignment = Alignment.CenterVertically) {
                m.attachments.forEach { a ->
                    AttPreview(a, thumbnailCache, thumbnailIdentity, thumbnailEligible, thumbnailCurrent)
                }
            }
        }
        // The selected emoji is a read-only badge; changing or removing it is a long-press action.
        m.reaction?.takeIf { it in MESSAGE_REACTIONS }?.let { emoji ->
            Text(emoji, fontSize = 14.sp, modifier = Modifier
                .background(scheme.primaryContainer, CircleShape)
                .padding(horizontal = 9.dp, vertical = 4.dp)
                .semantics { contentDescription = "表情回应 $emoji" })
        }
        if (mine) {
            val delivery = when (m.localSend?.phase) {
                LocalSendPhase.SENDING -> "发送中"
                LocalSendPhase.UNCONFIRMED -> "发送未确认"
                else -> null
            }
            if (delivery != null) Text(delivery, fontSize = 11.sp, color = scheme.onSurfaceVariant,
                modifier = Modifier.padding(end = 6.dp))
        }
        copyTip?.let { tip ->
            Text(tip, fontSize = 12.sp, color = scheme.onSurfaceVariant)
        }
        if (mine && editing) {
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                ToolBtn("保存", enabled = !streaming && active) {
                    val t = draft.trim(); if (t.isNotEmpty()) onSaveEdit(t) else onCancelEdit()
                }
                ToolBtn("取消", onClick = onCancelEdit)
            }
        }
    }
        if (showMessageTime) MessageTimeGutter(m.createdAtMillis.takeIf {
            !m.transient && !m.messageRef.isNullOrBlank() && !editing
        })
    }
    if (active && menuOpen && !editing) {
        if (!m.transient && !m.isServerEvent) {
            val menuToken = remember(m.localId, menuOpen) { Any() }
            val latestRequest by rememberUpdatedState(onRequestReplacement)
            val latestDismiss by rememberUpdatedState(onDismissReplacement)
            LaunchedEffect(menuToken) { latestRequest(menuToken) }
            DisposableEffect(menuToken) { onDispose { latestDismiss(menuToken) } }
        }
        MessageActionsDialog(m, streaming, reactionPending, retryUnanswered, replaceAnswered, currentChatReplacement, editAnswered,
            feedbackAvailable, feedbackEnabled, readAloudAvailable, readingAloud, answerDownloadAvailable,
            onDownloadAnswer = { menuOpen = false; onDownloadAnswer() },
            onReadAloud = { menuOpen = false; onReadAloud() },
            onReply = { menuOpen = false; onReply() },
            onReaction = { emoji -> menuOpen = false; onReaction(emoji) },
            onClose = { menuOpen = false },
            onSelect = { menuOpen = false; selectionOpen = true },
            onCopy = { menuOpen = false; copyText() },
            onDelete = { menuOpen = false; onDelete() },
            onRegen = { menuOpen = false; onRegen() },
            // Consume the exact menu lease synchronously before retiring the dialog.
            onReplaceAnswer = { onReplaceAnswer(); menuOpen = false },
            onEdit = { onStartEdit(); menuOpen = false },
            onOpenFeedback = { menuOpen = false; feedbackOpen = true })
    }
    if (active && feedbackOpen && !editing && feedbackAvailable) {
        AnswerFeedbackDialog(m.feedback, feedbackEnabled,
            onDismiss = { feedbackOpen = false },
            onFeedback = { rating -> feedbackOpen = false; onFeedback(rating) })
    }
    if (active && selectionOpen && !editing) {
        Dialog(onDismissRequest = { selectionOpen = false }) {
            Surface(shape = RoundedCornerShape(20.dp), color = scheme.surface) {
                Column(Modifier.fillMaxWidth().padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("选择文本", style = MaterialTheme.typography.titleMedium, color = scheme.onSurface)
                    SelectionContainer {
                        Column(Modifier.heightIn(max = 360.dp).verticalScroll(rememberScrollState())) {
                            if (mine) Text(m.content, color = scheme.onSurface)
                            else RichText(m.content, scheme.onSurface)
                        }
                    }
                    ToolBtn("完成") { selectionOpen = false }
                }
            }
        }
    }
}

@Composable
private fun MessageActionsDialog(m: UiMsg, streaming: Boolean, reactionPending: Boolean,
                                 retryUnanswered: Boolean, replaceAnswered: Boolean, currentChatReplacement: Boolean, editAnswered: Boolean,
                                 feedbackAvailable: Boolean, feedbackEnabled: Boolean,
                                 readAloudAvailable: Boolean, readingAloud: Boolean, answerDownloadAvailable: Boolean,
                                 onDownloadAnswer: () -> Unit, onReadAloud: () -> Unit,
                                 onReply: () -> Unit, onReaction: (String) -> Unit,
                                 onClose: () -> Unit, onSelect: () -> Unit,
                                 onCopy: () -> Unit,
                                 onDelete: () -> Unit, onRegen: () -> Unit,
                                 onReplaceAnswer: () -> Unit, onEdit: () -> Unit,
                                 onOpenFeedback: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val supported = !m.transient && !m.messageRef.isNullOrBlank()
    // The native dialog dims and blocks the conversation underneath. Keep the selected
    // message visible, not a detached wall of buttons. Back or an outside tap dismisses it.
    Dialog(onDismissRequest = onClose) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()),
            horizontalAlignment = if (m.role == "user") Alignment.End else Alignment.Start,
            verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Surface(shape = RoundedCornerShape(28.dp), color = scheme.surface,
                border = BorderStroke(1.dp, scheme.outline)) {
                Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 2.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    MESSAGE_REACTIONS.forEach { emoji ->
                        ToolBtn(emoji, on = m.reaction == emoji,
                            enabled = supported && !reactionPending) { onReaction(emoji) }
                    }
                }
            }
            FocusedMessagePreview(m.role, m.content, m.attachments.size)
            Surface(shape = RoundedCornerShape(18.dp), color = scheme.surface,
                border = BorderStroke(1.dp, scheme.outline)) {
                Column(Modifier.fillMaxWidth().padding(vertical = 2.dp)) {
                    MessageMenuAction("回复", enabled = supported && !streaming, onClick = onReply)
                    if (m.content.isNotEmpty()) {
                        MessageMenuAction("复制", onClick = onCopy)
                        MessageMenuAction("选择文本", onClick = onSelect)
                    }
                    if (m.role == "user" && !m.transient) {
                        if (editAnswered) MessageMenuAction("编辑", enabled = supported && !streaming,
                            icon = FenverIcon.Edit, onClick = onEdit)
                        if (retryUnanswered) MessageMenuAction("重试未回答的消息", enabled = !streaming,
                            icon = FenverIcon.Refresh, onClick = onRegen)
                        MessageMenuAction("删除", enabled = !streaming, icon = FenverIcon.Trash, onClick = onDelete)
                    }
                    if (m.role == "assistant") {
                        if (answerDownloadAvailable) MessageMenuAction("下载回答", enabled = !streaming, onClick = onDownloadAnswer)
                        if (readAloudAvailable) MessageMenuAction(
                            if (readingAloud) "停止朗读" else "本机朗读", enabled = !streaming, onClick = onReadAloud)
                        if (replaceAnswered && currentChatReplacement) MessageMenuAction("按当前对话重新生成", enabled = supported && !streaming,
                            icon = FenverIcon.Refresh, onClick = onReplaceAnswer)
                        else if (replaceAnswered) MessageMenuAction("重新生成", enabled = supported && !streaming,
                            icon = FenverIcon.Refresh, onClick = onReplaceAnswer)
                        if (feedbackAvailable) {
                            // One action, not a second visually duplicate thumb pair.
                            // Opening the rating screen makes no server mutation.
                            MessageMenuAction("评价回答", enabled = feedbackEnabled, onClick = onOpenFeedback)
                        }
                    }
                    if (!supported) Text("此消息暂不支持引用回复和表情回应，请刷新会话或更新服务端。",
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
                        style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant)
                }
            }
        }
    }
}

/** A separate, explicit rating action; never synthesize feedback from an emoji. */
@Composable
private fun AnswerFeedbackDialog(rating: Int?, enabled: Boolean,
                                 onDismiss: () -> Unit, onFeedback: (Int) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Dialog(onDismissRequest = onDismiss) {
        Surface(shape = RoundedCornerShape(20.dp), color = scheme.surface,
            border = BorderStroke(1.dp, scheme.outline)) {
            Column(Modifier.fillMaxWidth().padding(vertical = 8.dp)) {
                Text("评价回答", style = MaterialTheme.typography.titleMedium,
                    color = scheme.onSurface, modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp))
                Text("用于改进后续回答", style = MaterialTheme.typography.bodySmall,
                    color = scheme.onSurfaceVariant,
                    modifier = Modifier.padding(start = 16.dp, end = 16.dp, bottom = 4.dp))
                MessageMenuAction("有帮助", enabled = enabled, chosen = rating == 1) { onFeedback(1) }
                MessageMenuAction("没有帮助", enabled = enabled, chosen = rating == -1) { onFeedback(-1) }
                MessageMenuAction("取消", onClick = onDismiss)
            }
        }
    }
}

/** Individual actions use a full-width, independent 48dp touch target. */
@Composable
private fun MessageMenuAction(label: String, enabled: Boolean = true,
                              icon: FenverIcon? = null, chosen: Boolean? = null, onClick: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val ink = (if (chosen == true) scheme.primary else scheme.onSurface)
        .copy(alpha = if (enabled) 1f else 0.38f)
    Row(Modifier.fillMaxWidth().heightIn(min = 48.dp)
        .background(if (chosen == true) scheme.primaryContainer else Color.Transparent)
        .clickable(enabled = enabled, role = Role.Button, onClick = onClick)
        .then(if (chosen != null) Modifier.semantics { selected = chosen } else Modifier)
        .padding(horizontal = 16.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Text(label, modifier = Modifier.weight(1f), color = ink,
            style = MaterialTheme.typography.bodyMedium)
        if (icon != null) FenverIcon(icon, ink)
    }
}

/** A bounded, truthful preview; do not substitute the current time or fake read receipts. */
@Composable
private fun FocusedMessagePreview(role: String, content: String, attachmentCount: Int) {
    val scheme = MaterialTheme.colorScheme
    Surface(shape = RoundedCornerShape(20.dp),
        color = if (role == "user") scheme.surfaceVariant else scheme.surface,
        border = BorderStroke(1.dp, scheme.outline)) {
        Column(Modifier.widthIn(max = 320.dp).padding(horizontal = 16.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp)) {
            if (content.isNotEmpty()) Text(content, maxLines = 5, overflow = TextOverflow.Ellipsis,
                color = scheme.onSurface, style = MaterialTheme.typography.bodyLarge)
            if (attachmentCount > 0) Text("$attachmentCount 个附件", color = scheme.onSurfaceVariant,
                style = MaterialTheme.typography.bodySmall)
        }
    }
}

/** A focus-only viewport above the existing reply-scoped composer. Related rows
 * come from exact reply_to references, not proximity in history. The only
 * optimistic row is an actual accepted send, explicitly marked unconfirmed. */
@Composable
internal fun ReplyFocusOverlay(message: UiMsg, replies: List<UiMsg>, liveText: String?,
                               pendingConfirmation: Boolean,
                               thumbnailCache: android.util.LruCache<AttachmentPreviewKey, android.graphics.Bitmap>,
                               thumbnailIdentity: RenewalIdentity,
                               thumbnailCurrent: (UiMsg) -> Boolean,
                               onDismiss: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val threadState = rememberLazyListState()
    // The selected target and each direct reply are independently scrollable in
    // a single list. A newly accepted/confirmed reply brings the latest row into view.
    LaunchedEffect(message.messageRef, replies.size, liveText != null) {
        threadState.scrollToItem(replies.size + if (liveText != null) 1 else 0)
    }
    Box(Modifier.fillMaxSize().background(scheme.background.copy(alpha = 0.92f))
        .semantics { onClick(label = "退出引用回复") { onDismiss(); true } }) {
        Column(Modifier.fillMaxSize().padding(horizontal = 12.dp, vertical = 4.dp)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text("回复", modifier = Modifier.weight(1f), color = scheme.onSurfaceVariant,
                    style = MaterialTheme.typography.labelMedium)
                ToolBtn("退出引用回复", icon = FenverIcon.Close, onClick = onDismiss)
            }
            LazyColumn(Modifier.fillMaxWidth().weight(1f), state = threadState,
                contentPadding = PaddingValues(vertical = 6.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)) {
                item(key = "target") {
                    ReplyThreadBubble(message, selected = true, receiptPending = false,
                        pendingConfirmation = false, thumbnailCache, thumbnailIdentity, thumbnailCurrent)
                }
                items(replies, key = { "reply-${it.localId}" }) { row ->
                    ReplyThreadBubble(row, selected = false, receiptPending = row.messageRef.isNullOrBlank(),
                        pendingConfirmation = pendingConfirmation, thumbnailCache, thumbnailIdentity, thumbnailCurrent)
                }
                if (liveText != null) item(key = "live-reply") {
                    // The host supplies only the current quote's real stream text.
                    Box(Modifier.pointerInput(message.localId) { detectTapGestures(onTap = { }) }) {
                        if (liveText.isEmpty()) TraceThinkingNow()
                        else WorkspaceResponse { RichText(liveText, scheme.onSurface, streaming = true); BlinkCursor() }
                    }
                }
            }
        }
    }
}

@Composable
private fun ReplyThreadBubble(row: UiMsg, selected: Boolean, receiptPending: Boolean,
                              pendingConfirmation: Boolean,
                              thumbnailCache: android.util.LruCache<AttachmentPreviewKey, android.graphics.Bitmap>,
                              thumbnailIdentity: RenewalIdentity, thumbnailCurrent: (UiMsg) -> Boolean) {
    val scheme = MaterialTheme.colorScheme
    Column(Modifier.fillMaxWidth(), horizontalAlignment = if (row.role == "user") Alignment.End else Alignment.Start,
        verticalArrangement = Arrangement.spacedBy(4.dp)) {
        // Content taps do not count as outside dismissal. Images/files use only
        // the existing authenticated preview (non-images keep filename fallback).
        Column(Modifier.widthIn(max = 320.dp)
            .pointerInput(row.localId) { detectTapGestures(onTap = { }) },
            verticalArrangement = Arrangement.spacedBy(4.dp)) {
            if (row.content.isNotEmpty()) {
                Surface(shape = RoundedCornerShape(20.dp),
                    color = if (row.role == "user") scheme.surfaceVariant else scheme.surface,
                    border = BorderStroke(1.dp, if (selected) scheme.primary else scheme.outline)) {
                    Column(Modifier.padding(horizontal = 16.dp, vertical = 12.dp)) {
                        if (row.role == "assistant") RichText(row.content, scheme.onSurface)
                        else Text(row.content, style = MaterialTheme.typography.bodyLarge, color = scheme.onSurface)
                    }
                }
            }
            if (row.attachments.isNotEmpty()) Row(Modifier.horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                row.attachments.forEach { a ->
                    AttPreview(a, thumbnailCache, thumbnailIdentity, thumbnailCurrent(row)) { thumbnailCurrent(row) }
                }
            }
        }
        if (receiptPending) Text(if (pendingConfirmation) "发送未确认" else "发送中",
            color = scheme.onSurfaceVariant, style = MaterialTheme.typography.labelSmall)
    }
}

/** Shared reading bubble: wrap short replies, constrain long/code replies to the viewport. */
@Composable
private fun WorkspaceResponse(modifier: Modifier = Modifier,
                              content: @Composable androidx.compose.foundation.layout.ColumnScope.() -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val shape = RoundedCornerShape(topStart = 6.dp, topEnd = 20.dp,
        bottomStart = 20.dp, bottomEnd = 20.dp)
    Column(Modifier.widthIn(max = 560.dp).clip(shape)
        .background(scheme.surface, shape)
        .border(BorderStroke(1.dp, scheme.outline), shape)
        .then(modifier)
        .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp), content = content)
}

@Composable
private fun ConversationRoleLabel(label: String, mine: Boolean) {
    val scheme = MaterialTheme.colorScheme
    Row(Modifier.padding(horizontal = 4.dp),
        horizontalArrangement = Arrangement.spacedBy(7.dp),
        verticalAlignment = Alignment.CenterVertically) {
        if (!mine) Box(Modifier.width(12.dp).height(3.dp)
            .background(scheme.primary, RoundedCornerShape(3.dp)))
        Text(label, style = MaterialTheme.typography.labelMedium,
            color = if (mine) scheme.onSurfaceVariant else scheme.onSurface)
    }
}

private fun UiMsg.textOrEmpty(): String = content


/* .msg-tools button：无边、透明底、12px text-3、padding 3/8、圆角 7；.on 吃强调色对。
 * enabled=false 表示流式中禁用操作：字色再淡一档、不吃点击，按钮还在原位。
 * icon 非空时这一枚是纯图标钮（👍/👎 那两枚换进 Fenver 图标语言后就是 ThumbUp/ThumbDown），
 * 文字钮照旧：同一语义全 App 只用 FenverIcon 里那一枚。 */
@Composable
internal fun ToolBtn(label: String = "", icon: FenverIcon? = null,
                    on: Boolean = false, enabled: Boolean = true,
                    onClick: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val reaction = icon == null && label in MESSAGE_REACTIONS
    val toggle = reaction || icon == FenverIcon.ThumbUp || icon == FenverIcon.ThumbDown
    val ink = when {
        !enabled -> scheme.onSurfaceVariant.copy(alpha = 0.35f)
        on -> scheme.primary
        else -> scheme.onSurfaceVariant
    }
    Box(Modifier.heightIn(min = 48.dp).widthIn(min = 48.dp)
        .clip(RoundedCornerShape(12.dp))
        .background(if (on) scheme.primaryContainer else Color.Transparent)
        .clickable(enabled = enabled, role = Role.Button, onClick = onClick)
        .then(if (icon != null) Modifier.semantics {
            contentDescription = when (icon) {
                FenverIcon.ThumbUp -> "赞"
                FenverIcon.ThumbDown -> "踩"
                else -> label
            }
        } else Modifier)
        .then(if (toggle) Modifier.semantics { selected = on } else Modifier)
        .then(if (reaction) Modifier.semantics { contentDescription = "表情回应 $label" } else Modifier)
        .padding(horizontal = 8.dp, vertical = 5.dp),
        contentAlignment = Alignment.Center) {
        if (icon != null) FenverIcon(icon, ink, Modifier.size(20.dp))
        else Text(label, style = MaterialTheme.typography.labelMedium, color = ink,
            modifier = if (reaction) Modifier.clearAndSetSemantics {} else Modifier)
    }
}

/* Ordinary chat before its first frame needs only one small live indicator.
 * Actual trace and approval controls retain their own explicit UI; streaming text
 * keeps the existing response bubble and append-only raw-text rendering. */
@Composable
internal fun StreamingBubble(text: String, trace: List<TraceItem>, traceExpanded: Boolean,
                            onToggleTrace: () -> Unit, onOpenUrl: (String) -> Unit,
                            approval: ApprovalState? = null,
                            onApprovalDecision: ((String) -> Unit)? = null) {
    val scheme = MaterialTheme.colorScheme
    if (trace.isEmpty() && text.isEmpty() && approval == null) {
        TraceThinkingNow()
        return
    }
    Column(Modifier.fillMaxWidth(),
        horizontalAlignment = Alignment.Start,
        verticalArrangement = Arrangement.spacedBy(5.dp)) {
        ConversationRoleLabel("助手", false)
        if (trace.isNotEmpty())
            TracePanel(trace, traceExpanded,
                if (text.isEmpty()) "正在思考" else "正在生成", onToggleTrace, onOpenUrl)
        if (approval != null)
            ApprovalCard(approval, onApprovalDecision)
        if (text.isNotEmpty()) WorkspaceResponse {
            RichText(text, scheme.onSurface, streaming = true)
            BlinkCursor()
        }
    }
}

/** Pre-frame waiting indicator: small, left-aligned, accessible; no fake content or progress. */
@Composable
private fun TraceThinkingNow() {
    val scheme = MaterialTheme.colorScheme
    Surface(shape = RoundedCornerShape(18.dp), color = scheme.surface,
        border = BorderStroke(1.dp, scheme.outline)) {
        Box(Modifier.padding(horizontal = 10.dp, vertical = 4.dp)
            .semantics { contentDescription = "正在思考" }, contentAlignment = Alignment.Center) {
            FenverIcon(FenverIcon.ThinkingDots, text3Color(), Modifier.size(22.dp), phaseState = thinkingPhase())
        }
    }
}

/* 三点呼吸的相位：0→1 无限跑。单独抽出来，面板与"还没开始"那行共用一套节奏。 */
@Composable
private fun thinkingPhase(): State<Float> {
    val tr = rememberInfiniteTransition(label = "thinkdots")
    return tr.animateFloat(0f, 1f,
        infiniteRepeatable(tween(1200), RepeatMode.Restart), label = "phase")
}

/* ---------------- 过程面板（· 网页 .msg-trace 的原生对位；） ----------------
 * 全部手搓 Column/Row/Text/clickable + Icons.kt 里的 Canvas 直绘图标 —— 本工程没有
 * markdown 库，也不为这一个面板加依赖。配色只吃文件里现成的档位（scheme + text3Color）。
 * 改版要点（对着用户给的两张参考图）：标题行说"查看 N 个步骤"、当前那一步单独一条
 * 实时状态条带秒数、步前标记一律画（字形缺了就变豆腐块）。 */

/** 客户端侧的最后一道闸：只放行 http(s)，其余（含空串）一律按纯文本处理。
 *  搜索标题/摘要/网址是别人写的网页内容——服务端过滤过一轮，这里仍不互信（纵深防御）。 */
private fun safeTraceUrl(url: String): String {
    val u = url.trim()
    val lower = u.lowercase()
    return if (lower.startsWith("http://") || lower.startsWith("https://")) u else ""
}

/** 毫秒 → 一位小数的秒：面板里所有时长同一个口径（参考图就是 "18.7s"）。 */
private fun fmtTraceSecs(ms: Int): String = "%.1fs".format(ms / 1000.0)

/** 折叠着也能读的那一行标题 + 正在跑的那一步的实时状态条。
 *
 * liveLabel=null（历史落定态）只剩标题行 + 展开后的步列表；
 * liveLabel 非空（流式中，调用方给"正在思考/正在生成"）时底部那条状态条一直在——
 * 收起着也看得见"它现在在干什么、干了多久"，这正是用户提的
 * "复杂任务我看不出想到哪一步"的答案。 */
@Composable
private fun TracePanel(items: List<TraceItem>, expanded: Boolean, liveLabel: String?,
                       onToggle: () -> Unit, onOpenUrl: (String) -> Unit) {
    val pages = items.filter { it.kind == "search" }.sumOf { it.results.size }
    val steps = items.count { it.kind != "omitted" }
    // A settled chat-only trace is an optional inline disclosure, not a big
    // task panel. Never compact a tool/search/unknown/omitted or pending trace,
    // live response, or expanded detail; these keep the original progress UI.
    if (!expanded && liveLabel == null && items.isNotEmpty() &&
        items.all { it.kind == "thinking" && !it.pending }) {
        Row(Modifier.heightIn(min = 48.dp).clip(RoundedCornerShape(12.dp))
            .clickable(onClickLabel = "查看步骤", onClick = onToggle)
            .padding(horizontal = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            FenverIcon(FenverIcon.TraceEye, text3Color(), Modifier.size(14.dp))
            Text("查看 $steps 个步骤", fontSize = 12.sp, color = text3Color())
            FenverIcon(FenverIcon.ChevronDown, text3Color(), Modifier.size(14.dp))
        }
        return
    }
    // 当前在跑的那一步：工具发出去了还没等到结果 → 报这一步的名字；否则报调用方给的态。
    val running = items.lastOrNull { it.kind == "tool" && it.pending }
    val status = if (running != null)
        running.label.ifEmpty { running.name.ifEmpty { "处理中" } }
    else liveLabel.orEmpty()
    // 计时起点挂在"是哪一步"上：换步归零，同一步反复重组不重置。
    // 服务端只有 tool_result 带 elapsed_ms，进行中的这一步没人报进度，只能客户端数。
    val clockKey = running?.id?.ifEmpty { running.label } ?: "live"
    val chevron = animateFloatAsState(if (expanded) 180f else 0f, label = "chevron")
    FenverSurface(
        modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp),
        color = MaterialTheme.colorScheme.surfaceVariant,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
        shape = RoundedCornerShape(12.dp),
        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 8.dp),
    ) {
        Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(Modifier.fillMaxWidth().clickable(onClick = onToggle).padding(vertical = 2.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                FenverIcon(FenverIcon.TraceEye, text3Color(), Modifier.size(14.dp))
                Text((if (expanded) "收起 " else "查看 ") + "$steps 个步骤" +
                        if (pages > 0) " · $pages 个网页" else "",
                    fontSize = 12.sp, color = text3Color(),
                    modifier = Modifier.weight(1f))
                FenverIcon(FenverIcon.ChevronDown, text3Color(), Modifier.size(14.dp)
                    .graphicsLayer { rotationZ = chevron.value })
            }
            if (expanded) items.forEach { TraceStepRow(it, onOpenUrl, live = liveLabel != null) }
            if (liveLabel != null) {
                val startedAt = remember(clockKey) { android.os.SystemClock.elapsedRealtime() }
                TraceLiveBar(status, startedAt)
            }
        }
    }
}

/* 当前这一步的实时状态条（参考图："阅读中…  18.7s"）。
 * 秒数每 100ms 走一格：只重组这一条 Row，不去碰整张列表的贴底跟随。 */
@Composable
private fun TraceLiveBar(label: String, startedAt: Long) {
    val scheme = MaterialTheme.colorScheme
    val spin = rememberInfiniteTransition(label = "livebar")
        .animateFloat(0f, 360f,
            infiniteRepeatable(tween(900), RepeatMode.Restart), label = "spin")
    var now by remember(startedAt) {
        mutableStateOf(android.os.SystemClock.elapsedRealtime())
    }
    LaunchedEffect(startedAt) {
        while (true) {
            now = android.os.SystemClock.elapsedRealtime()
            delay(100)
        }
    }
    Row(Modifier.fillMaxWidth().padding(top = 2.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        FenverIcon(FenverIcon.StepBusy, scheme.primary, Modifier.size(14.dp), rotationState = spin)
        Text(label, fontSize = 12.sp, color = scheme.onSurfaceVariant,
            maxLines = 1, overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f))
        Text(fmtTraceSecs((now - startedAt).toInt()), fontSize = 11.sp,
            color = text3Color())
    }
}

/* ---------- 审批确认卡片 ----------
 * 与 PWA .msg-approval 同一套视觉语言（沿用状态条画法：圆角、边框、淡底）与文案。
 * 文案由契约测试钉死，漂一个字就红：
 *   标题：「执行代码确认」
 *   正文：plan_summary（服务端已生成）
 *   按钮：「允许」/「拒绝」
 * 三条出路：允许 → POST confirm → 卡片置灰；拒绝 → 同 → 本轮熔断；
 * 超时 → 票据 60s 后作废，卡片自动置灰（不重复弹）。 */

// 双端契约文案常量（与 backend/app/core/approval.py 逐字对齐）
private const val APPROVAL_TITLE = "执行代码确认"
private const val APPROVAL_ALLOW_TEXT = "允许"
private const val APPROVAL_REJECT_TEXT = "拒绝"

@Composable
private fun ApprovalCard(state: ApprovalState,
                         onDecision: ((String) -> Unit)?) {
    val scheme = MaterialTheme.colorScheme
    val resolved = state.resolved || state.submitting
    // 超时自动置灰：票据 expires_at 到点后卡片不再可操作（不重复弹）。
    LaunchedEffect(state.ticketId, state.expiresAt, state.resolved, state.submitting) {
        if (resolved) return@LaunchedEffect
        val remainingMs = ((state.expiresAt * 1000) - System.currentTimeMillis()).toLong()
        if (remainingMs > 0) {
            kotlinx.coroutines.delay(remainingMs)
        }
        // 到期后如果还没决定，标记为已解决（超时作废）
        if (!state.resolved && !state.submitting) {
            onDecision?.invoke("__timeout__")
        }
    }
    FenverCard(
        modifier = Modifier.fillMaxWidth(),
        color = scheme.surfaceVariant,
        shape = RoundedCornerShape(12.dp),
        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 10.dp),
    ) {
        Text(APPROVAL_TITLE, style = MaterialTheme.typography.labelLarge,
            color = scheme.onSurface)
        Spacer(Modifier.height(4.dp))
        Text(state.planSummary, style = MaterialTheme.typography.bodySmall,
            color = scheme.onSurfaceVariant,
            maxLines = 1, overflow = TextOverflow.Ellipsis)
        if (state.submitting || state.decision == "unknown") {
            Text(if (state.submitting) "正在确认…" else "审批结果未确认，请勿重复提交",
                style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant)
        }
        Spacer(Modifier.height(8.dp))
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FenverButton(
                text = APPROVAL_REJECT_TEXT,
                onClick = { onDecision?.invoke("reject") },
                kind = FenverButtonKind.Secondary,
                enabled = !resolved,
                modifier = Modifier.weight(1f),
            )
            FenverButton(
                text = APPROVAL_ALLOW_TEXT,
                onClick = { onDecision?.invoke("allow") },
                kind = FenverButtonKind.Primary,
                enabled = !resolved,
                modifier = Modifier.weight(1f),
            )
        }
    }
}

/* 搜索源名的上屏口径。与 PWA app.js、backend/app/core/stream_events.py
 * 同一张映射表、同一句连接词——三端逐字互锁，谁也不许自己另写一套。 */
private const val SEARCH_SOURCE_PREFIX = " · 来自 "
private val SEARCH_SOURCE_LABELS =
    mapOf("bocha" to "博查", "tavily" to "Tavily", "bing" to "必应")

internal fun searchSourceName(source: String): String {
    val s = source.trim()
    if (s.isEmpty()) return ""
    return SEARCH_SOURCE_LABELS[s] ?: s
}

@Composable
private fun TraceStepRow(t: TraceItem, onOpenUrl: (String) -> Unit, live: Boolean) {
    val scheme = MaterialTheme.colorScheme
    when (t.kind) {
        // 思考文本与答案一眼分开：矮一档墨色 + 左边一道竖线（参考图的排版）。
        // 原来靠斜体区分，斜体在中文里没有字形、只会合成拉伸，读着更累。
        "thinking" -> Text(t.text, fontSize = 13.sp, lineHeight = 20.sp,
            color = scheme.onSurfaceVariant,
            modifier = Modifier
                .drawBehind {
                    drawLine(scheme.outline, Offset(0f, 0f), Offset(0f, size.height),
                        strokeWidth = 2.dp.toPx())
                }
                .padding(start = 10.dp)
                .fillMaxWidth())
        "omitted" -> Text("…中间 ${t.omitted} 步已省略…",
            fontSize = 12.sp, color = text3Color(),
            modifier = Modifier.fillMaxWidth().padding(vertical = 2.dp))
        "tool" -> Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                // 状态标记改成画出来的：✓/✗/▋ 这些字形在部分设备上没有，
                // 缺字就成实心方块（缺字时出现方块）。
                when {
                    t.pending -> {
                        // Historical snapshots never spin, even with a legacy pending flag.
                        if (live) {
                            val spin = rememberInfiniteTransition(label = "stepicon").animateFloat(0f, 360f,
                                infiniteRepeatable(tween(900), RepeatMode.Restart), label = "spin")
                            FenverIcon(FenverIcon.StepBusy, text3Color(), Modifier.size(14.dp), rotationState = spin)
                        } else FenverIcon(FenverIcon.StepBusy, text3Color(), Modifier.size(14.dp))
                    }
                    t.ok -> FenverIcon(FenverIcon.StepDone, scheme.primary, Modifier.size(14.dp))
                    else -> FenverIcon(FenverIcon.StepFailed, scheme.error, Modifier.size(14.dp))
                }
                Text(t.label.ifEmpty { t.name.ifEmpty { "工具调用" } },
                    fontSize = 13.sp, color = scheme.onSurface,
                    modifier = Modifier.weight(1f))
                if (!t.pending && t.elapsedMs > 0)
                    Text(fmtTraceSecs(t.elapsedMs), fontSize = 11.sp, color = text3Color())
            }
            if (!t.pending && t.summary.isNotEmpty())
                Text(t.summary, fontSize = 12.sp, lineHeight = 18.sp,
                    color = scheme.onSurfaceVariant)
            if (t.truncated)
                Text("输出过长，给模型的那一份已截断", fontSize = 11.sp, color = text3Color())
        }
        "search" -> Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                FenverIcon(FenverIcon.TraceEye, scheme.primary, Modifier.size(14.dp))
                // ：步带 source 时在标题行尾追加「 · 来自 X」；没有就连前缀一起省，
                // 与 PWA traceStepNode 的 search 臂逐字同文案。
                val src = searchSourceName(t.source)
                Text("搜索：${t.query}" + if (src.isEmpty()) "" else SEARCH_SOURCE_PREFIX + src,
                    fontSize = 12.sp, color = text3Color())
            }
            t.results.forEach { TraceResultRow(it, onOpenUrl) }
        }
        // 认不出的步（服务端以后加的新 kind）：能给字就给字，猜形状是错的方向
        else -> if (t.text.isNotEmpty())
            Text(t.text, fontSize = 12.sp, color = text3Color())
    }
}

/* 一条命中网页：标题 + 站点名一行、摘要下一行。标题只有过了 safeTraceUrl 那道闸
 * 才挂点击（走 ChatScreen 既有的 onOpenUrl 出口），否则整行都是死的纯文本。 */
@Composable
private fun TraceResultRow(r: TraceHit, onOpenUrl: (String) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val url = safeTraceUrl(r.url)
    Column(Modifier.fillMaxWidth()) {
        Row(verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(r.title.ifEmpty { url.ifEmpty { "（无标题）" } },
                fontSize = 13.sp, maxLines = 2, overflow = TextOverflow.Ellipsis,
                color = if (url.isNotEmpty()) scheme.primary else scheme.onSurfaceVariant,
                modifier = if (url.isNotEmpty())
                    Modifier.weight(1f).clickable { onOpenUrl(url) }
                else Modifier.weight(1f))
            // 站点名从已过闸的 url 里解析；解析不出就空着，绝不拿原 url 充数
            val host = if (url.isNotEmpty())
                runCatching { java.net.URI(url).host }.getOrNull().orEmpty() else ""
            if (host.isNotEmpty())
                Text(host, fontSize = 11.sp, color = text3Color(), maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.widthIn(max = 110.dp))
        }
        if (r.snippet.isNotEmpty())
            Text(r.snippet, fontSize = 12.sp, lineHeight = 17.sp,
                maxLines = 3, overflow = TextOverflow.Ellipsis, color = text3Color())
    }
}

/* .typing .msg-body::after { content:"▋"; animation: blink 1s steps(2) } —— 两帧硬切。
 * 改成画出来的竖条：网页上 ▋ 有字体兜着，原生这边部分设备可能没有这个字形，
 * 缺字时会渲染成实心方块；因此不依赖字体覆盖。 */
@Composable
private fun BlinkCursor() {
    val tr = rememberInfiniteTransition(label = "cursor")
    val alpha = tr.animateFloat(1f, 0f,
        infiniteRepeatable(tween(500), RepeatMode.Reverse), label = "blink")
    val ink = MaterialTheme.colorScheme.primary
    Canvas(Modifier.width(3.dp).height(16.dp)) {
        drawRoundRect(ink.copy(alpha = alpha.value), cornerRadius = CornerRadius(1.5.dp.toPx()))
    }
}

/* ---------------- 附件缩略图：按 id 现取字节（网页 fileBlobUrl 的原生对位） ----------------
 * 按实际 Bitmap 分配字节设上限；取不到 → 📄 文件名胶囊（hydrateImageUrls 的 catch 就是这句"只显示文件名"）。 */
internal data class AttachmentPreviewKey(val identity: RenewalIdentity, val id: String)

@Composable
internal fun AttPreview(a: AttItem,
                       cache: android.util.LruCache<AttachmentPreviewKey, android.graphics.Bitmap>,
                       identity: RenewalIdentity, eligible: Boolean, current: () -> Boolean) {
    val scheme = MaterialTheme.colorScheme
    val tag: @Composable () -> Unit = {
        Row(Modifier.widthIn(max = 240.dp).background(scheme.surfaceVariant, CircleShape)
            .border(BorderStroke(1.dp, scheme.outline), CircleShape)
            .padding(horizontal = 10.dp, vertical = 2.dp),
            verticalAlignment = Alignment.CenterVertically) {
            // 📄 字形换进图标语言：File 一枚 + 文件名（取不到缩略图时的降级胶囊原语义）
            FenverIcon(FenverIcon.File, scheme.onSurfaceVariant, Modifier.size(14.dp))
            Spacer(Modifier.width(6.dp))
            Text(a.name, fontSize = 12.sp, color = scheme.onSurfaceVariant,
                maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
    if (a.kind != "image" || Prefs.requestIdentity() != identity) { tag(); return }
    val cacheKey = AttachmentPreviewKey(identity, a.id)
    var bmp by remember(cache, cacheKey) { mutableStateOf(cache.get(cacheKey)) }
    LaunchedEffect(cache, cacheKey, eligible) {
        if (bmp != null || !eligible || !current() || Prefs.requestIdentity() != identity) return@LaunchedEffect
        val scope = Api.messageScope(identity.owner, identity.server)
        if (scope.renewal?.identity != identity || !scope.current()) return@LaunchedEffect
        try {
            val bytes = Api.uploadBytes(a.id, scope)
            if (!current() || !scope.current()) return@LaunchedEffect
            // Decode private bytes off Main; validate scope again before cache/UI.
            val b = withContext(Dispatchers.Default) {
                decodeAttachmentPreview(bytes)
            }
            if (b != null && current() && scope.current()) { cache.put(cacheKey, b); bmp = b }
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) { /* Keep the filename fallback. */ }
    }
    val b = bmp
    if (b == null) { tag(); return }
    Image(b.asImageBitmap(), contentDescription = a.name,
        contentScale = ContentScale.Fit,
        modifier = Modifier.widthIn(max = 240.dp).heightIn(max = 168.dp)
            .clip(RoundedCornerShape(10.dp))
            .border(BorderStroke(1.dp, scheme.outline), RoundedCornerShape(10.dp)))
}

/** Bounds-only inspection precedes pixel allocation. Large source images never
 * enter the thumbnail cache at their original resolution. Bad/oversize images
 * keep the existing filename fallback; cached or displayed bitmaps are never
 * recycled (the image may still be referenced by a composed row). */
private fun decodeAttachmentPreview(bytes: ByteArray): android.graphics.Bitmap? {
    val bounds = android.graphics.BitmapFactory.Options().apply { inJustDecodeBounds = true }
    android.graphics.BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
    val sample = attachmentPreviewSample(bounds.outWidth, bounds.outHeight) ?: return null
    val bitmap = try {
        android.graphics.BitmapFactory.decodeByteArray(bytes, 0, bytes.size,
            android.graphics.BitmapFactory.Options().apply {
                inSampleSize = sample
                inPreferredConfig = android.graphics.Bitmap.Config.ARGB_8888
            })
    } catch (_: OutOfMemoryError) {
        return null
    } ?: return null
    if (bitmap.width !in 1..ATTACHMENT_PREVIEW_MAX_EDGE ||
        bitmap.height !in 1..ATTACHMENT_PREVIEW_MAX_EDGE ||
        bitmap.allocationByteCount > ATTACHMENT_PREVIEW_MAX_BYTES) {
        bitmap.recycle()
        return null
    }
    return bitmap
}

/* 轻量 Markdown：``` 围栏内是代码卡（--code-bg 深底、line 描边、圆角 14、等宽 13/1.6，
 * 横向可滚），围栏之外再认 **加粗**。完整 MD 排版留给网页版；原生保证可读、形状对得上。
 *
 * 加粗这一层是 需要处理正文中的加粗标记。原因不是正则写错，也不是
 * emoji / 全角括号不匹配——是**从来就没有实现过**：整个 RichText 只切 ``` 围栏，
 * 其余一律当纯文本吐给 Text()。所以模型按 Markdown 写的每一条加粗，在原生端都
 * 带着星号原样上屏，而网页版（marked + DOMPurify）一直是正常的。
 *
 * 只认成对的 `**`：单个 `*` 留给算术（"2 * 3 * 4"不许变斜体，那是另一种坏）。
 * 流式期间遇到只开了头还没闭合的 `**`，按原样显示——宁可晚一帧变粗，也不许把
 * 已经到手的字吞掉。 */
internal fun boldSegments(src: String): List<Pair<String, Boolean>> {
    val out = ArrayList<Pair<String, Boolean>>()
    var cursor = 0
    while (true) {
        val open = src.indexOf("**", cursor)
        if (open < 0) {
            if (cursor < src.length) out.add(src.substring(cursor) to false)
            break
        }
        if (open > cursor) out.add(src.substring(cursor, open) to false)
        val close = src.indexOf("**", open + 2)
        if (close < 0) { out.add(src.substring(open) to false); break }
        out.add(src.substring(open + 2, close) to true)
        cursor = close + 2
    }
    return out
}

private fun boldAnnotated(src: String, color: Color): AnnotatedString {
    val b = AnnotatedString.Builder()
    b.pushStyle(SpanStyle(color = color))
    for ((seg, isBold) in boldSegments(src)) {
        if (isBold) {
            b.pushStyle(SpanStyle(fontWeight = FontWeight.Bold))
            b.append(seg)
            b.pop()
        } else {
            b.append(seg)
        }
    }
    return b.toAnnotatedString()
}

/* 围栏切分从组合里抽出来：同一段文本只在它变化时解析一次（remember(text)），
 * 流式追加才重新切，其余重组不再对全文重扫。判定规则与抽出来之前逐字一致：
 * 围栏后第一行若在 40 字符内当语言标记吞掉，闭合围栏后同规则吞掉换行。 */
internal fun parseRichTextParts(text: String): List<Pair<String, Boolean>> {
    val parts = ArrayList<Pair<String, Boolean>>()
    var cursor = 0
    // Preserve the historical <40-char language/newline rule. An unrestricted
    // indexOf('\n', start) would itself repeatedly scan the remaining text
    // when a message has many fences but no newline.
    fun shortNewline(start: Int): Int {
        val end = start + minOf(40, text.length - start)
        for (i in start until end) if (text[i] == '\n') return i
        return -1
    }
    while (true) {
        val open = text.indexOf("```", cursor)
        if (open < 0) { parts.add(text.substring(cursor) to false); break }
        if (open > cursor) parts.add(text.substring(cursor, open) to false)
        cursor = open + 3
        val nl = shortNewline(cursor)
        if (nl > cursor) cursor = nl + 1
        val close = text.indexOf("```", cursor)
        if (close < 0) { parts.add(text.substring(cursor) to true); break }
        parts.add(text.substring(cursor, close) to true)
        cursor = close + 3
        val after = shortNewline(cursor)
        if (after >= 0) cursor = after + 1
    }
    return parts
}

/** 正文渲染。streaming=true（流式期）时**早退**：一条裸 Text 直接上屏——
 *  半截围栏、半截加粗都还没定形，逐 token 重切全文就是"每帧整页重组"的 CPU 大头；
 *  代价是流式期屏幕上看得到原始 Markdown 标记（`**`、``` ），终稿落进 messages 后
 *  消息行按默认 streaming=false 走完整解析恢复排版。判据见
 *  test_v0390_native_stream_perf.py 与 test_native_bold_markdown_v0292.py。 */
@Composable
internal fun RichText(text: String, color: Color, streaming: Boolean = false) {
    if (streaming) {
        Text(text, fontSize = 16.sp, lineHeight = 24.sp, color = color)
        return
    }
    val parts = remember(text) { parseRichTextParts(text) }
    Column {
        parts.forEach { (seg, code) ->
            if (code) {
                val preShape = RoundedCornerShape(14.dp)
                Text(seg.trimEnd('\n'),
                    fontFamily = androidx.compose.ui.text.font.FontFamily.Monospace,
                    fontSize = 13.sp, lineHeight = 21.sp,
                    color = FenverTokens.Text,
                    modifier = Modifier.fillMaxWidth()
                        .padding(vertical = 4.dp)
                        .background(FenverTokens.CodeBg, preShape)
                        .border(1.dp, FenverTokens.Line, preShape)
                        .padding(horizontal = 14.dp, vertical = 12.dp)
                        .horizontalScroll(rememberScrollState()))
            } else if (seg.isNotBlank()) {
                // 同一段文本每次重组都重拼一遍 AnnotatedString 是白烧：按段 + 颜色缓存。
                val annotated = remember(seg, color) { boldAnnotated(seg, color) }
                Text(annotated, fontSize = 16.sp, lineHeight = 24.sp)
            }
        }
    }
}
