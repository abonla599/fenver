"""The consumer app has no global provider mutations or token adoption entry."""
from pathlib import Path

PKG = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
API = (PKG / "Api.kt").read_text()
CHAT = (PKG / "ui/ChatUi.kt").read_text()
SETTINGS = (PKG / "ui/SettingsUi.kt").read_text()


def test_consumer_has_no_global_model_write_or_manual_token_route():
    corpus = "\n".join(p.read_text(encoding="utf-8") for p in PKG.rglob("*.kt"))
    assert '"/v1/providers' not in corpus
    assert '"/v1/admin' not in corpus
    assert '"/v1/auth/admin-reauth' not in corpus
    assert '"/v1/auth/adopt"' not in corpus
    for method in ("updateProvider", "addProvider", "deleteProvider", "testProvider",
                   "testProviderDraft", "setDefaultProvider", "adopt"):
        assert f"Api.{method}(" not in CHAT + SETTINGS
    assert 'FormRow("访问令牌"' not in SETTINGS


def test_shared_model_row_is_read_only_but_personal_default_is_available():
    page = SETTINGS.split("private fun ProvidersPage(", 1)[1].split("private fun ProvRowCard(", 1)[0]
    shared = page.split('Text("共享模型"', 1)[1].split('Text("我的模型', 1)[0]
    assert "personal = false" in shared and "setMyDefault(id)" in shared
    for forbidden in ("onEdit =", "onTest =", "onDelete =", "onSiteDefault"):
        assert forbidden not in shared
    mine = page.split('Text("我的模型', 1)[1].split("// —— 表单", 1)[0]
    assert "personal = ownsProvider(p.id)" in mine
    for name in ("onEdit", "onTest", "onDelete", "onMyDefault"):
        assert name in mine
    assert "visibleProvider(id)" in page
    assert "Api.setMyDefaultProvider(id, credential)" in page


def test_personal_model_catalog_and_writes_require_ownership_and_identity():
    page = SETTINGS.split("private fun ProvidersPage(", 1)[1].split("private fun ProvRowCard(", 1)[0]
    assert "consumerOwnedProviderIds" in page and "parseProv(it, personal = false)" in page
    for name, next_name in (("runTest", "runDraftTest"), ("runDraftTest", "saveDraft"), ("saveDraft", "setMyDefault")):
        action = page.split(f"fun {name}(", 1)[1].split(f"fun {next_name}(", 1)[0]
        assert "ownsProvider(id)" in action
        assert action.index("captureProviderDefault(providerScope)") < action.index("scope.launch")
        assert "credential.current()" in action
    assert "Api.addMyProvider(body, credential)" in page
    assert "Api.updateMyProvider(id, body, credential)" in page
    assert "Api.deleteMyProvider(candidate.row.id, credential)" in page
    assert "ownsProvider(candidate.row.id)" in page
