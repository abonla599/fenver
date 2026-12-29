package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp

@Composable
internal fun ReadonlyDisplayFixture(source: String?, plainText: String, modifier: Modifier = Modifier) {
    val display = remember(source, plainText) { readonlyDisplay(source, plainText) }
    ReadonlyDisplayContent(display, modifier)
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
