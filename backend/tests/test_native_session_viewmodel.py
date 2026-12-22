"""Static wiring gate; SessionViewModelTest validates the actual AndroidX store on JVM."""
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
CHAT = (UI / "ChatUi.kt").read_text()
VM = (UI / "SessionViewModel.kt").read_text()


def test_single_scoped_viewmodel_authority():
    assert "val navigationStore = remember(identityId, navigationServer)" in CHAT
    assert "SessionViewModel.obtain<UiMsg>(navigationStore, identityId, navigationServer, Prefs.lastSessionId)" in CHAT
    assert "DisposableEffect(navigationStore) { onDispose { navigationStore.clear() } }" in CHAT
    assert "val navigation = navigationViewModel.navigation" in CHAT
    assert "SessionNavigation(identityId, navigationServer" not in CHAT
    assert "mutableStateOf(SessionNavigationSnapshot<UiMsg>" not in CHAT
    assert "var sessionId by navigation.sessionId" in CHAT
    assert "var messages by navigation.messages" in CHAT
    assert "var sessionEpoch by navigation.epoch" in CHAT
    assert "var sessionLoading by navigation.loading" in CHAT
    assert "var historyAwaitingLoad by navigation.historyAwaitingLoad" in CHAT


def test_lifecycle_owner_uses_real_store_and_disposes_old_navigation():
    assert ") : ViewModel()" in VM
    assert "private val snapshot = mutableStateOf(SessionNavigationSnapshot<M>(initialSessionId))" in VM
    assert "val navigation = SessionNavigation(owner, server, { snapshot.value }, { snapshot.value = it })" in VM
    assert "ViewModelProvider(store, factory)[SessionViewModel::class.java]" in VM
    assert "check(vm.owner == owner && vm.server == server)" in VM
    clear = VM.split("override fun onCleared()", 1)[1].split("companion object", 1)[0]
    assert clear.index("navigation.dispose()") < clear.index("snapshot.value = SessionNavigationSnapshot")
    assert 'SessionNavigationSnapshot("", epoch = snapshot.value.epoch + 1)' in clear
    assert "SavedStateHandle" not in VM and "Prefs." not in VM and "Api." not in VM


def test_viewmodel_does_not_add_network_or_cross_host_state():
    assert "remember(navigationStore)" in CHAT
    assert "viewModelScope" not in VM
    assert "suspend fun load" not in VM
    assert "import android.content.Context" not in VM
    assert "import android.app.Activity" not in VM
    assert "ActivityViewModel" not in VM
    assert "val owner: String" in VM and "val server: String" in VM
