package xyz.fenever.assistant.nativeapp.ui

import java.io.File
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Test

/** The exact same synthetic corpus is used by tools/readonly-display/display.test.js. */
class ReadonlyDisplayContractTest {
    @Test fun sharedReadonlyDisplayFixturesMatch() {
        val relative = "tools/readonly-display/contract.json"
        val corpus = sequenceOf(File(relative), File("../$relative"), File("../../$relative"))
            .firstOrNull { it.isFile } ?: error("Shared read-only display contract fixture missing")
        val fixtures = Json.parseToJsonElement(corpus.readText()).jsonObject
        val original = fixtures.getValue("original").jsonPrimitive.content
        fun strings(element: JsonElement) = element.jsonArray.map { it.jsonPrimitive.content }
        val accepted = fixtures.getValue("accepted").jsonObject
        val fallback = fixtures.getValue("fallback").jsonObject
        check(accepted.isNotEmpty() && fallback.isNotEmpty()) { "Empty shared contract corpus" }
        for ((name, payload) in accepted) {
            val data = payload.jsonObject
            val expected = when (data.getValue("type").jsonPrimitive.content) {
                "Text" -> ReadonlyDisplay.Text(data.getValue("text").jsonPrimitive.content)
                "List" -> ReadonlyDisplay.Items(strings(data.getValue("items")))
                "Table" -> ReadonlyDisplay.Table(
                    strings(data.getValue("columns")), data.getValue("rows").jsonArray.map(::strings)
                )
                else -> error("Unexpected accepted fixture: $name")
            }
            assertEquals(name, expected, readonlyDisplay(data.toString(), original))
        }
        for ((name, payload) in fallback) {
            assertEquals(name, ReadonlyDisplay.Text(original), readonlyDisplay(payload.toString(), original))
        }
    }
}
