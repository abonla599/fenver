"""Static wiring only; Java payload and real Android SAF tested separately."""
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
UI=ROOT/"android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
CHAT=(UI/"ChatUi.kt").read_text()
ROW=(UI/"ConversationPresentation.kt").read_text()

def test_user_chosen_document_destination_and_one_shot_scope():
    frame=CHAT.split("val answerDocumentSlot =",1)[1].split("val voice = key(voiceOrigin)",1)[0]
    assert "remember(navigationStore) { ExternalInputSlot<LocalAnswerDocumentLease>() }" in frame
    assert "answerDocumentSlot.dispose()" in frame
    assert 'ActivityResultContracts.CreateDocument("text/markdown")' in frame
    assert frame.index("answerDocumentSlot.consume()") < frame.index("answerDocumentCurrent(lease)")
    assert frame.index('uri.scheme != "content"') < frame.index("ctx.contentResolver.openOutputStream")
    assert "FLAG_GRANT_WRITE_URI_PERMISSION" in frame
    assert frame.count("answerDocumentCurrent(lease)") >= 4
    assert "lease.payload.bytes()" in frame and "it.write(bytes)" in frame
    assert "takePersistableUriPermission" not in frame
    assert "getExternalFilesDir" not in frame and "Api." not in frame
    assert "CancellationException) { throw cancel }" in frame

def test_long_press_menu_only_and_confirmed_row_scope():
    guard=CHAT.split("fun answerDocumentCurrent(",1)[1].split("val answerDocumentPicker",1)[0]
    assert "voiceCurrent(lease.origin)" in guard and "hostCurrent()" in guard
    assert "singleOrNull" in guard and "historyWritesBlocked()" in guard
    assert "lease.payload.matches(" in guard
    assert "messages.count { it.messageRef == row.messageRef } == 1" in guard
    assert "messages.count { it.messageId == row.messageId } == 1" in guard
    frame=CHAT.split("onDownloadAnswer = {",1)[1].split("onToggleTrace",1)[0]
    assert "currentRow() && foreground" in frame and "answerDocumentSlot.begin(lease)" in frame
    assert "answerDocumentSlot.cancel(lease)" in frame
    assert "answerDocumentPicker.launch(AnswerMarkdownPayload.FILE_NAME)" in frame
    assert ROW.count('MessageMenuAction("下载回答"') == 1
    assert 'if (answerDownloadAvailable) MessageMenuAction("下载回答", enabled = !streaming' in ROW
    assert "if (active && menuOpen && !editing)" in ROW
