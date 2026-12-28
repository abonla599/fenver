"""Exercise the pre-tag entry point against the real updater and download routes."""
import hashlib
import io
import json
from pathlib import Path
import shutil

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app.core import apk_cache, release_signature, releases
from app.web import web_router
from tests.conftest import peer_client


@pytest.mark.skipif(not shutil.which("openssl"), reason="requires system OpenSSL")
@pytest.mark.parametrize("fault", [
    None, "static", "runtime", "signature", "legacy", "size", "fixed", "pinned",
    "wrong-target", "cached-hop", "truncated", "extra", "partial", "redirect", "offline", "bad-seed",
    "local-runtime",
])
def test_public_pre_tag_gate(tmp_path, monkeypatch, capsys, fault):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import pre_tag_gate as gate
    import public_apk as public
    import verify_release_apk as verify

    version = "0.46.0"
    tag = "v" + version
    data = b"PK" + b"a" * 150000
    sha = hashlib.sha256(data).hexdigest()
    seed = dict(version=version, apk_name=f"fenver-{version}.apk", sha256=sha,
                size=len(data), url=public.ORIGIN + public.FIXED)
    key = ec.generate_private_key(ec.SECP256R1())
    der = key.public_key().public_bytes(serialization.Encoding.DER,
                                        serialization.PublicFormat.SubjectPublicKeyInfo)
    monkeypatch.setattr(verify, "PUBLIC_KEY_HEX", der.hex())
    monkeypatch.setattr(release_signature, "PUBLIC_KEY_HEX", der.hex())
    seed["signature"] = key.sign(verify.canonical_for_manifest(seed), ec.ECDSA(hashes.SHA256())).hex()
    if fault == "bad-seed":
        seed["size"] += 1
    manifest = tmp_path / "version.json"
    seed_path = tmp_path / "seed.json"
    seed_path.write_text(json.dumps(seed))
    manifest.write_text(json.dumps(dict(seed, changelog="different-release-copy")
                                   if fault == "local-runtime" else seed))
    monkeypatch.setenv("RELEASE_MANIFEST_PATH", str(manifest))
    monkeypatch.setenv("APK_CACHE_DIR", str(tmp_path / "apk"))
    monkeypatch.setattr(gate, "seed_manifest_path", lambda root: str(seed_path))
    monkeypatch.setattr(gate, "note_scope_value", lambda *args: ("installer", None))
    monkeypatch.setattr(gate, "release_note_exists", lambda *args: True)
    monkeypatch.setattr(gate, "fetch_build", lambda *args: (tag, ""))
    monkeypatch.setattr(gate, "check_leak_quarantine", lambda *args: (True, "ok", ""))
    monkeypatch.setattr(gate, "check_previous_version_survives", lambda *args: (True, "ok", ""))
    releases.reset_for_tests()
    web_router.reset_apk_gates_for_tests()
    apk_cache.reset_for_tests()
    assert apk_cache.store(version, data, sha)[0]
    client = peer_client(("127.0.0.1", 3333), base_url=public.ORIGIN)
    seen = []

    class Origin:
        def open(self, request, timeout):
            assert request.full_url.startswith(public.ORIGIN + "/")
            path = request.selector
            seen.append(path)
            status = 200
            if path == "/site/version.json":
                if fault == "offline":
                    raise TimeoutError
                body = json.dumps(dict(seed, version="0.45.0") if fault == "static" else seed).encode()
            elif path == public.WEBSITE:
                response = client.get(path, follow_redirects=False)
                result = io.BytesIO(response.content)
                result.status = response.status_code
                result.headers = response.headers
                if fault == "wrong-target":
                    result.headers["Location"] = "https://example.invalid/wrong.apk"
                if fault == "cached-hop":
                    result.headers["Cache-Control"] = "public, max-age=60"
                return result
            elif path == "/v1/update/info":
                info = client.get(path).json()
                if fault == "runtime":
                    info["tag_name"] = "v0.45.0"
                if fault == "signature":
                    info["apk_signature"] = ""
                if fault == "legacy":
                    info["assets"][1]["browser_download_url"] = "https://example.invalid/a.apk"
                if fault == "size":
                    info["assets"][0]["size"] -= 1
                body = json.dumps(info).encode()
            else:
                response = client.get(path, follow_redirects=False)
                status, body = response.status_code, response.content
                if fault == ("fixed" if path == public.FIXED else "pinned"):
                    body = body[:-1] + b"X"
                if fault == "truncated":
                    body = body[:-1]
                if fault == "extra":
                    body += b"X"
                if fault in ("partial", "redirect"):
                    status = 206 if fault == "partial" else 302
            result = io.BytesIO(body)
            result.headers = {"Content-Length": str(len(body))}
            result.status = status
            return result

    monkeypatch.setattr(public.urllib.request, "build_opener", lambda *args: Origin())
    try:
        code = gate.main(["--expect", tag, "--no-versionname-check", "--allow-unreachable"])
        output = capsys.readouterr().out
        if fault:
            assert code != 0 and "verdict=BLOCK reason=public-apk" in output, output
            if fault == "local-runtime":
                assert "local runtime differs from signed seed" in output and not seen
        else:
            assert code == 0 and "public-apk=ok" in output, output
            assert seen == ["/site/version.json", "/v1/update/info", public.WEBSITE, public.FIXED,
                            f"/site/apk/{version}/{sha}.apk"]
    finally:
        releases.reset_for_tests()
        web_router.reset_apk_gates_for_tests()
        apk_cache.reset_for_tests()
