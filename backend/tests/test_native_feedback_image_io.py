"""Feedback images must be bounded, asynchronous, and scoped to the mounted owner."""
from pathlib import Path

PKG = Path(__file__).resolve().parents[2] / 'android-native/app/src/main/java/xyz/fenever/assistant/nativeapp'
SETTINGS = (PKG / 'ui/SettingsUi.kt').read_text()
API = (PKG / 'Api.kt').read_text()
IO = (PKG / 'ui/FeedbackImageIo.kt').read_text()


def test_feedback_picker_and_submission_keep_content_reads_off_main():
    # Slice on actual UI sections, not comments or historical version labels.
    page = SETTINGS.split('private fun FeedbackPage(', 1)[1].split('private fun currentMemoryScope(', 1)[0]
    picker = page.split('val picker = rememberLauncherForActivityResult(', 1)[1].split('fun submit()', 1)[0]
    assert 'feedbackImageIo(::ioCurrent)' in picker
    assert 'originalBytes(uri, ::ioCurrent)' in picker and 'attachmentPreviewSample(bounds.outWidth, bounds.outHeight)' in picker
    assert 'BitmapFactory.decodeStream' not in picker
    submission = page.split('fun submit()', 1)[1].split('Spacer(Modifier.height(12.dp))', 1)[0]
    assert 'feedbackImageIo({ ioCurrent() && credential.identityCurrent() })' in submission
    assert '.readBytes()' not in submission
    assert 'readBoundedAttachment(input, MAX_ATTACHMENT_BYTES, current)' in IO
    assert 'withContext(dispatcher)' in IO and 'dispatcher: CoroutineDispatcher = Dispatchers.IO' in IO


def test_feedback_late_picker_or_mutation_cannot_switch_owner():
    page = SETTINGS.split('private fun FeedbackPage(', 1)[1]
    assert 'lease.current(Prefs.requestIdentity())' in page
    assert 'pickerSlot.dispose(); lease.dispose()' in page
    assert 'pickerSlot.consume() == null || !current()' in page
    assert 'credential.renewal?.identity != identity' in page
    assert 'Api.upload(payload.bytes, payload.name, payload.mime, credential, ::ioCurrent)' in page
    assert 'Api.submitUserFeedback(body, address, ids, credential, ::ioCurrent)' in page
    submit = API.split('internal suspend fun submitUserFeedback(', 1)[1].split('suspend fun cancelStreamRun', 1)[0]
    assert 'scope.current() && selectionCurrent()' in submit
    assert 'taskWriteTransport.exchange("/v1/user-feedback", body, scope.server, scope.token, ::current)' in submit
    assert 'callJson(' not in submit
    assert 'if (!current())' in submit
