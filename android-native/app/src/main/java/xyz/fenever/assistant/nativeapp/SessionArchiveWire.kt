package xyz.fenever.assistant.nativeapp

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject

/** Metadata only; no history read/write or retry. Unconfirmed data is never an empty catalogue. */
internal object SessionArchiveWire {
    const val path = "/v1/session-archive"

    fun privateResponse(response: TaskWriteTransport.Result): Boolean {
        val directives = response.cacheControl.orEmpty().split(',').map { it.trim().lowercase() }
        return response.code == 200 && directives.size == 2 && directives.toSet() == setOf("private", "no-store")
    }

    fun ids(json: Json, response: TaskWriteTransport.Result): Set<String> {
        require(privateResponse(response))
        val obj = strictPrivateObject(json, response.text, 1024 * 1024) ?: error("归档目录无效")
        val list = obj["archived_session_ids"] as? JsonArray ?: error("归档目录无效")
        val ids = list.map {
            val value = it as? JsonPrimitive ?: error("归档编号无效")
            require(value.isString && value.content.isNotBlank())
            value.content
        }
        require(ids.distinct().size == ids.size)
        return ids.toSet()
    }

    fun body(id: String, archived: Boolean): String {
        require(id.isNotBlank())
        return buildJsonObject {
            put("session_id", JsonPrimitive(id))
            put("archived", JsonPrimitive(archived))
        }.toString()
    }

    fun confirm(json: Json, response: TaskWriteTransport.Result, id: String, archived: Boolean) {
        require(privateResponse(response))
        val obj = strictPrivateObject(json, response.text, 1024 * 1024) ?: error("归档回执无效")
        require(obj["session_id"] == JsonPrimitive(id) && obj["archived"] == JsonPrimitive(archived))
    }
}
