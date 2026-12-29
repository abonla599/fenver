package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp

@Composable
internal fun ReadonlyDisplayContent(display: ReadonlyDisplay, modifier: Modifier = Modifier) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(8.dp)) {
        when (display) {
            is ReadonlyDisplay.Text -> Text(display.text)
            is ReadonlyDisplay.Items -> display.items.forEach { Text("• $it") }
            // Stack each row so labels and values wrap together at large fonts.
            is ReadonlyDisplay.Table -> display.rows.forEachIndexed { index, row ->
                if (index > 0) HorizontalDivider()
                row.forEachIndexed { column, cell ->
                    Text(buildAnnotatedString {
                        withStyle(SpanStyle(fontWeight = FontWeight.Bold)) {
                            append(display.columns[column])
                        }
                        append("：")
                        append(cell)
                    })
                }
            }
        }
    }
}

/** Keep the original message and its long-press/copy/reply actions intact.
 * The disclosure is a local presentation only, never an external action. */
@Composable
internal fun ReadonlyDisplayDisclosure(source: String?) {
    val display = remember(source) { parseReadonlyDisplay(source) } ?: return
    var expanded by remember(source) { mutableStateOf(false) }
    Column(Modifier.widthIn(max = 560.dp)) {
        TextButton(onClick = { expanded = !expanded }) {
            Text(if (expanded) "收起结构化视图" else "结构化视图")
        }
        if (expanded) ReadonlyDisplayContent(display)
    }
}
