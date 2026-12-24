"""Account avatar picker, explicit save, fixed private transport and profile routing."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NATIVE = ROOT / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
UI = NATIVE / "ui"
CHAT = (UI / "ChatUi.kt").read_text()
PROFILE = (UI / "ProfileCenter.kt").read_text()
EDITOR = (UI / "AvatarUi.kt").read_text()
CONTROLLER = (UI / "AvatarController.kt").read_text()
AUTHORITY = (UI / "AvatarAuthority.kt").read_text()
PHOTO = (UI / "AvatarPhoto.kt").read_text()
WIRE = (NATIVE / "AvatarRepository.kt").read_text()
TRANSPORT = (NATIVE / "AvatarTransport.kt").read_text()
PREFS = (NATIVE / "Prefs.kt").read_text()


def test_topbar_profile_same_mounted_scope_and_editor_back_keeps_profile():
    assert "remember(navigationStore) { AvatarController(catalogIdentity) }" in CHAT
    assert "DisposableEffect(avatarController) { onDispose { avatarController.dispose() } }" in CHAT
    assert "LaunchedEffect(avatarController) { avatarController.load() }" in CHAT
    assert "avatar = if (drawerCurrent()) avatarController.display else AvatarDisplay(null)" in CHAT
    assert "avatar = avatarController" in CHAT
    assert "fun avatarRouteCurrent() = profileIdentity === displayedProfile" in CHAT
    assert "settingsPage == displayedSettingsPage" in CHAT
    assert "drawerCurrent()" in CHAT.split("fun avatarRouteCurrent()", 1)[1].split("fun openAccountAvatar()", 1)[0]
    assert "avatarRouteCurrent() && !voice.listening && avatarController.editor == null" in CHAT
    assert "avatarController.selectionCurrent(acceptedTicket)" in CHAT
    assert "avatarController.save(acceptedTicket, choice)" in CHAT
    # Old profile callbacks can already be dispatched when the editor opens; only the
    # editor receives dismissal/navigation until that editor is closed.
    profile_callbacks = CHAT.split("ProfileCenter(displayedIdentity,", 1)[1].split("avatar = avatarController,", 1)[0]
    close_callback, route_callback = profile_callbacks.split("onOpenRoute = {", 1)
    assert "if (profileIdentity === displayedIdentity && avatarController.editor == null && settingsPage == null)" in close_callback
    assert "if (profileIdentity === displayedIdentity && avatarController.editor == null && drawerCurrent() && !voice.listening && settingsPage == null)" in route_callback
    assert "Dialog(" not in PROFILE and "if (avatar.editor == null)" not in PROFILE
    assert "val profileScroll = rememberScrollState()" in PROFILE
    assert "verticalScroll(profileScroll)" in PROFILE
    assert "AvatarEditor(" not in PROFILE
    assert "AvatarEditor(avatarController, ticket)" in CHAT
    assert "if (avatarRouteCurrent()) avatarController.editor?.let { ticket ->" in CHAT
    assert "onEditAvatar = ::openAccountAvatar" in CHAT
    assert "accountAvatar = avatarController" in CHAT
    assert "onEditAccountAvatar = ::openAccountAvatar" in CHAT
    assert "onRefreshAccountAvatar = ::refreshAccountAvatar" in CHAT
    assert "onClick = onEditAvatar" in PROFILE
    assert 'contentDescription = "编辑头像"' in PROFILE and "Modifier.size(60.dp)" in PROFILE
    assert "avatar.editable && !avatar.loading && !avatar.saving" in PROFILE
    assert "if (avatar.refreshNeeded) TextButton" in PROFILE
    assert "ProfileCenterRoute.Accounts" in PROFILE and "ProfileCenterRoute.Settings" in PROFILE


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
    assert "头像保存结果未确认，请返回并刷新后再试" in CONTROLLER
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
