from pathlib import Path

NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"


def test_attachment_transport_and_picker_bind_original_scope():
    chat = (NATIVE / "ui/ChatUi.kt").read_text()
    intake = (NATIVE / "ui/AttachmentIntake.kt").read_text()
    api = (NATIVE / "Api.kt").read_text()
    transport = (NATIVE / "AttachmentTransport.kt").read_text()
    assert "ExternalInputSlot<AttachmentLaunch>()" in chat
    assert "ticket.scope.renewal?.identity == attachmentIdentity && ticket.scope.current()" in chat
    assert "AttachmentLaunch(navigation.capture(), Api.messageScope(identityId, navigationServer)," in chat
    assert "imageHint, composer.active.state.editorLease)" in chat
    assert "composer.ownsActiveEditor(ticket.editorLease)" in chat
    assert "val editorLease: Any," in intake
    assert "val ticket = pickerSlot.consume()" in chat and "val ticket = cameraSlot.consume()" in chat
    assert "ActivityResultContracts.GetMultipleContents()" in chat
    assert "if (ticket != null && attachmentCurrent(ticket) && uris.isNotEmpty())" in chat
    assert "val selected = uris.distinct()" in chat
    assert "if (bmp != null && ticket != null) uploadPicked(ticket," in chat
    assert 'beginAttachment(cameraSlot) { camera.launch(null) }' in chat
    assert 'beginAttachment(pickerSlot, imageHint = true) { picker.launch("image/*") }' in chat
    assert 'beginAttachment(pickerSlot) { picker.launch("*/*") }' in chat
    assert 'AttachmentPayload(out.toByteArray(), "camera.jpg", "image/jpeg")' in chat
    assert 'AttachmentPayload(bytes, name, mime)' in chat
    body = chat.split("fun uploadPicked(", 1)[1].split("val picker = key", 1)[0]
    assert body.index("if (!attachmentCurrent(ticket)") < body.index("composer.reserve(bucket,") < body.index("scope.launch {")
    assert "completeAttachmentUpload(ticket, ::rowCurrent," in body
    assert "t === ticket && bucket.owns(token)" in body
    assert "ticket.scope.renewal?.identity == attachmentIdentity && ticket.scope.current()" in body
    assert "onAccepted = { bucket.complete(token, it) }" in body
    assert "onFailure = { error ->" in body and "bucket.fail(token, when (error)" in body
    assert "fun ioCurrent() = token.alive() && ticket.scope.current()" in body
    assert "if (bucket.owns(token)) bucket.fail(token)" in body
    assert "Api.upload(payload.bytes, payload.name, payload.mime, originalScope, ::transportCurrent)" in body
    assert "fun transportCurrent() = ioCurrent() && picked.grantCurrent()" in body
    assert "if (!picked.grantCurrent()) throw SecurityException" in body
    assert "attachmentSerial.withLock" in body
    assert 'uri.scheme == "content"' in chat and "ctx.checkUriPermission(uri," in chat
    assert "Intent.FLAG_GRANT_READ_URI_PERMISSION" in chat
    assert "readBoundedAttachment(it) { current() && hasGrant() }" in chat
    assert "BoundedAttachmentBuffer(current = current)" in chat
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

def test_attachment_body_rechecks_lease_before_each_bounded_write():
    transport = (NATIVE / "AttachmentTransport.kt").read_text()
    # Revocation can happen after request dispatch as well as during a large
    # body. A failed response check alone cannot undo bytes already written.
    assert "ATTACHMENT_WRITE_CHUNK_BYTES = 64L * 1024" in transport
    assert "AttachmentScopeChanged : IOException()" in transport
    body = transport.split("override fun writeTo(", 1)[1].split("override fun isOneShot", 1)[0]
    assert body.index("ensureCurrent()") < body.index("ForwardingSink(sink)")
    chunks = body.split("while (remaining > 0)", 1)[1].split("override fun flush()", 1)[0]
    assert chunks.index("ensureCurrent()") < chunks.index("super.write(source, next)")
    assert "minOf(remaining, ATTACHMENT_WRITE_CHUNK_BYTES)" in chunks
    assert "payload.writeTo(guarded)" in body
    assert body.index("ensureCurrent()", body.index("payload.writeTo(guarded)")) < body.index("guarded.emit()")
    assert "guarded.close(" not in body


def test_attachment_draft_owner_and_transport_cap_match_server_contract():
    chat = (NATIVE / "ui/ChatUi.kt").read_text()
    book = (NATIVE / "ui/ConversationDraftBook.kt").read_text()
    vm = (NATIVE / "ui/ComposerViewModel.kt").read_text()
    backend = (Path(__file__).resolve().parents[1] / "app/main.py").read_text()
    assert "MAX_CHAT_ATTACHMENTS = 5" in backend
    assert "MAX_DRAFT_ATTACHMENTS = 5" in book
    assert "MAX_HOST_STAGED_ATTACHMENTS = 20" in book
    assert "fun hasDraftAttachments() = composer.rows.isNotEmpty()" in chat
    assert "if (queuedItem == null && composer.hasUnready)" in chat
    assert "if (queuedItem == null && pending.size > MAX_DRAFT_ATTACHMENTS)" in chat
    assert "if (queuedItem == null && (composer.hasUnready || !intent.attachments.all { it in pending }))" in chat
    assert "val ready: List<A> get() = rows.mapNotNull { it.ready }" in book
    assert "composer.select(id)" in chat
    assert chat.index("composer.select(id)") < chat.index("val ticket = navigation.beginRead(id)")
    assert "composer.freshLocal()" in chat
    assert chat.index("composer.adoptLocal(created.session_id)") < chat.index("sessionId = created.session_id")
    assert "composer.drop(ticket.sessionId)" in chat
    assert "composer.drop(sessionId)" in chat
    assert "Prefs.requestIdentity() == identity" in vm
    assert "token.retire()" in book
    assert "private val alive = AtomicBoolean(true)" in book
    assert "named.clear()" in book and "composer.dispose()" in vm
    assert "quoteOriginAtRender == currentQuoteOrigin() && hostCurrent()" in chat


def test_attachment_entry_clicks_require_rendered_conversation_before_picker_launch():
    chat = (NATIVE / "ui/ChatUi.kt").read_text()
    guard = chat.split("fun composerRenderCurrent() =", 1)[1].split("val rowsAtRender", 1)[0]
    assert "bucketAtRender.state.ownsEditor(editorLeaseAtRender)" in guard
    assert "composer.isActive(bucketAtRender)" in guard
    assert "quoteOriginAtRender == currentQuoteOrigin() && hostCurrent()" in guard
    assert "if (composerRenderCurrent()) { attachOpen = !attachOpen; modelMenuOpen = false }" in chat
    for launch in ('beginAttachment(cameraSlot) { camera.launch(null) }',
                   'beginAttachment(pickerSlot, imageHint = true) { picker.launch("image/*") }',
                   'beginAttachment(pickerSlot) { picker.launch("*/*") }'):
        assert "if (composerRenderCurrent()) { attachOpen = false; " + launch + " }" in chat
    assert "if (composerRenderCurrent() && drawerCurrent() && fileMetadataRoute == null" in chat
    assert "attachOpen = false\n        retireFileMetadataRoute()\n        composer.select(id)" in chat
