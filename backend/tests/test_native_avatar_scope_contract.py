"""Account avatar picker, explicit save, fixed private transport and profile routing."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NATIVE = ROOT / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
UI = NATIVE / "ui"
CHAT = (UI / "ChatUi.kt").read_text()
EDITOR = (UI / "AvatarUi.kt").read_text()
CONTROLLER = (UI / "AvatarController.kt").read_text()
AUTHORITY = (UI / "AvatarAuthority.kt").read_text()
PHOTO = (UI / "AvatarPhoto.kt").read_text()
WIRE = (NATIVE / "AvatarRepository.kt").read_text()
TRANSPORT = (NATIVE / "AvatarTransport.kt").read_text()
PREFS = (NATIVE / "Prefs.kt").read_text()


def test_topbar_and_settings_use_same_scoped_avatar_and_editor_returns_details():
    assert "remember(navigationStore) { AvatarController(catalogIdentity) }" in CHAT
    assert "DisposableEffect(avatarController) { onDispose { avatarController.dispose() } }" in CHAT
    assert "LaunchedEffect(avatarController) { avatarController.load() }" in CHAT
    assert "avatar = if (drawerCurrent()) avatarController.display else AvatarDisplay(null)" in CHAT
    assert "fun avatarRouteCurrent() = settingsRoute === displayedRoute" in CHAT
    assert "drawerCurrent()" in CHAT.split("fun avatarRouteCurrent()", 1)[1].split("fun openAccountAvatar()", 1)[0]
    assert "avatarRouteCurrent() && !voice.listening && avatarController.editor == null" in CHAT
    assert "avatarController.selectionCurrent(acceptedTicket)" in CHAT
    assert "avatarController.save(acceptedTicket, choice)" in CHAT
    # A dispatched parent back/navigation action must not leave details during edit.
    assert "if (avatarController.editor != null || settingsRoute !== displayedRoute) return@BackHandler" in CHAT
    assert "settingsRoute === displayedRoute && avatarController.editor == null && drawerCurrent()" in CHAT
    assert "AvatarEditor(avatarController, ticket)" in CHAT
    assert "if (avatarRouteCurrent()) avatarController.editor?.let { ticket ->" in CHAT
    assert "accountAvatar = avatarController" in CHAT
    assert "onEditAccountAvatar = ::openAccountAvatar" in CHAT
    assert "onRefreshAccountAvatar = ::refreshAccountAvatar" in CHAT
    assert not (UI / "ProfileCenter.kt").exists()


def test_photo_picker_only_normalizes_explicit_selection_before_save():
    assert "remember(ticket) { ExternalInputSlot<AvatarEditorTicket>() }" in EDITOR
    assert "DisposableEffect(pickerSlot) { onDispose { pickerSlot.dispose() } }" in EDITOR
    assert "val accepted = pickerSlot.consume()" in EDITOR
    assert "accepted != null && controller.selectionCurrent(accepted)" in EDITOR
    assert "if (!controller.selectionCurrent(accepted)) return@launch" in EDITOR
    assert "withContext(Dispatchers.IO) { prepareAvatarPhoto(context, uri) }" in EDITOR
    assert "if (controller.selectionCurrent(accepted)) choice = local" in EDITOR
    assert "ActivityResultContracts.PickVisualMedia.ImageOnly" in EDITOR
    assert "pickerSlot.begin(ticket)" in EDITOR and "pickerSlot.cancel(ticket)" in EDITOR
    assert EDITOR.count("onSave(ticket, it)") == 1
    assert "Button(enabled = canChoose && choice != null" in EDITOR
    assert "controller.selectionCurrent(ticket)" in EDITOR
    assert "if (uri.scheme != \"content\")" in PHOTO
    assert "output.size() + n > SOURCE_LIMIT" in PHOTO
    assert "inJustDecodeBounds = true" in PHOTO and "inSampleSize = sample" in PHOTO
    assert "bounds.outWidth.toLong() * bounds.outHeight > 80_000_000L" in PHOTO
    assert "bitmap.width !in 1..1024 || bitmap.height !in 1..1024" in PHOTO
    assert "bitmap.recycle()" in PHOTO
    assert "catch (_: OutOfMemoryError)" in PHOTO and "catch (_: OutOfMemoryError)" not in EDITOR
    assert "Bitmap.createScaledBitmap(square, 256, 256" in PHOTO
    assert "Bitmap.CompressFormat.PNG" in PHOTO and "1..AVATAR_UPLOAD_LIMIT" in PHOTO
    assert "takePersistableUriPermission(" not in PHOTO + EDITOR
    assert "/v1/uploads" not in WIRE + TRANSPORT + PHOTO + EDITOR


def test_confirmation_generations_cache_and_old_server_readonly():
    assert "active == identity" in AUTHORITY and "editor === ticket" in AUTHORITY
    assert "write === ticket" in AUTHORITY and "editor != null" in AUTHORITY
    assert "write == null && editor == null && read == null" in AUTHORITY
    assert "mounted = false; editor = null; read = null; write = null" in AUTHORITY
    assert "var editable by mutableStateOf(false)" in CONTROLLER
    assert "if (descriptor == null)" in CONTROLLER
    assert "当前服务端版本暂不支持修改头像" in CONTROLLER
    assert "头像保存结果未确认，请刷新后再试" in CONTROLLER
    assert "if (authority.readCurrent(ticket, active())) publish(result)" in CONTROLLER
    assert "if (authority.saveCurrent(operation, active()))" in CONTROLLER
    assert "Prefs.rememberAvatar(identity, descriptor)" in CONTROLLER
    assert "identity != requestIdentity()" in PREFS.split("internal fun cachedAvatar(", 1)[1].split("private fun snapshotKey", 1)[0]
    assert "avatarCacheKey(identity.owner, identity.server)" in PREFS
    assert "json.encodeToString(value)" in PREFS.split("internal fun rememberAvatar(", 1)[1].split("private fun snapshotKey", 1)[0]
    assert "display = AvatarDisplay(null)" in CONTROLLER


def test_transport_never_replays_and_image_revision_must_match():
    assert 'internal const val AVATAR_PATH = "/v1/auth/avatar"' in TRANSPORT
    assert "followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)" in TRANSPORT
    assert "authenticator(Authenticator.NONE).proxyAuthenticator(Authenticator.NONE)" in TRANSPORT
    assert "override fun isOneShot() = true" in TRANSPORT
    assert ".method(if (body == null) \"GET\" else \"PUT\", body)" in TRANSPORT
    assert TRANSPORT.count("client.newCall(request).execute()") == 1
    assert "output.size() + count > cap" in TRANSPORT
    assert "source.contentLength() > cap" in TRANSPORT
    assert "X-Fenver-Avatar-Revision" in TRANSPORT
    assert "Prefs.latestRenewalScope(identity)" in WIRE and "scope::current" in WIRE
    assert 'get("$AVATAR_IMAGE_PATH?revision=$revision", scope)' in WIRE
    assert "response.revision != value.revision" in WIRE
    assert "response.mime != \"image/png\"" in WIRE
    assert "response.status == 404" in WIRE
    assert 'choice.bytes,\n                    "image/png"' in WIRE
    assert "loadImage(saved, captured)" in WIRE



def test_avatar_save_returns_to_details_with_unconfirmed_preview_and_private_write_lane():
    # A visible preview is not proof of server success. It is published prior
    # to the asynchronous operation, never written into pref metadata.
    save = CONTROLLER.split("suspend fun save(", 1)[1].split("fun dispose()", 1)[0]
    begin = save.index("authority.beginSave(")
    preview = save.index("presentation.begin(operation, preview)")
    shown = save.index("display = presentation.display")
    closed = save.index("if (editor === ticket) editor = null")
    network = save.index("AvatarRepository.save(identity, choice)")
    assert begin < preview < shown < closed < network
    assert "头像保存中（预览）" in save
    assert "authority.saveCurrent(operation, active())" in save
    assert "publish(result, operation)" in save
    assert "presentation.rollback(operation)" in save and "refreshNeeded = true" in save
    assert "authority.finishSave(operation, success)" in save
    assert "authority.closeEditor(ticket)" in save
    assert "Prefs.rememberAvatar(" not in save
    publish = CONTROLLER.split("private fun publish(", 1)[1].split("suspend fun load()", 1)[0]
    assert publish.index("if (!accepted) return false") < publish.index("Prefs.rememberAvatar(identity, descriptor)")
    # The parent launches the write in its still-mounted scope, not in the
    # editor's disposed coroutine when the dialog closes.
    assert "scope.launch(start = CoroutineStart.UNDISPATCHED)" in CHAT.split("AvatarEditor(avatarController, ticket)", 1)[1]
    # Serialize the wire operation across mounts and recheck the owner's
    # current renewal scope after admission. Never bypass transport auth.
    assert "private val writes = AvatarWriteLane()" in WIRE
    wire_save = WIRE.split("suspend fun save(", 1)[1]
    assert wire_save.index("writes.run(identity.owner)") < wire_save.index("val captured = scope(identity)")
    # Group by stable server-issued owner, not generation or base URL aliases.
    # Admission releases idle entries without retaining secrets or picker data.
    lane = (NATIVE / "AvatarWriteLane.kt").read_text()
    assert "getOrPut(owner)" in lane and "entry.mutex.withLock" in lane
    assert "it.users++" in lane and "entry.users--" in lane
    assert "if (entry.users == 0) entries.remove(owner)" in lane
    assert "loadImage(saved, captured)" in wire_save
    assert ".callTimeout(30, TimeUnit.SECONDS)" in WIRE


def test_avatar_image_reuse_still_checks_fresh_owner_descriptor_and_never_uses_preview():
    assert "private var confirmedImage: AvatarRevisionImage<Bitmap>? = null" in CONTROLLER
    assert "AvatarRevisionImage(identity, descriptor.revision, result.image)" in CONTROLLER
    assert "descriptor?.custom == true && result.image != null && !result.imageUnavailable" in CONTROLLER
    assert "AvatarRepository.load(identity, confirmedImage)" in CONTROLLER
    assert "confirmedImage = null" in CONTROLLER.split("fun dispose()", 1)[1]
    load = WIRE.split("suspend fun load(", 1)[1].split("suspend fun save(", 1)[0]
    assert load.index("val response = get(AVATAR_PATH, captured)") < load.index("previous?.reuse(identity, value.revision, value.custom)")
    assert "loadImage(value, captured, verifiedImage)" in load
    image = WIRE.split("private fun loadImage(", 1)[1].split("suspend fun load(", 1)[0]
    assert "if (!scope.current()) throw AvatarRequestFailed()" in image
    assert "canonicalImage(value, scope)" in image
    assert "choice.preview" not in WIRE
