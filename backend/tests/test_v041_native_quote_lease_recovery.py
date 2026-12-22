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
    assert "onSendKey = { sendComposer(input.text, renderedReply, quoteOriginAtRender) }" in chat
    assert "onSend = { sendComposer(input.text, renderedReply, quoteOriginAtRender) }" in chat
    assert "sendNow(item.text, reply = null, queuedDispatch = claim)" in chat
