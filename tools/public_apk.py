"""Read-only production acceptance of the signed APK, before tag and publication."""
import hashlib
import json
import re
import urllib.request
from http.client import HTTPException

from verify_release_apk import verify_signature

ORIGIN = "https://ai.fenever.xyz"
FIXED = "/site/android.apk"
WEBSITE = "/site/download/android.apk"


def required(tag):
    return tuple(map(int, tag.removeprefix("v").split("."))) >= (0, 46, 0)


class _Direct(urllib.request.HTTPRedirectHandler):
    def http_error_307(self, req, fp, code, msg, headers):
        # Inspect the website hop without ever requesting an untrusted Location.
        return fp


    def redirect_request(self, *args, **kwargs):
        return None


def _read(opener, path, limit, timeout, *, apk=False):
    request = urllib.request.Request(ORIGIN + path, headers={"Accept-Encoding": "identity"})
    try:
        with opener.open(request, timeout=timeout) as response:
            if response.status != 200 or "Content-Range" in response.headers:
                raise ValueError(f"{path}: expected a complete HTTP 200")
            length = response.headers.get("Content-Length")
            digest = hashlib.sha256()
            total = 0
            data = bytearray()
            while chunk := response.read(128 * 1024):
                total += len(chunk)
                if total > limit:
                    raise ValueError(f"{path}: oversized response")
                if apk:
                    digest.update(chunk)
                else:
                    data.extend(chunk)
            if length is not None and str(total) != length:
                raise ValueError(f"{path}: inconsistent Content-Length")
            if apk:
                if total != limit:
                    raise ValueError(f"{path}: wrong byte count")
                return digest.hexdigest()
            obj = json.loads(data)
            if not isinstance(obj, dict):
                raise ValueError(f"{path}: expected JSON object")
            return obj
    except (HTTPException, OSError) as exc:
        raise ValueError(f"{path}: {type(exc).__name__}") from exc


def verify_public_distribution(tag, seed, timeout=30):
    """Only trust the checked-out signed identity. Never follow a URL from JSON."""
    version = tag[1:]
    name = f"fenver-{version}.apk"
    size, sha = seed.get("size"), seed.get("sha256")
    if (not re.fullmatch(r"v[0-9]+[.][0-9]+[.][0-9]+", tag)
            or seed.get("version") != version or seed.get("apk_name") != name
            or seed.get("url") != ORIGIN + FIXED or type(size) is not int
            or not 0 < size <= 16 * 1024 * 1024
            or not isinstance(sha, str) or not re.fullmatch("[0-9a-f]{64}", sha)):
        raise ValueError("invalid signed seed identity")
    verify_signature(seed)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _Direct())
    static = _read(opener, "/site/version.json", 65536, timeout)
    if static != seed or type(static.get("size")) is not int:
        raise ValueError("/site/version.json differs from signed seed")
    info = _read(opener, "/v1/update/info", 65536, timeout)
    if (info.get("tag_name") != tag or info.get("apk_sha256") != sha
            or info.get("apk_signature") != seed["signature"]
            or info.get("draft") or info.get("prerelease")):
        raise ValueError("/v1/update/info differs from signed seed")
    assets = info.get("assets")
    names = {name, f"ai-assistant-native-{version}.apk"}
    if not isinstance(assets, list) or len(assets) != len(names):
        raise ValueError("/v1/update/info missing current or legacy APK")
    for asset in assets:
        if (not isinstance(asset, dict) or asset.get("name") not in names
                or type(asset.get("size")) is not int or asset["size"] != size
                or asset.get("browser_download_url") != ORIGIN + FIXED):
            raise ValueError("/v1/update/info invalid APK asset")
        names.remove(asset["name"])
    pinned = f"/site/apk/{version}/{sha}.apk"
    try:
        with opener.open(urllib.request.Request(ORIGIN + WEBSITE), timeout=timeout) as hop:
            directives = {d.strip().lower() for d in hop.headers.get("Cache-Control", "").split(",")}
            if (hop.status != 307 or hop.headers.get("Location") != pinned
                    or "no-store" not in directives):
                raise ValueError(f"{WEBSITE}: expected uncached redirect to signed APK")
    except (HTTPException, OSError) as exc:
        raise ValueError(f"{WEBSITE}: {type(exc).__name__}") from exc
    for path in (FIXED, pinned):
        if _read(opener, path, size, timeout, apk=True) != sha:
            raise ValueError(f"{path}: wrong SHA256")
