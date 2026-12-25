package android.content

data class ComponentName(val packageName: String, val className: String)

open class Context {
    val applicationContext: Context get() = this
    val packageName = "synthetic.test"
    var micGranted = true
    fun checkSelfPermission(permission: String): Int = if (micGranted) 0 else -1
}

class Intent(val action: String) {
    fun putExtra(key: String, value: Any): Intent = this
}
