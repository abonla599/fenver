"""Account avatar policy/storage payloads. No public image URL or user-controlled path.

Only a capped raster is decoded; original metadata and original bytes are never stored.
The existing PyMuPDF (fitz) dependency performs the actual image decode/re-encode.
"""
import base64
import hashlib
import json
import os
import re
import secrets
import struct
import threading
import zlib
from dataclasses import dataclass

# The first catalog's order and IDs are permanent, including deterministic legacy fallback.
INITIAL_PRESET_IDS = ("sprout", "moon", "cloud", "mountain", "sun", "star", "whale", "rabbit")
PRESET_IDS = INITIAL_PRESET_IDS
MAX_INPUT = 512 * 1024
MAX_DIMENSION = 512
# Worst case 512² RGBA PNG + PNG overhead; independently cap the normalized bytes.
MAX_STORED = 1100 * 1024
MAX_PROFILE_JSON = ((MAX_STORED + 2) // 3) * 4 + 1024
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
KEY_RE = re.compile(r"[0-9a-f]{32}\Z")
REV_RE = re.compile(r"r-[0-9a-f]{32}\Z")
_decode_slots = threading.BoundedSemaphore(2)


class AvatarError(ValueError):
    pass


class AvatarBusy(AvatarError):
    pass


class AvatarUnavailable(AvatarError):
    pass


@dataclass(frozen=True)
class AvatarProfile:
    preset_id: str
    revision: str
    image: bytes | None = None
    editable: bool = True

    def public(self) -> dict:
        return {"preset_id": self.preset_id, "custom": self.image is not None,
                "revision": self.revision, "editable": self.editable}

    def stored(self) -> dict:
        return {"preset_id": self.preset_id, "revision": self.revision,
                "image": base64.b64encode(self.image).decode("ascii") if self.image else None}


def random_preset() -> str:
    return secrets.choice(PRESET_IDS)


def legacy_preset(user_id: str) -> str:
    index = int.from_bytes(hashlib.sha256(user_id.encode("utf-8")).digest()[:8], "big")
    return INITIAL_PRESET_IDS[index % len(INITIAL_PRESET_IDS)]


def require_preset(preset_id) -> str:
    if not isinstance(preset_id, str) or preset_id not in PRESET_IDS:
        raise AvatarError("不支持的头像样式")
    return preset_id


def default_profile(user_id: str, preset_id=None, *, editable=True) -> AvatarProfile:
    chosen = preset_id if isinstance(preset_id, str) and preset_id in PRESET_IDS else legacy_preset(user_id)
    return AvatarProfile(chosen, "p-" + chosen, editable=editable)


def changed_profile(preset_id: str, image: bytes | None = None) -> AvatarProfile:
    return AvatarProfile(require_preset(preset_id), "r-" + secrets.token_hex(16), image)


def valid_key(value) -> bool:
    return isinstance(value, str) and KEY_RE.fullmatch(value) is not None


def ensure_private_directory(directory: str) -> None:
    if os.path.islink(directory) or getattr(os.path, "isjunction", lambda _: False)(directory):
        raise AvatarError("头像记录目录无效")
    os.makedirs(directory, mode=0o700, exist_ok=True)
    if os.name == "posix":
        # Atomic file writer pins files to 0600. Names are also private.
        os.chmod(directory, 0o700)


def load_profile(path: str) -> AvatarProfile | None:
    if (os.path.islink(path) or os.path.islink(os.path.dirname(path)) or
            getattr(os.path, "isjunction", lambda _: False)(os.path.dirname(path))):
        raise AvatarError("头像记录无效")
    try:
        with open(path, "rb") as file:
            raw = file.read(MAX_PROFILE_JSON + 1)
    except FileNotFoundError:
        return None
    if len(raw) > MAX_PROFILE_JSON:
        raise AvatarError("头像记录无效")
    try:
        data = json.loads(raw)
        preset = require_preset(data["preset_id"])
        revision = data["revision"]
        if not isinstance(revision, str) or not REV_RE.fullmatch(revision):
            raise ValueError()
        encoded = data["image"]
        if encoded is not None:
            if not isinstance(encoded, str):
                raise ValueError()
            image = base64.b64decode(encoded, validate=True)
            if not image.startswith(PNG_MAGIC) or len(image) > MAX_STORED:
                raise ValueError()
            canonical, _, _ = _clean_png(image)
            if canonical != image:
                raise ValueError()
        else:
            image = None
        return AvatarProfile(preset, revision, image)
    except (ValueError, TypeError, KeyError, UnicodeError):
        raise AvatarError("头像记录无效") from None


def _dimensions(width, height):
    if not 1 <= width <= MAX_DIMENSION or not 1 <= height <= MAX_DIMENSION:
        raise AvatarError("头像宽高最多 512 像素")


def _png_chunk(kind, payload):
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload))


def _clean_png(blob: bytes) -> tuple[bytes, int, int]:
    if not blob.startswith(PNG_MAGIC):
        raise AvatarError("头像图片格式不正确")
    pos = len(PNG_MAGIC)
    cleaned = bytearray(PNG_MAGIC)
    idat = bytearray()
    width = height = color = channels = 0
    have_ihdr = have_iend = have_transparency = have_idat = ended_idat = False
    while pos + 12 <= len(blob):
        length = int.from_bytes(blob[pos:pos + 4], "big")
        kind = blob[pos + 4:pos + 8]
        if length > len(blob) - pos - 12:
            raise AvatarError("头像图片格式不正确")
        payload = blob[pos + 8:pos + 8 + length]
        crc = int.from_bytes(blob[pos + 8 + length:pos + 12 + length], "big")
        if crc != zlib.crc32(kind + payload):
            raise AvatarError("头像图片格式不正确")
        pos += 12 + length
        if not have_ihdr:
            if kind != b"IHDR" or length != 13:
                raise AvatarError("头像图片格式不正确")
            width, height, depth, color, compression, filtering, interlace = struct.unpack(">IIBBBBB", payload)
            _dimensions(width, height)
            channels = {0: 1, 2: 3, 4: 2, 6: 4}.get(color, 0)
            # Client avatar conversion yields ordinary non-interlaced 8-bit rasters.
            if not channels or depth != 8 or compression or filtering or interlace:
                raise AvatarError("请将头像转换为普通 PNG")
            have_ihdr = True
            cleaned.extend(_png_chunk(kind, payload))
            continue
        if kind != b"IDAT" and have_idat:
            ended_idat = True
        if kind == b"tRNS":
            if have_transparency or have_idat or color in (4, 6):
                raise AvatarError("头像图片格式不正确")
            if (color == 0 and length != 2) or (color == 2 and length != 6):
                raise AvatarError("头像图片格式不正确")
            if any(payload[i] != 0 for i in range(0, length, 2)):       # 8-bit samples
                raise AvatarError("头像图片格式不正确")
            have_transparency = True
        elif kind == b"IDAT":
            if ended_idat:
                raise AvatarError("头像图片格式不正确")
            have_idat = True
            idat.extend(payload)
            continue
        elif kind == b"IEND":
            if length or not idat or pos != len(blob):
                raise AvatarError("头像图片格式不正确")
            have_iend = True
            break
        else:
            # Only ordinary 8-bit gray/RGB/RGBA input; no palette/animation.
            # Unknown critical chunks fail; discard all ancillary metadata
            # (EXIF/text/ICC etc.) before native decoder sees them.
            if (kind in (b"acTL", b"fcTL", b"fdAT") or not
                    all(65 <= c <= 90 or 97 <= c <= 122 for c in kind) or
                    not kind[:1].islower()):
                raise AvatarError("头像图片格式不正确")
            continue
        cleaned.extend(_png_chunk(kind, payload))
    if not have_iend:
        raise AvatarError("头像图片格式不正确")
    row_size = 1 + width * channels
    expected = row_size * height
    try:
        engine = zlib.decompressobj()
        raw = engine.decompress(idat, expected + 1)
        if len(raw) != expected or not engine.eof or engine.unused_data or engine.unconsumed_tail:
            raise AvatarError("头像图片格式不正确")
        if any(raw[i] > 4 for i in range(0, expected, row_size)):
            raise AvatarError("头像图片格式不正确")
    except zlib.error:
        raise AvatarError("头像图片格式不正确") from None
    cleaned.extend(_png_chunk(b"IDAT", bytes(idat)))
    cleaned.extend(_png_chunk(b"IEND", b""))
    return bytes(cleaned), width, height


def normalize_image(blob: bytes, mime: str) -> bytes:
    if not blob or len(blob) > MAX_INPUT:
        raise AvatarError("头像图片最多 512 KiB")
    if mime != "image/png":
        raise AvatarError("请将头像转换为普通 PNG")
    cleaned, width, height = _clean_png(blob)
    if not _decode_slots.acquire(blocking=False):
        raise AvatarBusy("头像处理繁忙，请稍后再试")
    try:
        # The already pinned/frozen PyMuPDF decoder sees only bounded raster payload,
        # never original EXIF/ICC/text, download URLs, filenames, or PDF input.
        import fitz
        pix = fitz.Pixmap(cleaned)
        if pix.width != width or pix.height != height or not 1 <= pix.n <= 4:
            raise AvatarError("头像图片格式不正确")
        encoded = pix.tobytes("png")
        if len(encoded) > MAX_STORED:
            raise AvatarError("头像图片过大")
        canonical, out_width, out_height = _clean_png(encoded)
        if (out_width, out_height) != (width, height) or len(canonical) > MAX_STORED:
            raise AvatarError("头像图片格式不正确")
        return canonical
    except AvatarError:
        raise
    except Exception:
        # Do not return native error strings or payload to caller/logs.
        raise AvatarError("头像图片无法读取") from None
    finally:
        _decode_slots.release()
