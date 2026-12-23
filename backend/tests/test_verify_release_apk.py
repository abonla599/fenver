"""Real OpenSSL checks with the tracked production public signature, and
test-only ephemeral keys to exercise byte comparison without any release key.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("verify_release_apk", ROOT / "tools/verify_release_apk.py")
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)

requires_openssl = pytest.mark.skipif(not shutil.which("openssl"), reason="tag gate uses system OpenSSL on Ubuntu")


@requires_openssl
def test_tracked_seed_uses_actual_trusted_key():
    seed = json.loads(gate.SEED.read_text(encoding="utf-8"))
    gate.verify_signature(seed)
    tampered = dict(seed, sha256="0" * 64)
    with pytest.raises(ValueError, match="signature verification failed"):
        gate.verify_signature(tampered)


@pytest.fixture
def synthetic_manifest(tmp_path, monkeypatch):
    # Explicit synthetic signing key; no private release key is accessed.
    private = ec.generate_private_key(ec.SECP256R1())
    public_der = private.public_key().public_bytes(serialization.Encoding.DER,
                                                    serialization.PublicFormat.SubjectPublicKeyInfo)
    monkeypatch.setattr(gate, "PUBLIC_KEY_HEX", public_der.hex())
    apk = tmp_path / "fenver-0.41.0.apk"
    blob = b"synthetic artifact bytes only; not an APK"
    apk.write_bytes(blob)
    manifest = {
        "version": "0.41.0", "apk_name": apk.name,
        "sha256": hashlib.sha256(blob).hexdigest(), "size": len(blob),
    }
    signature = private.sign(gate.canonical_for_manifest(manifest), ec.ECDSA(hashes.SHA256()))
    manifest["signature"] = signature.hex()
    return apk, manifest


@requires_openssl
def test_real_signature_and_exact_synthetic_bytes_pass(synthetic_manifest):
    apk, manifest = synthetic_manifest
    assert gate.verify_release_apk("v0.41.0", apk, manifest) == (manifest["size"], manifest["sha256"])


@requires_openssl
@pytest.mark.parametrize("case,error", [
    ("version", "version does not match"),
    ("tag", "invalid release tag"),
    ("filename", "filename does not match"),
    ("missing_signature", "signature missing"),
    ("invalid_signature", "signature verification failed"),
    ("size", "byte size differs"),
    ("digest", "SHA256 differs"),
    ("wrong_file", "filename does not match"),
    ("invalid_size", "size must be"),
    ("invalid_sha", "SHA256 is invalid"),
])
def test_fail_closed(synthetic_manifest, case, error):
    apk, manifest = synthetic_manifest
    tag = "v0.41.0"
    if case == "version":
        manifest["version"] = "0.42.0"
    elif case == "tag":
        tag = "release-prep/v0410-stability"
    elif case == "filename":
        manifest["apk_name"] = "different.apk"
    elif case == "missing_signature":
        del manifest["signature"]
    elif case == "invalid_signature":
        manifest["signature"] = "00" * 70
    elif case == "size":
        apk.write_bytes(apk.read_bytes() + b"!")
    elif case == "digest":
        original = apk.read_bytes()
        apk.write_bytes(b"!" + original[1:])
    elif case == "wrong_file":
        apk = apk.with_name("other.apk")
    elif case == "invalid_size":
        manifest["size"] = True
    elif case == "invalid_sha":
        manifest["sha256"] = "x" * 64
    with pytest.raises(ValueError, match=error):
        gate.verify_release_apk(tag, apk, manifest)
