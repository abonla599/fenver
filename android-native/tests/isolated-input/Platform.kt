package xyz.fenever.assistant.nativeapp

class UiMsg
class Renewal(val identity: String)
class MessageScope(val owner: String, val server: String, val renewal: Renewal?) {
    var valid = true
    fun current() = valid
}
data class UploadInfo(val id: String, val name: String, val kind: String, val mime: String, val size: Long)
object Api {
    var afterResponse: (String) -> Unit = {}
    fun upload(bytes: ByteArray, name: String, mime: String, scope: MessageScope,
               current: () -> Boolean = { true }): UploadInfo {
        check(scope.current() && current())
        afterResponse(name)
        return UploadInfo(name, name, "image", mime, bytes.size.toLong())
    }
}
