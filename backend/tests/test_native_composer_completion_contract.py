"""Composer completion is a local, explicitly accepted, exact-draft affordance."""
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / 'android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui'
HOST = (UI / 'ChatUi.kt').read_text()


def test_prediction_uses_confirmed_current_history_and_never_an_external_model():
    block = HOST.split('fun completionAllowed(', 1)[1].split('InputCard(', 1)[0]
    for gate in ('composerRenderCurrent()', 'drawerCurrent()', 'foreground', '!historyWritesBlocked()',
                 '!busy', '!streamVisible', '!streamActive', '!preparingSend', '!awaitingReplySync',
                 'currentReply() == null', '!hasDraftAttachments()', 'selectedTaskFollowup == null',
                 '!voice.listening', 'history.ready(catalogIdentity, sessionId, sessionEpoch, rows)'):
        assert gate in block
    assert 'localTurnPrompts' in block and 'HOME_QUICK_PROMPT_GROUPS' in block
    assert 'modelTurnPrompts' not in block and 'Api.' not in block
    assert 'input.composition != null' in block and 'input.selection.start' in block


def test_acceptance_rechecks_actual_draft_lease_and_current_scope_without_sending():
    block = HOST.split('onCompletion = { proposal ->', 1)[1].split('focusRequester = inputFocus,', 1)[0]
    for gate in ('completionAllowed(historyRows())', 'composerHadFocus[0]', 'composerRenderCurrent()',
                 'bucketAtRender.state.current(capture)', 'completionRowsAtRender == messages',
                 'proposal.appendIfCurrent(input.text', 'input.composition != null'):
        assert gate in block
    assert 'input = TextFieldValue(completed, selection = TextRange(completed.length))' in block
    assert 'sendNow' not in block and 'sendFromComposer' not in block


def test_field_focus_and_ime_guards_preserve_normal_input_and_accessibility():
    field = HOST.split('private fun InputCard(', 1)[1].split('internal class PopupTextToolbar(', 1)[0]
    assert 'var predictionFocused by remember(editorLease)' in field
    assert '.onFocusChanged' in field and 'predictionFocused = it.isFocused' in field
    assert 'it.appendIfCurrent(input.text' in field
    assert 'input.composition != null' in field
    assert 'if (predictionFocused && !gateOn && latestCompletion == proposal' in field
    assert 'onCompletion(proposal)' in field
    assert 'contentDescription = "补全输入：${proposal.suffix}"' in field
    assert 'keyboardActions = KeyboardActions(onSend = { onSendKey() })' in field
