from pathlib import Path

NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"


def test_attachment_transport_and_picker_bind_original_scope():
    chat = (NATIVE / "ui/ChatUi.kt").read_text()
    api = (NATIVE / "Api.kt").read_text()
    transport = (NATIVE / "AttachmentTransport.kt").read_text()
    assert "ExternalInputSlot<AttachmentLaunch>()" in chat
    assert "ticket.scope.renewal?.identity == attachmentIdentity && ticket.scope.current()" in chat
    assert "AttachmentLaunch(navigation.capture(), Api.messageScope(identityId, navigationServer))" in chat
    assert "val ticket = pickerSlot.consume()" in chat and "val ticket = cameraSlot.consume()" in chat
    body = chat.split("fun uploadPicked(", 1)[1].split("val picker = key", 1)[0]
    assert body.index("if (!attachmentCurrent(ticket)) return@launch") < body.index("Api.upload(payload.bytes, payload.name, payload.mime, ticket.scope)")
    assert "if (attachmentCurrent(ticket)) pending = pending +" in body
    assert "withContext(Dispatchers.IO)" in body
    assert "attachmentTransport.exchange(path, body, scope.server, scope.token, scope::current)" in api
    assert ".followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)" in transport
    assert "override fun isOneShot() = true" in transport
    assert '.header("Authorization", "Bearer " + token)' in transport
    assert "Request.Builder().url(server.trimEnd('/') + path)" in transport
