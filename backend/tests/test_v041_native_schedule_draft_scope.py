"""Native schedule read/save controller wiring, complementary to the JVM behavior tests."""
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend"))
from tests.test_apk_release_discipline import _code  # noqa: E402

UI = REPO / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"


def _body(source, anchor):
    start = source.index("{", source.index(anchor))
    depth = 0
    for i in range(start, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return source[start:i + 1]
    raise AssertionError(anchor)


def test_schedule_scope_is_noncredential_and_adopted_before_ui():
    ui = _code(UI / "ScheduleUi.kt")
    assert "Prefs.requestIdentity().takeIf { it.owner.isNotBlank() }" in ui
    assert "ScheduleScopeKey(it.owner, it.server, it.generation)" in ui
    assert "Prefs.renewalScope(" not in ui and "Prefs.tokenFor(" not in ui
    page = _body(ui, "fun SchedulePage(")
    assert page.index("scheduleScreens.adopt(identity)") < page.index("ScheduleContent(state")
    assert "key(state.scope)" in page
    assert "DisposableEffect(host)" in ui and "draft.mount(host)" in ui and "draft.unmount(host)" in ui
    assert "if (mounted()) onValChanged(state.snapshot.label)" in ui


def test_real_get_and_put_use_captured_read_and_save_tickets_only():
    ui = _code(UI / "ScheduleUi.kt")
    drafts = _code(UI / "ScheduleDrafts.kt")
    assert ui.count("Api.getSchedule(") == 1 and "{ day -> Api.getSchedule(day)" in ui
    assert ui.count("Api.putSchedule(") == 1 and "{ day, payload -> Api.putSchedule(day, toDto(payload))" in ui
    fetch = _body(ui, "fun fetch(")
    save = _body(ui, "fun save(")
    assert "draft.readCurrent(ticket, currentScheduleScope())" in fetch
    assert "draft.saveCurrent(ticket, currentScheduleScope())" in save
    assert "scheduleRepository.read(ticket, ::current)" in fetch
    assert "scheduleRepository.save(ticket, ::current)" in save
    assert "draft.beginSave(host, currentScheduleScope(), day, structure)" in save
    assert "ScheduleSaveTicket(host, s.day, s.revision, payload)" in drafts
    assert "s.day != day || s.structure != structure" in _body(drafts, "fun beginSave(")
    assert "val payload = s.items.filter { it.text.isNotBlank() }" in drafts
    assert "return get(ticket.target).takeIf { current() }" in drafts
    assert "return put(ticket.day, ticket.payload).takeIf { current() }" in drafts
    assert "CancellationException" in fetch and "throw e" in fetch
    assert "CancellationException" in save and "throw e" in save


def test_scope_day_revision_and_host_are_checked_before_publication():
    drafts = _code(UI / "ScheduleDrafts.kt")
    assert "mountedHost === host && host.scope == scope && scope == currentScope" in drafts
    assert "activeRead === ticket && mounted(ticket.host, currentScope)" in drafts
    assert "s.day == ticket.from && s.revision == ticket.revision" in drafts
    assert "activeSave === ticket && mounted(ticket.host, currentScope) && read().day == ticket.day" in drafts
    read = _body(drafts, "fun applyRead(")
    save = _body(drafts, "fun applySave(")
    assert read.index("if (!readCurrent(ticket, currentScope)) return false") < read.index("write(s.copy(")
    assert save.index("if (!saveCurrent(ticket, currentScope)) return null") < save.index("write(s.copy(")
    for fn in ("failRead", "finishRead", "failSave", "finishSave"):
        body = _body(drafts, "fun " + fn + "(")
        assert "currentScope" in body and body.index("currentScope") < body.index("write(")
    assert "data.day != ticket.target" in read and "data.day != ticket.day" in save


def test_dirty_confirmation_and_server_baseline_preserve_late_edit():
    drafts = _code(UI / "ScheduleDrafts.kt")
    assert "if (s.day.isNotEmpty() && s.dirty)" in drafts
    assert "ScheduleSwitchTicket(host, s.day, target, s.revision)" in drafts
    assert "if (ticket.revision != s.revision) return navigate(host, currentScope, ticket.target)" in drafts
    apply_save = _body(drafts, "fun applySave(")
    assert "val replace = s.revision == ticket.revision" in apply_save
    assert "val items = if (replace) serverItems else s.items" in apply_save
    assert "val pristine = snapshotOf(serverItems)" in apply_save
    assert "savedTick = if (snapshotOf(items) == pristine) s.savedTick + 1 else s.savedTick" in apply_save
    assert "write(read().copy(error = detail))" in _body(drafts, "fun failSave(")
    assert "write(read().copy(error = detail))" in _body(drafts, "fun failRead(")


def test_live_edit_and_picker_prerequisites_are_preserved():
    ui = _code(UI / "ScheduleUi.kt")
    assert "key(day, structure, index)" in ui
    assert "draft.canEdit(host, currentScheduleScope(), day, structure)" in ui
    assert "rows[index] = rows[index].copy(text = t, at = a)" in ui
    assert "onValueChange = { text = it; onLive(it, at) }" in ui
    assert "fun setTime(v: String) { at = v; onLive(text, v) }" in ui
    assert "private fun WheelColumn(" in ui
    assert "enabled = !snapshot.loading && !snapshot.saving" in ui
    assert "val enabled = dirty && !saving && canSave" in ui
    assert "if (savedFlash && !dirty)" in ui
    assert "Spacer(Modifier.height(28.dp))" in ui
