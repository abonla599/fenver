import re
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"


def test_quote_state_has_one_lease_and_rendered_send_cannot_downgrade():
    chat = (UI / "ChatUi.kt").read_text()
    vm = (UI / "ComposerViewModel.kt").read_text()
    state = (UI / "ComposerReplyState.kt").read_text()
    assert "State<ReplyPresentation<ReplyTarget, QuoteOrigin>?>" in vm
    assert "ComposerReplyState<ReplyTarget, MessageScope, QuoteOrigin>" in vm
    assert "reply.dispose()" in vm
    assert "ReplyPresentation<T, O>(val target: T, val origin: O, val lease: Any)" in state
    assert "selected === selection" in state
    assert "rendered.lease === current?.lease" in state
    assert "QuoteOrigin(Prefs.requestIdentity(), navigation.capture())" in chat
    assert "composerVm.reply.clearOutside(currentQuoteOrigin())" in chat
    assert "replyLease != null && currentReply() === replyLease" in chat
    assert "replyScope?.current() == true" in chat
    assert "origin != currentQuoteOrigin() || !hostCurrent()" in chat
    assert "!composerVm.reply.matches(rendered, origin)" in chat
    keyboard_send = chat.split("onSendKey = {", 1)[1].split("attachOpen = attachOpen", 1)[0]
    assert "if (bucketAtRender.state.ownsEditor(editorLeaseAtRender))" in keyboard_send
    assert "sendFromComposer(input.text, renderedReply, quoteOriginAtRender, composerFocusAtRender)" in keyboard_send
    assert re.search(r"if \(bucketAtRender\.state\.ownsEditor\(editorLeaseAtRender\)\)\s*"
                     r"sendFromComposer\(input\.text, renderedReply, quoteOriginAtRender, composerFocusAtRender\)", keyboard_send)
    assert keyboard_send.count("sendFromComposer(") == 1
    assert "onSend = { sendFromComposer(input.text, renderedReply, quoteOriginAtRender, composerFocusAtRender) }" in chat
    assert "sendNow(item.text, reply = null, queuedDispatch = claim)" in chat

def test_body_context_materialization_preserves_quote_and_explicit_send_guard():
    chat = (UI / "ChatUi.kt").read_text()
    wrapper = chat.split("fun sendFromComposer(", 1)[1].split("fun dismissHomeRecommendation", 1)[0]
    assert wrapper.index("!composerVm.reply.matches(rendered, origin)") < wrapper.index("input = TextFieldValue(contextualText")
    assert "origin != currentQuoteOrigin() || !hostCurrent()" in wrapper
    assert "currentReply() != null" in wrapper and "rendered != null" in wrapper
    assert "sendComposer(input.text, rendered, origin)" in wrapper
