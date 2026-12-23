package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import xyz.fenever.assistant.core.TaskCard
import xyz.fenever.assistant.nativeapp.theme.text3Color

/* ---------- v0.35 #99「需要你输入」卡片 ----------
 * 形状照 v0.31 的 ApprovalCard（同一档底色/描边/圆角与字号），内容与 PWA 的
 * .msg-task 同一套文案：标题、问题原文、进度/等待那一行、回答输入、状态句与错误句。
 * 服务端文本一律当字面量渲染，不拼 HTML；按钮只有一枚「提交」，在途时输入和按钮一起
 * 置灰——同一枚断点只许一个答案接走（服务端 _claim_execution 的闸），双击送出的
 * 第二枪只会拿到一句"没接住"，白等一次长阻塞。 */
@Composable
internal fun TaskWaitingCard(view: TaskCard.View, draft: String, busy: Boolean,
                            error: String, onDraft: (String) -> Unit,
                            onSubmit: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val canSubmit = view.canAnswer && !busy && draft.trim().isNotEmpty()
    FenverCard(
        modifier = Modifier.fillMaxWidth(),
        color = scheme.surfaceVariant,
        shape = RoundedCornerShape(12.dp),
        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 10.dp),
    ) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(TaskCard.TITLE, style = MaterialTheme.typography.labelLarge,
                color = scheme.onSurface, modifier = Modifier.weight(1f))
            if (view.state.isNotEmpty())
                Text(view.state, style = MaterialTheme.typography.labelSmall,
                    color = text3Color())
        }
        if (view.question.isNotEmpty())
            Text(view.question, style = MaterialTheme.typography.bodyMedium,
                color = scheme.onSurfaceVariant)
        val meta = listOf(view.progress, view.waiting)
            .filter { it.isNotEmpty() }.joinToString(" · ")
        if (meta.isNotEmpty())
            Text(meta, style = MaterialTheme.typography.labelSmall, color = text3Color())
        Spacer(Modifier.height(4.dp))
        BasicTextField(
            value = draft, onValueChange = onDraft, enabled = !busy,
            textStyle = TextStyle(fontSize = 14.sp, lineHeight = 21.sp,
                color = scheme.onSurface),
            cursorBrush = SolidColor(scheme.primary),
            modifier = Modifier.fillMaxWidth()
                .background(scheme.surface, RoundedCornerShape(12.dp))
                .border(BorderStroke(1.dp, scheme.outline), RoundedCornerShape(12.dp))
                .padding(horizontal = 10.dp, vertical = 8.dp),
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
            keyboardActions = KeyboardActions(onSend = { if (canSubmit) onSubmit() }),
            decorationBox = { inner ->
                Box {
                    if (draft.isEmpty())
                        Text(if (busy) "正在提交…" else "在这里输入你的回答",
                            fontSize = 14.sp, color = text3Color())
                    inner()
                }
            })
        if (error.isNotEmpty())
            Text(error, fontSize = 11.sp, lineHeight = 16.sp, color = scheme.error)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
            FenverButton(
                text = if (busy) "提交中…" else "提交",
                onClick = onSubmit,
                kind = FenverButtonKind.Primary,
                enabled = canSubmit,
                modifier = Modifier.width(104.dp),
            )
        }
    }
}
