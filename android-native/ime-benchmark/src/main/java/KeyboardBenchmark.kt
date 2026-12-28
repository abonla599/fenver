package xyz.fenever.assistant.imebench

import android.content.Intent
import android.os.SystemClock
import android.util.Log
import androidx.benchmark.macro.BaselineProfileMode
import androidx.benchmark.macro.CompilationMode
import androidx.benchmark.macro.FrameTimingMetric
import androidx.benchmark.macro.MacrobenchmarkScope
import androidx.benchmark.macro.junit4.MacrobenchmarkRule
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.uiautomator.By
import androidx.test.uiautomator.Until
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import java.util.regex.Pattern
import java.util.UUID

private const val TARGET = "xyz.fenever.assistant.native.staging.p8afeba6a2bcfaf73dd9c388a.imebench"
private const val HASH = "5d7b2683fb29ee9c6603382a7196ee2b42ee9388741c27e23ef103f53ec3f9c0"
private const val LIMIT = 5_000_000_000L

@RunWith(AndroidJUnit4::class)
class KeyboardBenchmark {
    @get:Rule val rule = MacrobenchmarkRule()

    private data class Observation(val session: String, val state: String, val x: Int, val y: Int)

    private fun MacrobenchmarkScope.observe(
        session: String?, expected: String, since: Long
    ): Observation {
        val identity = session ?: "[a-f0-9-]{36}"
        val selector = By.pkg(TARGET).desc(Pattern.compile("$HASH/$identity/composer:$expected"))
        val remaining = LIMIT - (SystemClock.elapsedRealtimeNanos() - since)
        check(remaining > 0)
        val node = checkNotNull(device.wait(Until.findObject(selector), remaining / 1_000_000))
        val bounds = node.visibleBounds
        val parts = node.contentDescription.split('/')
        check(!bounds.isEmpty && parts[0] == HASH && parts[2] == "composer:$expected")
        check(session == null || session == parts[1])
        check(SystemClock.elapsedRealtimeNanos() - since <= LIMIT)
        return Observation(parts[1], parts[2], bounds.centerX(), bounds.centerY())
    }

    @Test
    fun openClose() {
        val rounds = mutableListOf<List<Observation>>()
        val timingRun = if (InstrumentationRegistry.getArguments().getString("fenverImeTiming") == "true")
            UUID.randomUUID().toString() else null
        val timingActions = JSONArray()
        lateinit var ready: Observation
        rule.measureRepeated(
            packageName = TARGET,
            metrics = listOf(FrameTimingMetric()),
            compilationMode = CompilationMode.Partial(
                baselineProfileMode = BaselineProfileMode.Disable, warmupIterations = 5
            ),
            iterations = 5,
            setupBlock = {
                val start = SystemClock.elapsedRealtimeNanos()
                startActivityAndWait(Intent().setClassName(TARGET, "xyz.fenever.assistant.offline.OfflineActivity")
                    .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TASK or Intent.FLAG_ACTIVITY_NEW_TASK)
                    .apply { timingRun?.let { putExtra("fenverImeTimingRun", it) } })
                ready = observe(null, "hidden", start)
                check(rounds.none { it.first().session == ready.session })
            }
        ) {
            check(rounds.size < 10)
            check(iteration == if (rounds.size < 5) null else rounds.size - 5)
            val open = SystemClock.elapsedRealtimeNanos()
            check(device.click(ready.x, ready.y))
            val shown = observe(ready.session, "visible", open)
            val close = SystemClock.elapsedRealtimeNanos()
            check(device.pressBack())
            val hidden = observe(ready.session, "hidden", close)
            if (timingRun != null) timingActions.put(JSONObject()
                .put("session", ready.session).put("phase", if (rounds.size < 5) "warmup" else "measure")
                .put("index", rounds.size % 5 + 1).put("open_dispatch_ns", open)
                .put("close_dispatch_ns", close))
            rounds.add(listOf(ready, shown, hidden))
        }
        check(rounds.size == 10)
        val observations = JSONArray()
        rounds.forEachIndexed { i, states ->
            observations.put(JSONObject().put("phase", if (i < 5) "warmup" else "measure")
                .put("index", i % 5 + 1).put("states", JSONArray(states.map { it.state })))
        }
        Log.i("FEI9", JSONObject().put("target_package", TARGET).put("fixture_sha256", HASH)
            .put("benchmark_version", "1.3.4").put("rounds", observations).toString())
        if (timingRun != null) Log.i("FEI9", "FEI9_TIMING_DRIVER " + JSONObject()
            .put("run", timingRun).put("target_package", TARGET).put("fixture_sha256", HASH)
            .put("benchmark_version", "1.3.4").put("rounds", timingActions).toString())
    }
}
