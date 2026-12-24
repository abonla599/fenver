package xyz.fenever.assistant.nativeapp.ui

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.async
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.core.DeviceContextPayload

class SyntheticContextControllerTest {
    @Test fun explicitStepsAndOneShotOnly() = runBlocking {
        val c = SyntheticContextController({ true }, {})
        c.begin(false); c.preview(true); c.confirm(true); c.ask(true)
        assertEquals(SyntheticContextStep.Idle, c.view.step)
        c.begin(true); c.begin(true)
        assertEquals(1, c.view.binds); assertEquals(0, c.view.uploads)
        c.preview(false); assertEquals(SyntheticContextStep.Bound, c.view.step)
        c.preview(true); c.preview(true)
        assertEquals(SyntheticContextStep.Preview, c.view.step)
        assertTrue(c.view.preview.contains(DeviceContextPayload.REDACTED))
        assertFalse(c.view.preview.any { it.contains("SYNTHETIC_SECRET_CANARY_ONLY") })
        c.ask(true); assertEquals(0, c.view.questions)
        c.confirm(true); c.confirm(true)
        assertEquals(1, c.view.uploads); assertEquals(0, c.view.questions)
        c.ask(false); assertEquals(SyntheticContextStep.Uploaded, c.view.step)
        c.ask(true); c.ask(true); c.confirm(true)
        assertEquals(SyntheticContextStep.Answer, c.view.step)
        assertEquals(SyntheticContextController.FIXTURE_ANSWER, c.view.answer)
        assertEquals(1, c.view.questions); assertTrue(c.view.preview.isEmpty())
        c.clear(); assertEquals(SyntheticContextView(), c.view)
    }
    @Test fun rejectedPreviewRequiresFreshAttempt() = runBlocking {
        val c = SyntheticContextController({ true }, {})
        c.begin(true); c.preview(true); c.confirm(false); c.confirm(true); c.ask(true)
        assertEquals(SyntheticContextView(), c.view)
        c.begin(true); assertEquals(1, c.view.binds); assertEquals(0, c.view.uploads)
    }
    @Test fun oldUploadCannotPaintAfterClearAndNewAttempt() = runBlocking {
        val entered = CompletableDeferred<Unit>(); val finish = CompletableDeferred<Unit>()
        val c = SyntheticContextController({ true }, {}, { path ->
            if (path == "/v1/device/context") { entered.complete(Unit); finish.await() }
        })
        c.begin(true); c.preview(true)
        val old = async { runCatching { c.confirm(true) } }
        entered.await(); c.clear(); c.begin(true); finish.complete(Unit); old.await()
        assertEquals(SyntheticContextStep.Bound, c.view.step)
        assertEquals(1, c.view.binds); assertEquals(0, c.view.uploads); assertNull(c.view.answer)
    }
    @Test fun routeLossAndDisposeCannotPublishLateAnswer() = runBlocking {
        var current = true
        val entered = CompletableDeferred<Unit>(); val finish = CompletableDeferred<Unit>()
        val published = mutableListOf<SyntheticContextView>()
        val c = SyntheticContextController({ current }, { published.add(it) }, { path ->
            if (path == "private-question") { entered.complete(Unit); finish.await() }
        })
        c.begin(true); c.preview(true); c.confirm(true)
        val old = async { runCatching { c.ask(true) } }
        entered.await(); current = false; c.dispose(); val before = published.size
        finish.complete(Unit); old.await()
        assertEquals(SyntheticContextView(), c.view); assertEquals(before, published.size)
        assertFalse(published.any { it.answer != null })
        current = true; c.begin(true); assertEquals(SyntheticContextView(), c.view)
    }
}
