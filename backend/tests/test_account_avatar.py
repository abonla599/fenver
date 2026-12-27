"""Owner-private account avatar, additive routes and old-record compatibility."""
import json
import os
import shutil
import stat
import threading
import zlib
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.core import authz, avatar
from app.core.auth import AuthStore


PATH = "/v1/auth/avatar"
PW = "correct-horse-battery"


def png(*, w=4, h=4, extra=b"", overflow=False):
    ihdr = w.to_bytes(4, "big") + h.to_bytes(4, "big") + bytes([8, 2, 0, 0, 0])
    pixels = (b"\x00" + b"\xdc\x12\x78" * 4) * 4
    if overflow:
        pixels += b"x" * 100000
    return (avatar.PNG_MAGIC + avatar._png_chunk(b"IHDR", ihdr) + extra
            + avatar._png_chunk(b"IDAT", zlib.compress(pixels)) + avatar._png_chunk(b"IEND", b""))


def jpeg():
    import fitz
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 4, 4), False)
    pix.clear_with(132)
    blob = pix.tobytes("jpeg")
    marker = b"Exif\x00\x00PRIVATE_GPS_MARKER"
    return blob[:2] + b"\xff\xe1" + (len(marker) + 2).to_bytes(2, "big") + marker + blob[2:]


def test_registration_admin_creation_and_restarts_keep_random_preset(tmp_path, monkeypatch):
    assert avatar.INITIAL_PRESET_IDS == ("sprout", "moon", "cloud", "mountain", "sun", "star", "whale", "rabbit")
    picks = iter(["moon", "rabbit"])
    monkeypatch.setattr(avatar, "random_preset", lambda: next(picks))
    path = tmp_path / "users.json"
    store = AuthStore(str(path))
    person, _ = store.register("One", PW)
    admin_created = store.admin_create_user("Two", PW)
    assert store.avatar_profile(person.user_id).preset_id == "moon"
    assert store.avatar_profile(admin_created["user_id"]).preset_id == "rabbit"
    store.login("One", PW)
    restarted = AuthStore(str(path))
    assert restarted.avatar_profile(person.user_id).preset_id == "moon"
    assert restarted.avatar_profile(admin_created["user_id"]).preset_id == "rabbit"
    assert not (tmp_path / "avatars").exists()


def test_old_account_missing_fields_stable_without_rewrite_and_can_edit(tmp_path):
    path = tmp_path / "users.json"
    store = AuthStore(str(path))
    principal, token = store.register("Legacy", PW)
    rows = json.loads(path.read_text())
    rows[principal.user_id].pop("avatar_key")
    rows[principal.user_id].pop("avatar_preset_id")
    path.write_text(json.dumps(rows))
    old_bytes = path.read_bytes()
    old_store = AuthStore(str(path))
    assert old_store.resolve(token).user_id == principal.user_id
    expected = avatar.legacy_preset(principal.user_id)
    assert old_store.avatar_profile(principal.user_id).preset_id == expected
    assert AuthStore(str(path)).avatar_profile(principal.user_id).preset_id == expected
    assert path.read_bytes() == old_bytes
    profile = old_store.set_avatar_preset(principal.user_id, "cloud")
    assert profile.preset_id == "cloud"
    assert AuthStore(str(path)).avatar_profile(principal.user_id).revision == profile.revision


def test_avatar_api_owner_scope_no_store_no_credentials_and_persistence(client, enforced, monkeypatch):
    owner = enforced("Avatar owner")
    stranger = enforced("Avatar stranger")
    before = client.get(PATH, headers=owner)
    assert before.status_code == 200
    baseline = before.json()
    assert set(baseline) == {"preset_id", "custom", "revision", "editable"}
    assert baseline["preset_id"] in avatar.PRESET_IDS and not baseline["custom"] and baseline["editable"]
    assert before.headers["cache-control"] == "no-store"
    assert client.get(PATH).status_code == 401
    assert client.get(PATH + "/image", headers=owner).status_code == 404

    # Metadata is separate and cannot leak into existing authentication DTOs.
    assert set(client.get("/v1/auth/me", headers=owner).json()) == {"user_id", "username", "role"}
    owner_id = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    stale = baseline["revision"]
    selected = client.put(PATH, headers=owner, json={"preset_id": "sun"})
    assert selected.status_code == 200 and selected.json()["preset_id"] == "sun"
    assert selected.json()["revision"] != stale

    malicious_metadata = avatar._png_chunk(b"tEXt", b"location\x00PRIVATE_GPS_MARKER")
    uploaded = client.put(PATH + "/image", headers={**owner, "Content-Type": "image/png"},
                          content=png(extra=malicious_metadata))
    assert uploaded.status_code == 200, uploaded.text
    profile = uploaded.json()
    assert profile["custom"] and profile["preset_id"] == "sun"
    assert set(profile) == set(baseline)
    assert client.get(PATH + "/image", headers=owner, params={"revision": stale}).status_code == 409
    image = client.get(PATH + "/image", headers=owner, params={"revision": profile["revision"]})
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"
    assert image.headers["cache-control"] == "no-store"
    assert image.headers["x-content-type-options"] == "nosniff"
    assert image.headers["x-fenver-avatar-revision"] == profile["revision"]
    assert image.content.startswith(avatar.PNG_MAGIC) and b"PRIVATE_GPS_MARKER" not in image.content

    # Other ordinary users, and bootstrap admin, cannot use owner IDs or revision
    # strings as authority for reading / editing someone else's custom image.
    assert client.get(PATH + "/image", headers=stranger, params={"user_id": owner_id}).status_code == 404
    assert client.get(PATH + "/image", headers={"Authorization": "Bearer boot-token"}).status_code == 404
    assert client.put(PATH, headers=stranger, json={"user_id": owner_id, "preset_id": "star"}).status_code == 422
    assert client.get(PATH, headers=owner).json() == profile
    assert client.put(PATH, headers={"Authorization": "Bearer boot-token"}, json={"preset_id": "star"}).status_code == 403

    store_path = authz.auth_store.path
    users = json.loads(open(store_path, encoding="utf-8").read())
    assert all("image" not in record for record in users.values())
    assert "PRIVATE_GPS_MARKER" not in str(users)
    assert set(client.get("/v1/admin/users", headers={"Authorization": "Bearer boot-token"}).json()["users"][0]).isdisjoint({"avatar_key", "image", "pw_hash", "tokens"})

    monkeypatch.setattr(authz, "auth_store", AuthStore(store_path))
    assert client.get(PATH, headers=owner).json() == profile
    assert client.get(PATH + "/image", headers=owner, params={"revision": profile["revision"]}).content == image.content
    # Changing to preset atomically replaces custom content.
    assert client.put(PATH, headers=owner, json={"preset_id": "star"}).json()["custom"] is False
    assert client.get(PATH + "/image", headers=owner).status_code == 404


def test_jpeg_needs_client_conversion_to_png(client, enforced):
    import fitz
    owner = enforced("JPEG owner")
    blob = jpeg()
    headers = {**owner, "Content-Type": "image/jpeg"}
    assert client.put(PATH + "/image", headers=headers, content=blob).status_code == 415
    # Simulate the Android gallery converter: only decoded canvas pixels leave the client.
    converted = fitz.Pixmap(blob).tobytes("png")
    result = client.put(PATH + "/image", headers={**owner, "Content-Type": "image/png"},
                        content=converted)
    assert result.status_code == 200
    image = client.get(PATH + "/image", headers=owner)
    assert image.status_code == 200 and image.content.startswith(avatar.PNG_MAGIC)
    assert b"PRIVATE_GPS_MARKER" not in image.content
    assert avatar._clean_png(image.content)[1:] == (4, 4)


@pytest.mark.parametrize("blob,mime", [
    (b"<svg onload=alert(1)>", "image/svg+xml"),
    (b"not an image", "image/png"),
    (png(w=65535, h=65535), "image/png"),
    (png(overflow=True), "image/png"),
    (png()[:-10], "image/png"),
    (png() + b"<html>fake", "image/png"),
    (png(extra=avatar._png_chunk(b"acTL", b"\x00" * 8)), "image/png"),
    (png(), "image/jpeg"),
    (b"\xff\xd8\xff\xd9", "image/jpeg"),
    (b"\xff\xd8\xff\xc0\x00\x08\x08\xff\xff\xff\xff\x03\xff\xd9", "image/jpeg"),
])
def test_invalid_rasters_are_rejected_without_changing_avatar(client, enforced, blob, mime):
    owner = enforced("Invalid avatar")
    before = client.get(PATH, headers=owner).json()
    res = client.put(PATH + "/image", headers={**owner, "Content-Type": mime}, content=blob)
    assert res.status_code in (415, 422), res.text
    assert client.get(PATH, headers=owner).json() == before


def test_chunked_and_declared_caps_checked_before_decode(client, enforced, monkeypatch):
    owner = enforced("Bounded avatar")
    def unexpected(*args, **kwargs):
        pytest.fail("over-limit request reached image decoder")
    monkeypatch.setattr(avatar, "normalize_image", unexpected)
    def chunks():
        yield b"x" * (avatar.MAX_INPUT // 2)
        yield b"x" * (avatar.MAX_INPUT // 2)
        yield b"x"
    headers = {**owner, "Content-Type": "image/png"}
    assert client.put(PATH + "/image", headers=headers, content=chunks()).status_code == 413
    assert client.put(PATH + "/image", headers={**headers, "Content-Length": str(avatar.MAX_INPUT + 1)},
                      content=b"x").status_code == 413
    assert client.put(PATH, headers={**owner, "Content-Type": "application/json"},
                      content=b"x" * 1025).status_code == 413


def test_selected_preset_strict_payloads_and_defaults(client, enforced):
    owner = enforced("Preset validation")
    hdr = {**owner, "Content-Type": "application/json"}
    before = client.get(PATH, headers=owner).json()
    for raw in (b"{}", b'{"preset_id":"invalid"}', b'{"preset_id":"moon","preset_id":"sun"}',
                b'{"preset_id":"moon","image":"data:..."}', b'{"preset_id":true}'):
        response = client.put(PATH, headers=hdr, content=raw)
        assert response.status_code == 422 and client.get(PATH, headers=owner).json() == before
    boot = client.get(PATH, headers={"Authorization": "Bearer boot-token"}).json()
    assert not boot["editable"] and not boot["custom"]


def test_concurrent_decode_and_preset_commit_are_coherent(tmp_path, monkeypatch):
    store = AuthStore(str(tmp_path / "users.json"))
    principal, _ = store.register("Race", PW)
    original = avatar.normalize_image
    entered, resume = threading.Event(), threading.Event()
    def paused(blob, mime):
        entered.set()
        assert resume.wait(5)
        return original(blob, mime)
    monkeypatch.setattr(avatar, "normalize_image", paused)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(store.set_avatar_image, principal.user_id, png(), "image/png")
        assert entered.wait(5)
        selected = store.set_avatar_preset(principal.user_id, "star")
        resume.set()
        image = future.result(5)
    assert image.preset_id == "star" and image.image
    assert selected.revision != image.revision == store.avatar_profile(principal.user_id).revision


def test_disable_during_decode_does_not_commit_and_delete_cleans_sidecar(tmp_path, monkeypatch):
    store = AuthStore(str(tmp_path / "users.json"))
    principal, _ = store.register("Disabled race", PW)
    store.set_avatar_image(principal.user_id, png(), "image/png")
    saved = store.avatar_profile(principal.user_id)
    original = avatar.normalize_image
    entered, resume = threading.Event(), threading.Event()
    def paused(blob, mime):
        entered.set()
        assert resume.wait(5)
        return original(blob, mime)
    monkeypatch.setattr(avatar, "normalize_image", paused)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(store.set_avatar_image, principal.user_id, png(), "image/png")
        assert entered.wait(5)
        assert store.disable_user(principal.user_id)
        resume.set()
        with pytest.raises(avatar.AvatarUnavailable):
            future.result(5)
    assert store.enable_user(principal.user_id)
    assert store.avatar_profile(principal.user_id) == saved
    assert list((tmp_path / "avatars").glob("*.json"))
    assert store.delete_user(principal.user_id)
    assert not list((tmp_path / "avatars").glob("*.json"))


def test_alpha_gallery_png_and_complete_private_backup_restore(tmp_path):
    import fitz
    source = tmp_path / "custom-users-location"
    source.mkdir()
    path = source / "users.json"
    store = AuthStore(str(path))
    principal, token = store.register("Backup owner", PW)
    pixels = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 256, 256), True)
    pixels.clear_with(120)
    profile = store.set_avatar_image(principal.user_id, pixels.tobytes("png"), "image/png")
    assert profile.image
    assert avatar._clean_png(profile.image)[1:] == (256, 256)
    sidecar = next((source / "avatars").glob("*.json"))
    if os.name == "posix":
        assert stat.S_IMODE(sidecar.stat().st_mode) == 0o600
        assert stat.S_IMODE(sidecar.parent.stat().st_mode) == 0o700

    # Same stopped-service backup operation documented in docs/account-avatar-data.md.
    backup = tmp_path / "backup"
    backup.mkdir()
    shutil.copy2(path, backup / "users.json")
    shutil.copytree(source / "avatars", backup / "avatars")
    restored = AuthStore(str(backup / "users.json"))
    assert restored.resolve(token).user_id == principal.user_id
    assert restored.avatar_profile(principal.user_id) == profile
    assert avatar._clean_png(restored.avatar_profile(principal.user_id).image)[0] == profile.image


def test_avatar_key_collision_and_corrupted_duplicate_fail_closed(tmp_path, monkeypatch):
    from app.core import auth
    real = auth.secrets.token_hex
    # Reserve one ghost sidecar key from a previously deleted account.
    directory = tmp_path / "avatars"
    directory.mkdir()
    (directory / ("a" * 32 + ".json")).write_text("{}", encoding="utf-8")
    keys = iter(["a" * 32, "b" * 32, "b" * 32, "c" * 32, "d" * 32])
    monkeypatch.setattr(auth.secrets, "token_hex", lambda n: next(keys) if n == 16 else real(n))
    path = tmp_path / "users.json"
    store = AuthStore(str(path))
    one, _ = store.register("Collision one", PW)
    two, _ = store.register("Collision two", PW)
    assert store._users[one.user_id]["avatar_key"] == "b" * 32
    assert store._users[two.user_id]["avatar_key"] == "c" * 32
    store.set_avatar_image(one.user_id, png(), "image/png")
    monkeypatch.setattr(auth.secrets, "token_hex", real)
    # Simulated malformed data file: two accounts share the same sidecar key.
    rows = json.loads(path.read_text())
    rows[two.user_id]["avatar_key"] = rows[one.user_id]["avatar_key"]
    path.write_text(json.dumps(rows))
    bad = AuthStore(str(path))
    with pytest.raises(avatar.AvatarError):
        bad.avatar_profile(two.user_id)
    with pytest.raises(avatar.AvatarError):
        bad.avatar_profile(one.user_id)
    with pytest.raises(avatar.AvatarError):
        bad.set_avatar_preset(two.user_id, "star")


def test_web_avatar_rejects_changed_cookie_owner(client, enforced):
    a, b = enforced("Alice"), enforced("Bob")
    owner = client.get("/v1/auth/me", headers=a).json()["user_id"]
    before = client.get(PATH, headers=b).json()
    stale = {**b, "X-Fenver-Expected-Owner": owner}
    assert client.get(PATH, headers=stale).status_code == 409
    assert client.get(PATH + "/image", headers=stale).status_code == 409
    assert client.put(PATH, headers=stale, json={"preset_id": "moon"}).status_code == 409
    assert client.get(PATH, headers=b).json() == before
    current = {**a, "X-Fenver-Expected-Owner": owner}
    saved = client.put(PATH, headers=current, json={"preset_id": "moon"})
    assert saved.headers["X-Fenver-Avatar-Owner"] == owner
    assert saved.json() == client.get(PATH, headers=current).json()
