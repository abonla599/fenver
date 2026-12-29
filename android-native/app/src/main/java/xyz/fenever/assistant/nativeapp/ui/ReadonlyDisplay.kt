package xyz.fenever.assistant.nativeapp.ui

import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

// Shared parser for explicit structured presentation, separate from ordinary text.
internal sealed interface ReadonlyDisplay {
    data class Text(val text: String) : ReadonlyDisplay
    data class Items(val items: List<String>) : ReadonlyDisplay
    data class Table(val columns: List<String>, val rows: List<List<String>>) : ReadonlyDisplay
}

internal fun parseReadonlyDisplay(source: String?): ReadonlyDisplay? =
    source?.takeIf { it.length <= 8192 && it.hasSafeShape() }?.let(::parseFixture)

internal fun readonlyDisplay(source: String?, plainText: String): ReadonlyDisplay =
    parseReadonlyDisplay(source) ?: ReadonlyDisplay.Text(plainText)

internal fun canonicalReadonlySource(value: JsonElement?): String? =
    (value as? JsonObject)?.toString()?.takeIf { parseReadonlyDisplay(it) != null }

// Reject excessive nesting before building the JSON tree. The deepest v1
// container is a row. Raw control characters in JSON strings are invalid.
private fun String.hasSafeShape(): Boolean {
    var depth = 0
    var quoted = false
    var escaped = false
    for (c in this) {
        when {
            quoted && c < ' ' -> return false
            escaped -> escaped = false
            quoted && c == '\\' -> escaped = true
            c == '"' -> quoted = !quoted
            !quoted && (c == '{' || c == '[') -> if (++depth > 3) return false
            !quoted && (c == '}' || c == ']') -> if (--depth < 0) return false
        }
    }
    return depth == 0 && !quoted
}

private val jsonNumber = Regex("""(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?""")

private fun parseFixture(source: String): ReadonlyDisplay? {
    val data = try {
        Json.parseToJsonElement(source) as? JsonObject ?: return null
    } catch (_: SerializationException) {
        return null
    }
    val version = data["version"] as? JsonPrimitive ?: return null
    if (version.isString || !jsonNumber.matches(version.content) ||
        version.content.toDoubleOrNull() != 1.0) return null

    return when (data["type"]) {
        JsonPrimitive("Text") -> {
            if (data.size != 3) return null
            ReadonlyDisplay.Text(data["text"].literal(2048) ?: return null)
        }
        JsonPrimitive("List") -> {
            if (data.size != 3) return null
            ReadonlyDisplay.Items(data["items"].vector(20) ?: return null)
        }
        JsonPrimitive("Table") -> {
            if (data.size != 4) return null
            val columns = data["columns"].vector(6) ?: return null
            val rows = data["rows"] as? JsonArray ?: return null
            if (rows.size !in 1..20) return null
            ReadonlyDisplay.Table(columns, rows.map { row ->
                val cells = row.vector(6) ?: return null
                if (cells.size != columns.size) return null
                cells
            })
        }
        else -> null
    }
}

private fun JsonElement?.vector(max: Int): List<String>? {
    if (this !is JsonArray || size !in 1..max) return null
    return map { it.literal(256) ?: return null }
}

private fun JsonElement?.literal(max: Int): String? {
    if (this !is JsonPrimitive || !isString || content.length > max) return null
    // Match JS trim whitespace without changing the displayed string.
    return content.takeIf { value ->
        value.any { it != '\uFEFF' && (it in '\u001C'..'\u001F' || !it.isWhitespace()) }
    }
}
