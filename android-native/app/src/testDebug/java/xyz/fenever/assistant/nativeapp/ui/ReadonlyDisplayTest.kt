package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.assertEquals
import org.junit.Test

class ReadonlyDisplayTest {
    private val original = "原文\n<b>保留</b> **原样**"
    private fun show(source: String?) = readonlyDisplay(source, original)
    private fun fallback(source: String?) =
        assertEquals(source?.take(80), ReadonlyDisplay.Text(original), show(source))

    private fun text(value: String) = """{"version":1,"type":"Text","text":"$value"}"""
    private fun items(values: String) = """{"version":1,"type":"List","items":[$values]}"""
    private fun table(columns: String, rows: String) =
        """{"version":1,"type":"Table","columns":[$columns],"rows":[$rows]}"""

    @Test fun chineseFixturesAreLiteral() {
        for (value in listOf("今天观察了两种植物。", "春天 🌱", "  **薄荷** <a>链接</a> [[[[  ")) {
            assertEquals(ReadonlyDisplay.Text(value), show(text(value)))
        }
        assertEquals(ReadonlyDisplay.Text("引号\"和换行\n"), show(text("""引号\"和换行\n""")))
        assertEquals(ReadonlyDisplay.Items(listOf("薄荷", "罗勒")), show(items(""""薄荷","罗勒"""")))
        assertEquals(
            ReadonlyDisplay.Table(listOf("植物", "新叶数量"), listOf(listOf("薄荷", "三片"), listOf("罗勒", "两片"))),
            show(table(""""植物","新叶数量"""", """["薄荷","三片"],["罗勒","两片"]"""))
        )
    }

    @Test fun unknownMalformedAndMismatchedRestoreWholeOriginal() {
        listOf(
            null, "{", "null", "[]", "1", "[".repeat(4096) + "]".repeat(4096),
            text("叶") + "{}", text("叶\n子"), text(" \uFEFF"), text("叶").replace("1", "2"),
            text("叶").replace("1", "\"1\""), text("叶").replace("1", "01"),
            text("叶").replace("Text", "Chart"), text("叶").dropLast(1) + ""","action":"open"}""",
            items(""), items("true"), items("null"), items(text("叶")), items("\" \""),
            table("", "[]"), table("\"列\"", ""), table("\"列\"", """["甲"],[2]"""),
            table("\"列\"", """["甲","乙"]"""), table(""""甲","乙"""", """["值"]""")
        ).forEach(::fallback)
    }

    @Test fun utf16AndSourceLimits() {
        val value = "🌱".repeat(1024)
        assertEquals(ReadonlyDisplay.Text(value), show(text(value).padEnd(8192)))
        fallback(text(value).padEnd(8193))
        fallback(text(value + "叶"))
        val cell = "叶".repeat(256)
        assertEquals(ReadonlyDisplay.Items(listOf(cell)), show(items("\"$cell\"")))
        assertEquals(ReadonlyDisplay.Table(listOf(cell), listOf(listOf(cell))),
            show(table("\"$cell\"", "[\"$cell\"]")))
        fallback(items("\"$cell!\""))
        fallback(table("\"$cell!\"", "[\"值\"]"))
        fallback(table("\"列\"", "[\"$cell!\"]"))
    }

    @Test fun listAndTableDimensions() {
        fun repeatJson(count: Int, item: String) = List(count) { item }.joinToString(",")
        val twenty = repeatJson(20, "\"叶\"")
        assertEquals(ReadonlyDisplay.Items(List(20) { "叶" }), show(items(twenty)))
        fallback(items("$twenty,\"叶\""))
        val six = repeatJson(6, "\"叶\"")
        val rows = repeatJson(20, "[$six]")
        val row = List(6) { "叶" }
        assertEquals(ReadonlyDisplay.Table(row, List(20) { row }), show(table(six, rows)))
        fallback(table(six, "$rows,[$six]"))
        val seven = "$six,\"叶\""
        fallback(table(seven, "[$seven]"))
    }
}
