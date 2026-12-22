package xyz.fenever.assistant.nativeapp

import androidx.lifecycle.ViewModelStore
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.StreamUiViewModel

class StreamUiViewModelTest {
    @Test fun presentationNeverResurrectsAfterFinishOrOrphan() {
        val vm = StreamUiViewModel()
        vm.begin()
        assertTrue(vm.activeState.value)
        assertTrue(vm.visibleState.value)
        vm.publishText("fixture")
        assertEquals("fixture", vm.textState.value)
        vm.toggleTrace()
        vm.toggleTrace()
        assertTrue(vm.settledExpanded())
        vm.hideOrphan()
        assertTrue(vm.activeState.value)
        assertFalse(vm.visibleState.value)
        vm.publishText("stale")
        assertNull(vm.textState.value)
        vm.finish()
        assertFalse(vm.activeState.value)
        vm.publishText("stale")
        assertNull(vm.textState.value)
        vm.begin()
        assertFalse(vm.settledExpanded())
    }
    @Test fun disposedMountedOwnerCannotPublish() {
        val store = ViewModelStore()
        val vm = StreamUiViewModel.obtain(store)
        vm.begin()
        vm.setStatus("fixture", true)
        store.clear()
        vm.begin()
        vm.publishText("stale")
        vm.setStatus("stale")
        assertFalse(vm.activeState.value)
        assertFalse(vm.visibleState.value)
        assertEquals("", vm.noticeState.value.text)
    }
}
