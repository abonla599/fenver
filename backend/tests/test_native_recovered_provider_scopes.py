from pathlib import Path
PKG = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
API = (PKG / "Api.kt").read_text()
SETTINGS = (PKG / "ui/SettingsUi.kt").read_text()
CHAT = (PKG / "ui/ChatUi.kt").read_text()

def test_model_form_tests_and_writes_capture_origin_before_launch():
    page = SETTINGS.split("private fun ProvidersPage(", 1)[1].split("private fun ProvRowCard(", 1)[0]
    for name, next_name in (("runTest", "runDraftTest"), ("runDraftTest", "saveDraft"), ("saveDraft", "setMyDefault")):
        action = page.split(f"fun {name}(", 1)[1].split(f"fun {next_name}(", 1)[0]
        assert action.index("captureProviderDefault(providerScope)") < action.index("scope.launch")
        assert "mounted()" in action and "credential.current()" in action and "CancellationException" in action
        if name != "runTest": assert action.index("val body = draft()") < action.index("scope.launch")
    assert "formIntents.beginSave()" in page and "formIntents.finishSave(ticket)" in page
    assert "confirmDel !== candidate" in page and "Api.deleteMyProvider(candidate.row.id, credential)" in page
    assert "Api.setMyDefaultProvider(id, credential)" in page
    for path in ("/v1/me/providers", "/v1/providers"):
        assert f'messageRequest("{path}/test", rec.toString(), "POST", scope)' in API
        assert f'messageRequest("{path}/" + enc(id), rec.toString(), "PUT", scope)' in API

def test_model_card_uses_proven_latest_record_and_immediate_local_choice():
    load = CHAT.split("suspend fun loadProviderRecordsNow()", 1)[1].split("fun loadProviderRecords()", 1)[0]
    assert "Api.myProviders(identity)" in load and "modelRecords.publish(ticket, currentProviderScope())" in load
    save = CHAT.split("fun saveModelCapabilities(", 1)[1].split("fun currentCatalog(", 1)[0]
    assert "modelRecords.provenFor(active)" in save and "if (item.shared) return" in save
    assert save.index("val body =") < save.index("scope.launch")
    assert "Api.updateMyProvider(id, body, credential)" in save
    assert save.index("invalidateProviderRecords()") < save.index("loadProviderRecordsNow()")
    pick = CHAT.split("onPick = { id ->", 1)[1].split("},\n                )", 1)[0]
    assert pick.index("Prefs.defaultProviderId = id") < pick.index("scope.launch")
    assert "intent != modelDefaultIntent" in pick and "Api.setMyDefaultProvider(id, credential)" in pick


def test_adoption_only_commits_original_admin_mount():
    block = SETTINGS.split('FormRow("访问令牌"', 1)[1].split("confirmDel?.let", 1)[0]
    assert block.index("val origin = RenewalIdentity") < block.index("scope.launch")
    assert "Api.adopt(t, origin)" in block and "tokenBusy || !mounted() || !admin" in block
    commit = block.split("synchronized(Prefs)", 1)[1].split("onAdopted()", 1)[0]
    assert commit.index("if (!currentAdoption()) return@launch") < commit.index("Prefs.addIdentity(")
    assert "intent.cleanupAllowed(adopted, currentProviderScope())" in block
    assert "Api.logout(dead, accepted)" in block
