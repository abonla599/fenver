package xyz.fenever.assistant.offline

import android.util.Log
import org.json.JSONArray
import org.json.JSONObject

/**
 * Opt-in isolated benchmark recorder. Only numeric frame state is retained.
 * The caller runs on the target UI thread. No I/O occurs in the observation
 * path; complete batches are serialized off the UI thread after close settles.
 */
internal class TimingFrames(
    private val run: String,
    private val session: String,
    private val apkSha256: String
) {
    private data class Frame(
        val seq: Int, val at: Long, val frame: Long, val visible: Boolean,
        val bottom: Int, val animating: Boolean, val composer: Boolean, val same: Boolean
    ) {
        fun json() = JSONObject().put("seq", seq).put("at_ns", at)
            .put("frame_time_ns", frame).put("ime_visible", visible)
            .put("ime_bottom_px", bottom).put("ime_animating", animating)
            .put("composer_visible", composer).put("same_dialog", same)
    }
    private val frames = mutableListOf<Frame>()
    private var phase = 0
    private var pending = 0
    private var lastBottom = -1
    private var failed = false

    val ready: Boolean get() = !failed && phase != 0

    fun abort() { if (phase != 3) { failed = true; frames.clear() } }
    fun lostFrame() { if (phase != 0) abort() }

    fun observe(at: Long, frame: Long, visible: Boolean, bottom: Int,
                animating: Boolean, composer: Boolean, same: Boolean, readyHidden: Boolean) {
        if (failed || phase == 3) return
        // Start only at the first observed stable-hidden, visible composer.
        // This is before the driver can see its ready semantic node.
        if (phase == 0 && (!readyHidden || !composer || !same)) return
        if (!composer || !same || bottom !in 0..32768 || at <= 0 || frame <= 0 ||
            frames.size >= 5001 || (frames.lastOrNull()?.let { at <= it.at || frame <= it.frame } == true)) {
            abort(); return
        }
        frames.add(Frame(frames.size + 1, at, frame, visible, bottom, animating, composer, same))
        if (phase == 0) phase = 1
        val target = if (phase == 1) visible && bottom > 0 else !visible && bottom == 0
        pending = if (!target || animating) 0 else if (lastBottom == bottom) pending + 1 else 1
        lastBottom = bottom
        if (pending != 3) return
        pending = 0
        if (phase == 1) { phase = 2; return }
        phase = 3
        val batch = frames.toList()
        frames.clear()
        // Bounded lines avoid logcat truncation. Missing/duplicated chunks
        // fail the host intake and cannot generate a sidecar.
        Thread {
            val chunks = batch.chunked(10)
            chunks.forEachIndexed { i, part ->
                val entry = JSONObject().put("run", run).put("session", session)
                    .put("apk_sha256", apkSha256).put("chunk", i + 1).put("chunks", chunks.size)
                    .put("frames", JSONArray(part.map { it.json() }))
                Log.i("FEI9", "FEI9_TIMING_FRAMES " + entry.toString())
            }
        }.start()
    }
}
