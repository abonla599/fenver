from pathlib import Path

NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"


def test_attachment_transport_and_picker_bind_original_scope():
    chat = (NATIVE / "ui/ChatUi.kt").read_text()
    intake = (NATIVE / "ui/AttachmentIntake.kt").read_text()
    api = (NATIVE / "Api.kt").read_text()
    transport = (NATIVE / "AttachmentTransport.kt").read_text()
    assert "ExternalInputSlot<AttachmentLaunch>()" in chat
    assert "ticket.scope.renewal?.identity == attachmentIdentity && ticket.scope.current()" in chat
    assert "AttachmentLaunch(navigation.capture(), Api.messageScope(identityId, navigationServer))" in chat
    assert "val ticket = pickerSlot.consume()" in chat and "val ticket = cameraSlot.consume()" in chat
    assert "if (uri != null && ticket != null) uploadPicked(ticket," in chat
    assert "if (bmp != null && ticket != null) uploadPicked(ticket," in chat
    assert 'beginAttachment(cameraSlot) { camera.launch(null) }' in chat
    assert 'beginAttachment(pickerSlot) { picker.launch("image/*") }' in chat
    assert 'beginAttachment(pickerSlot) { picker.launch("*/*") }' in chat
    assert 'AttachmentPayload(out.toByteArray(), "camera.jpg", "image/jpeg")' in chat
    assert 'AttachmentPayload(bytes, name, ctx.contentResolver.getType(uri) ?: "application/octet-stream")' in chat
    body = chat.split("fun uploadPicked(", 1)[1].split("val picker = key", 1)[0]
    assert "completeAttachmentUpload(ticket, ::attachmentCurrent, read," in body
    assert "onAccepted = { pending = pending + it }" in body
    assert "onFailure = { setStatus(failure + it.message, true) }" in body
    assert "launchAttachmentPicker(slot, ticket, ::attachmentCurrent, launch)" in chat
    assert "if (!attachmentCurrent(ticket) || !slot.begin(ticket)) return" in intake
    assert "slot.cancel(ticket)" in intake
    assert "withContext(ioDispatcher)" in intake and "ioDispatcher: CoroutineDispatcher = Dispatchers.IO" in intake
    io = intake.split("val payload = withContext(ioDispatcher)", 1)[1]
    assert io.index("if (!scopeCurrent(ticket.scope)) throw CancellationException") < io.index("read()")
    assert "scopeCurrent: (MessageScope) -> Boolean = { it.current() }" in intake
    assert "Api.upload(payload.bytes, payload.name, payload.mime, scope)" in intake
    send = intake.split("val payload = withContext", 1)[1]
    assert send.index("if (!attachmentCurrent(ticket)) return") < send.index("transport(payload, ticket.scope)")
    assert "if (attachmentCurrent(ticket)) onAccepted(AttItem(u.id, u.name, u.kind, u.size))" in send
    assert "if (attachmentCurrent(ticket)) onFailure(e)" in send
    assert "catch (e: CancellationException)" in send and "throw e" in send
    assert "attachmentTransport.exchange(path, body, scope.server, scope.token, scope::current)" in api
    assert ".followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)" in transport
    assert "override fun isOneShot() = true" in transport
    assert '.header("Authorization", "Bearer " + token)' in transport
    assert "Request.Builder().url(server.trimEnd('/') + path)" in transport
