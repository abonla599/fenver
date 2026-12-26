"""The mounted composer may hand off ordinary text only across a verified local switch."""
from pathlib import Path

N = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
PREFS = (N / "Prefs.kt").read_text()
VM = (N / "ui/ComposerViewModel.kt").read_text()
BOOK = (N / "ui/ConversationDraftBook.kt").read_text()
VAULT = (N / "AccountDraftHandoff.kt").read_text()


def test_capture_precedes_explicit_switch_and_uses_account_incarnation():
    switch = PREFS.split("fun switchTo(userId: String)", 1)[1].split("fun touchIdentity", 1)[0]
    assert switch.index("currentDraftAccountKey()") < switch.index("currentId = userId")
    assert "takeIf { it.owner != hit.userId }?.let(accountDraftHandoff::capture)" in switch
    assert "DraftAccountKey(hit.userId, baseUrl, hit.addedAt)" in PREFS
    assert "if (requestIdentity() == identity) currentDraftAccountKey() else null" in PREFS


def test_forget_relogin_and_server_switch_retire_archive():
    for name, tail, required in (
        ("fun dropIdentity(userId: String)", "fun switchTo", "accountDraftHandoff.forgetOwner(userId)"),
        ("fun addIdentity(res: AuthResult)", "fun dropIdentity", "accountDraftHandoff.forgetOwner(res.user_id)"),
        ("fun clearAuth()", "\n}", "accountDraftHandoff.clear()"),
        ("var baseUrl: String", "var hapticsEnabled", "accountDraftHandoff.clear()"),
    ):
        section = PREFS.split(name, 1)[1].split(tail, 1)[0]
        assert required in section
    assert "accountDraftHandoff.forgetOwner(oldest.userId)" in PREFS
    assert "if (value.isEmpty()) accountDraftHandoff.forgetOwner(id)" in PREFS


def test_snapshot_owns_only_ordinary_text_and_never_reattaches_old_authority():
    assert "Prefs.draftAccountKey(identity) != key" in VM
    assert "PlainAccountDraft(d.text, d.selection.start, d.selection.end)" in VM
    assert "composer.restoreOrdinaryDraftValues(accountDraftHandoff.take(key)" in VM
    assert "accountDraftHandoff.retire(handoffLease)" in VM
    snapshot = BOOK.split("fun ordinaryDraftValues()", 1)[1].split("fun capture()", 1)[0]
    assert "ordinaryBucket()" in snapshot and "named.entries" in snapshot
    assert "replies" not in snapshot and "ready" not in snapshot
    assert "if (!bucket.hasDraft()) bucket.state.setDraft(value)" in snapshot
    assert "data class PlainAccountDraft(val text: String, val start: Int, val end: Int)" in VAULT
    assert "retained.size > 5" in VAULT and ".take(32)" in VAULT
    assert "SharedPreferences" not in VAULT and "File(" not in VAULT
