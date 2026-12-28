package xyz.fenever.assistant.offline

import android.os.Bundle
import android.os.SystemClock
import android.view.Choreographer
import android.view.WindowInsets
import android.view.WindowInsetsAnimation
import android.widget.FrameLayout
import androidx.activity.ComponentActivity
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.layout.layout
import androidx.compose.ui.layout.LayoutCoordinates
import androidx.compose.ui.layout.boundsInWindow
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.platform.ComposeView
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.offset
import org.json.JSONObject
import xyz.fenever.assistant.nativeapp.ui.*
import java.security.MessageDigest
import java.io.File
import java.util.UUID
import androidx.compose.foundation.layout.WindowInsets as ComposeInsets

private const val HASH = "5d7b2683fb29ee9c6603382a7196ee2b42ee9388741c27e23ef103f53ec3f9c0"

class OfflineActivity : ComponentActivity() {
    private val session = UUID.randomUUID().toString()
    private val probe = ImeProbe()
    private var armed = false
    private var timing: TimingFrames? = null
    private var composerCoordinates: LayoutCoordinates? = null
    private var timingAtEnd = false

    private fun apkDigest(): String {
        check(applicationInfo.splitSourceDirs.isNullOrEmpty())
        val md = MessageDigest.getInstance("SHA-256")
        File(applicationInfo.sourceDir).inputStream().use { stream ->
            val buffer = ByteArray(65536)
            while (true) {
                val n = stream.read(buffer)
                if (n < 0) break
                md.update(buffer, 0, n)
            }
        }
        return md.digest().joinToString("") { "%02x".format(it) }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val bytes = assets.open("fixture.json").use { it.readBytes() }
        val digest = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
        check(digest == HASH)
        val plan = JSONObject(bytes.decodeToString())
        check(plan.getString("target_package") == packageName)
        val entries = plan.getJSONArray("messages")
        val messages = List(entries.length()) { entries.getJSONObject(it).getString("text") }
        check(messages.size == 120)
        intent.getStringExtra("fenverImeTimingRun")?.let { run ->
            check(UUID.fromString(run).toString() == run)
            timing = TimingFrames(run, session, apkDigest())
        }

        window.setDecorFitsSystemWindows(false)
        // Observe on a parent without replacing Compose's insets callback.
        val host = FrameLayout(this)
        host.setWindowInsetsAnimationCallback(probe)
        host.addView(ComposeView(this).apply { setContent { Conversation(messages) } })
        setContentView(host)
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) {
            armed = true
            probe.start()
        } else if (armed) {
            timing?.abort()
            probe.stop()
            finish()
        }
    }

    override fun onDestroy() {
        timing?.abort()
        probe.stop()
        super.onDestroy()
    }

    private inner class ImeProbe : WindowInsetsAnimation.Callback(DISPATCH_MODE_CONTINUE_ON_SUBTREE),
        Choreographer.FrameCallback {
        private val mask = WindowInsets.Type.ime()
        private val active = mutableSetOf<WindowInsetsAnimation>()
        private var lastFrame = -1L
        private var lastBottom = -1
        private var stable = 0
        var state by mutableStateOf("pending")
            private set

        fun start() {
            Choreographer.getInstance().postFrameCallback(this)
        }

        fun stop() {
            Choreographer.getInstance().removeFrameCallback(this)
            state = "pending"
        }

        override fun onPrepare(animation: WindowInsetsAnimation) {
            if (animation.typeMask and mask != 0) {
                active.add(animation)
                stable = 0
                state = "pending"
            }
        }

        override fun onProgress(insets: WindowInsets, running: MutableList<WindowInsetsAnimation>): WindowInsets {
            for (animation in running) if (animation.typeMask and mask != 0) active.add(animation)
            return insets
        }

        override fun onEnd(animation: WindowInsetsAnimation) {
            active.remove(animation)
        }

        override fun doFrame(frameTimeNanos: Long) {
            val insets = window.decorView.rootWindowInsets
            if (insets != null && hasWindowFocus() && frameTimeNanos > lastFrame) {
                val visible = insets.isVisible(mask)
                val bottom = insets.getInsets(mask).bottom
                val settled = active.isEmpty() && visible == (bottom > 0)
                stable = when {
                    !settled -> 0
                    bottom != lastBottom -> 1
                    else -> stable + 1
                }
                lastBottom = bottom
                state = if (stable >= 3) {
                    if (visible) "visible" else "hidden"
                } else "pending"
                timing?.let { recorder ->
                    // Actual window-clipped editor bounds plus the visible last
                    // message, not the expected click state, drive this flag.
                    val coords = composerCoordinates
                    val boundsVisible = coords?.let {
                        it.isAttached && it.boundsInWindow().let { r -> r.width > 0 && r.height > 0 }
                    } == true
                    recorder.observe(SystemClock.elapsedRealtimeNanos(), frameTimeNanos, visible, bottom,
                        active.isNotEmpty(), boundsVisible && timingAtEnd,
                        !isFinishing && hasWindowFocus(), state == "hidden")
                    // In timing runs, never advertise readiness if recording
                    // has not started or was invalidated.
                    if (!recorder.ready) state = "pending"
                }
            } else {
                timing?.lostFrame()
                stable = 0
                state = "pending"
            }
            lastFrame = frameTimeNanos
            start()
        }
    }

    @OptIn(ExperimentalLayoutApi::class)
    @Composable
    private fun Conversation(messages: List<String>) {
        // Anchor the last message even as the IME shortens the viewport.
        val history = remember(messages) { messages.asReversed() }
        val list = rememberLazyListState()
        val density = LocalDensity.current
        val ime = ComposeInsets.ime
        val source = ComposeInsets.imeAnimationSource
        val target = ComposeInsets.imeAnimationTarget
        val progress = remember { ImeVisualProgress() }
        val metrics = composerControlsMetrics(LocalConfiguration.current.screenWidthDp - 24)
        var focused by remember { mutableStateOf(false) }
        var started by remember { mutableStateOf(false) }
        val atEnd by remember {
            derivedStateOf { list.layoutInfo.visibleItemsInfo.firstOrNull()?.index == 0 }
        }
        if (timing != null) {
            val end = atEnd
            SideEffect { timingAtEnd = end }
        }
        Column(Modifier.fillMaxSize().safeDrawingPadding()) {
            LazyColumn(Modifier.weight(1f).fillMaxWidth().messageTimeReveal(true, session) {}, state = list, reverseLayout = true) {
                items(history) { Text(it, Modifier.padding(12.dp)) }
            }
            BasicTextField(
                value = TextFieldValue(),
                onValueChange = {}, // No drafts or sends, even on unexpected input.
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp)
                    .layout { measurable, constraints ->
                        val fraction = progress.resolve(ime.getBottom(density), source.getBottom(density),
                            target.getBottom(density), 1, false, false)
                        val inset = interpolateImePixel(metrics.visualDiameterDp.dp.roundToPx(), 0,
                            composerVisualProgress(false, fraction))
                        val field = measurable.measure(constraints.offset(horizontal = -2 * inset))
                        layout(field.width + 2 * inset, field.height) { field.placeRelative(inset, 0) }
                    }
                    .heightIn(min = 48.dp, max = 200.dp)
                    .then(if (timing != null) Modifier.onGloballyPositioned {
                        composerCoordinates = it
                    } else Modifier)
                    .onFocusChanged {
                        focused = it.isFocused
                        if (focused) started = true
                    }
                    .semantics {
                        if (atEnd && (focused || (!started && probe.state == "hidden"))) {
                            contentDescription = "$HASH/$session/composer:${probe.state}"
                        }
                    }
                    .padding(horizontal = 6.dp, vertical = 7.dp),
            )
        }
    }
}
