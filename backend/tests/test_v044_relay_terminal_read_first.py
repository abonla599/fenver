"""Source integration contract for the native ordinary-turn canonical read.

The Kotlin pure terminal/metadata tests cover classification and exact row
matching independently. Keep the dispatch integration gated on this narrow
backend append contract instead of treating every terminal frame as proof.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHAT = (ROOT / 'android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui/ChatUi.kt').read_text(encoding='utf-8')
SERVER = (ROOT / 'backend/app/main.py').read_text(encoding='utf-8')
TERMINAL = CHAT.split('    fun streamInto(', 1)[1].split('    /** One existing PREPARING', 1)[0]
READ_FIRST = TERMINAL.split('} else if (canonicalTextAppend', 1)[1].split('} else if (localUserRowId != null) {', 1)[0]


def test_only_fresh_text_sends_opt_in_to_ordinary_server_append():
    assert 'canonicalTextAppend: Boolean = false' in TERMINAL
    assert CHAT.count('canonicalTextAppend = intent.attachments.isEmpty() && intent.text.isNotBlank()') == 1
    assert 'doneStatus == "completed"' in READ_FIRST
    assert '!doneId.isNullOrBlank() && !failed && !stopped' in READ_FIRST
    assert '!control.detachRequested && !control.stopClaimed' in READ_FIRST
    # Quoted replies retain their distinct canonical-reload protocol.
    assert TERMINAL.index('if (replyRef != null)') < TERMINAL.index('} else if (canonicalTextAppend')
    # Destructive prefix writes must not dispatch a model request. Answered
    # replacement is a separate revision-bound v2 operation, not an append.
    edit = CHAT.split('suspend fun applyHistoryMutation(', 1)[1].split('    fun ', 1)[0]
    assert 'persist(next, runScope)' in edit
    assert 'streamInto(' not in edit and 'canonicalTextAppend' not in edit
    replace = CHAT.split('fun replaceAnswered(', 1)[1].split('suspend fun applyHistoryMutation(', 1)[0]
    assert 'Api.answerReplacement.prepare(sid, grant, fixed, ::selected, editedContent)' in replace
    assert 'canonicalTextAppend' not in replace and 'streamInto(' not in replace
    assert 'confirmedAnswerReplacementRows(' in replace and 'persist(' not in replace


def test_server_completes_after_saving_the_user_and_assistant():
    stream = SERVER.split('def launch_stream_run', 1)[1].split('@app.post("/v1/chat/stream")', 1)[0]
    user_save = stream.index('user_message_ref = sessions_store.add_chat_user_message(')
    receipt = stream.index('user_message_ref=user_message_ref')
    claim = stream.index('if run.session_id and run.claim_message_save():')
    assistant_save = stream.index('sessions_store.add_chat_assistant_message(', claim)
    assert user_save < receipt < claim < assistant_save < stream.index('"status": "completed"')
    assistant_call = stream[assistant_save:stream.index(')', assistant_save) + 1]
    assert 'full_text, run.message_id' in ' '.join(assistant_call.split())
    assert 'user_message_ref=user_message_ref' in assistant_call
    prepare = SERVER.split('def _prepare_chat(', 1)[1].split('def _require_session_owner', 1)[0]
    assert 'f"[附件] {names}"' in prepare  # attachment text differs from local bare draft


def test_same_origin_read_retry_is_bounded_and_never_replays_write():
    read = 'refreshMessageMetadata(scopedRead = settledScope)'
    guard = 'mine() && settledScope.current() && !historyWritesBlocked()'
    assert READ_FIRST.count(read) == 2
    assert READ_FIRST.count(guard) == 2
    assert READ_FIRST.index(guard) < READ_FIRST.index('delay(120)') < READ_FIRST.rindex(guard) < READ_FIRST.rindex(read)
    assert 'persist(' not in READ_FIRST and 'sendNow(' not in READ_FIRST
    assert 'metadataRefreshBlocked = true' in READ_FIRST
    assert 'NetMinder.noteSuccess()' in READ_FIRST
    assert 'canonicalHistoryMatchesThisTurn(doneId,' in TERMINAL
    assert 'normal = suggestionHistoryReady && thisTurnInHistory' in TERMINAL
    assert '!historyWritesBlocked()' in TERMINAL.split('normal = suggestionHistoryReady', 1)[1].split('if (mine() && normal', 1)[0]
