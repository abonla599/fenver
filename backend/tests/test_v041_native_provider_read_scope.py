"""Provider catalog read scope and click-time default guards."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"

def test_provider_catalog_scope_is_noncredential_and_read_is_ticketed():
    s = (UI / "SettingsUi.kt").read_text(encoding="utf-8")
    p = (UI / "ProviderSettingsState.kt").read_text(encoding="utf-8")
    scope = s[s.index("internal fun currentProviderScope"):s.index("private val providerCache")]
    assert "Prefs.requestIdentity()" in scope and "identity.generation" in scope
    assert "Prefs.readIdentities()" in scope and "role" in scope
    assert "tokenFor" not in scope and "SecretStore" not in scope
    assert "providerCache.adopt(providerScope)" in s
    assert "val ticket = reads.begin(currentScope) ?: return" in s
    assert "if (!providerCache.begin(ticket, currentScope)) return" in s
    assert "providerRepository.read(ticket, ::current)" in s
    assert "current(ticket) && providerCache.publish(ticket, next, currentProviderScope())" in s
    assert "read.scope != scope || read.scope != currentScope || ticket !== read" in p
    assert "if (!current(ticket)) return null" in p and "fetch().takeIf { current(ticket) }" in p

def test_personal_default_uses_current_host_and_latest_intent_then_preserves_local_fallback():
    s = (UI / "SettingsUi.kt").read_text(encoding="utf-8")
    block = s[s.index("fun setMyDefault(id: String)"):s.index("Spacer(Modifier.height(12.dp))", s.index("fun setMyDefault(id: String)"))]
    assert "val intent = ++defaultIntent" in block
    guard = "if (!mounted() || intent != defaultIntent || !visibleProvider(id)) return@launch"
    assert block.count(guard) == 2
    assert block.index(guard) < block.index("Api.setMyDefaultProvider(id, credential)")
    assert block.rindex(guard) < block.index("Prefs.defaultProviderId = id")
    assert block.index("synchronized(Prefs)") < block.index("Prefs.defaultProviderId = id")
    assert "catch (e: CancellationException) { throw e }" in block
