package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp

@Composable
internal fun ReadonlyDisplayFixture(source: String?, plainText: String, modifier: Modifier = Modifier) {
    val display = remember(source, plainText) { readonlyDisplay(source, plainText) }
    Column(modifier, verticalArrangement = Arrangement.spacedBy(8.dp)) {
        when (display) {
            is ReadonlyDisplay.Text -> Text(display.text)
            is ReadonlyDisplay.Items -> display.items.forEach { Text("• $it") }
            // Stack each row so labels wrap with values at any font scale.
            // One Text per cell keeps the column name in the same accessibility node.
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

@Preview(widthDp = 280, fontScale = 1.8f, showBackground = true)
@Composable
private fun ReadonlyDisplayPreview() {
    val original = "原文保留，<b>标签</b> 也按普通文本显示。"
    Column(verticalArrangement = Arrangement.spacedBy(16.dp)) {
        ReadonlyDisplayFixture("""{"version":1,"type":"Text","text":"今天观察了两种植物。"}""", original)
        ReadonlyDisplayFixture("""{"version":1,"type":"List","items":["薄荷","罗勒"]}""", original)
        ReadonlyDisplayFixture(
            """{"version":1,"type":"Table","columns":["植物","新叶数量"],"rows":[["薄荷","三片"],["罗勒","两片"]]}""",
            original
        )
        ReadonlyDisplayFixture("""{"version":1,"type":"Chart"}""", original)
    }
}
