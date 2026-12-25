package android.os

class Bundle(private val text: String?) {
    fun getStringArrayList(key: String): ArrayList<String>? = text?.let { arrayListOf(it) }
}
object SystemClock {
    var now = 0L
    fun uptimeMillis() = now
}
class Looper { companion object { fun getMainLooper() = Looper() } }

class Handler(looper: Looper) {
    private data class Scheduled(val runnable: Runnable, val due: Long)
    companion object {
        private val entries = mutableListOf<Scheduled>()
        fun reset() { entries.clear(); SystemClock.now = 0 }
        fun advance(ms: Long) {
            SystemClock.now += ms
            while (true) {
                val next = entries.filter { it.due <= SystemClock.now }.minByOrNull { it.due } ?: return
                entries.remove(next)
                next.runnable.run()
            }
        }
    }
    fun postDelayed(runnable: Runnable, delay: Long): Boolean {
        entries.add(Scheduled(runnable, SystemClock.now + delay))
        return true
    }
    fun removeCallbacks(runnable: Runnable) { entries.removeAll { it.runnable === runnable } }
}
