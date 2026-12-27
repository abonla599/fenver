package xyz.fenever.assistant.nativeapp.ui

import android.graphics.Bitmap
import kotlinx.coroutines.*
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test
import xyz.fenever.assistant.nativeapp.*

class AvatarControllerTest {
    private val a = RenewalIdentity("a", "https://one.invalid", 1)
    private val photo = Bitmap()
    private val first = LoadedAvatar(AvatarDescriptor("r1"), photo)

    @Before fun reset() {
        Prefs.active = a
        Prefs.writes.clear()
        AvatarRepository.load = { _, _ -> first }
    }

    @Test fun mountedPhotoHiddenBeforeDisposal() = runBlocking {
        val old = AvatarController(a)
        old.load()
        assertSame(photo, old.display.photo)
        for (next in listOf(a.copy(owner = "b"), a.copy(server = "https://two.invalid"),
                            a.copy(generation = 3))) {
            Prefs.active = next
            assertFalse("previous mount exposed its graphic", old.display.hasGraphic)
        }
    }

    @Test fun lateSaveCannotLeavePreviewOrBusyState() = runBlocking {
        val old = AvatarController(a)
        old.load()
        old.openEditor()
        val preview = Bitmap()
        val reply = CompletableDeferred<LoadedAvatar>()
        AvatarRepository.save = { _, _ -> reply.await() }
        val job = launch(start = CoroutineStart.UNDISPATCHED) {
            old.save(old.editor!!, AvatarChoice.Photo(preview))
        }
        assertSame(preview, old.display.photo)
        Prefs.active = a.copy(owner = "b", generation = 2)
        val next = AvatarController(Prefs.active)
        AvatarRepository.load = { _, previous -> assertNull(previous); error("offline") }
        next.load()
        assertNull(next.display.photo)
        assertTrue(next.refreshNeeded)
        reply.complete(LoadedAvatar(AvatarDescriptor("r2"), Bitmap()))
        job.join()
        assertFalse(old.saving)
        assertFalse(old.display.hasGraphic)
        assertNull(old.note)
        assertEquals(listOf(a), Prefs.writes)
        assertNull(next.display.photo)
    }

    @Test fun lateRefreshAfterRapidSwitchDropsOldImage() = runBlocking {
        val old = AvatarController(a)
        old.load()
        val reply = CompletableDeferred<LoadedAvatar>()
        AvatarRepository.load = { _, _ -> reply.await() }
        val job = launch(start = CoroutineStart.UNDISPATCHED) { old.load() }
        Prefs.active = a.copy(owner = "b", generation = 2)
        Prefs.active = a.copy(generation = 3)
        reply.complete(first)
        job.join()
        assertFalse(old.loading)
        assertFalse(old.display.hasGraphic)
        assertEquals(listOf(a), Prefs.writes)
    }

    @Test fun offlineRefreshKeepsOnlyOwnVerifiedImageUntilRevisionChanges() = runBlocking {
        val controller = AvatarController(a)
        controller.load()
        AvatarRepository.load = { _, _ -> error("offline") }
        controller.load()
        assertTrue(controller.refreshNeeded)
        assertSame(photo, controller.display.photo)
        AvatarRepository.load = { id, previous ->
            val image = previous?.reuse(id, "r1", true)
            assertSame(photo, image)
            LoadedAvatar(first.descriptor, image)
        }
        controller.load()
        assertFalse(controller.refreshNeeded)
        AvatarRepository.load = { id, previous ->
            assertNull(previous?.reuse(id, "r2", true))
            LoadedAvatar(AvatarDescriptor("r2"), imageUnavailable = true)
        }
        controller.load()
        assertTrue(controller.refreshNeeded)
        assertNull(controller.display.photo)
    }
}
