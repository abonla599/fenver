"""Prepare a source-only public CA overlay for a disposable AOSP API 34 image.

This does not build/boot an image, install a certificate, modify a checkout,
access a device, or change the Fenver APK's TLS policy. Only the generated
public fixture CA is copied into an independently checked source patch. A
future reviewed AOSP build and actual app-process TLS acceptance remain
mandatory. Never apply this overlay to an image for real-world use.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import ssl
import stat
import subprocess
import tempfile
import time

# Public, independently fetched AOSP tag and immutable project commit.
SOURCE_TAG = "android-14.0.0_r1"
SOURCE_HEAD = "7695851d1ae0c100e50f382d3235c4c38255874b"
SOURCE_HTTP = "https://android.googlesource.com/platform/external/conscrypt"
APEX_BP = "apex/Android.bp"
CERT_BP = "apex/ca-certificates/Android.bp"
CERT_DIR = "apex/ca-certificates/files"
SOURCE_DIGESTS = {
    APEX_BP: "b954269e5e07a6912e12106097effc0d181f11c92c0f3eed45c56b42ae6f9831",
    CERT_BP: "89a3b3d8df627bc4e66551a0065ac2a21b5e1bcb322f25b30c04387dcdb5a3dd",
}
ANCHOR = ('    prebuilts: [\n'
          '        "com.android.conscrypt.ld.config.txt",\n'
          '        "target-cacert-apex-01419da9.0",\n')
ATTESTATION = "fenver_api34_disposable_source_only"
MAX_PEM = 8192
MIN_REMAINING = 3600


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def private_command(args, cwd, *, data=None):
    """A local command, fixed arguments, no network and no inherited config."""
    result = subprocess.run(args, cwd=cwd, env={
        "PATH": os.defpath, "LC_ALL": "C", "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull, "GIT_OPTIONAL_LOCKS": "0",
    }, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60, check=False)
    require(result.returncode == 0, "local source or certificate validation failed")
    return result.stdout


def git(root, *args, data=None):
    return private_command(["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null",
                            "-C", str(root), *args], root, data=data)


def openssl(root, *args):
    return private_command(["openssl", *args], root)


def real_path(path, *, directory):
    p = Path(path).absolute()
    require(p.resolve() == p, "symlink or noncanonical local path refused")
    meta = p.lstat()
    require(stat.S_ISDIR(meta.st_mode) if directory else stat.S_ISREG(meta.st_mode),
            "expected a real local directory or regular public file")
    return p


def source_inputs(root):
    root = real_path(root, directory=True)
    require(git(root, "rev-parse", "--show-toplevel").decode().strip() == str(root),
            "use the standalone exact Conscrypt source checkout")
    require(git(root, "rev-parse", "HEAD").decode().strip() == SOURCE_HEAD,
            "unsupported Conscrypt source revision")
    require(git(root, "status", "--porcelain=v1", "--untracked-files=all") == b"",
            "Conscrypt source checkout is not clean")
    contents = {}
    for name, expected in SOURCE_DIGESTS.items():
        path = real_path(root / name, directory=False)
        data = path.read_bytes()
        require(digest(data) == expected, "unexpected Conscrypt source file")
        contents[name] = data
    real_path(root / CERT_DIR, directory=True)
    require(b'ca_certificates_apex {' in contents[CERT_BP]
            and b'src_dir: "files",' in contents[CERT_BP]
            and b'module_name_prefix: "target-cacert-apex-",' in contents[CERT_BP],
            "unexpected source certificate module shape")
    return root, contents


def fixture_public_ca(cert):
    cert = real_path(cert, directory=False)
    require(cert.name == "ca.pem" and 0 < cert.stat().st_size <= MAX_PEM,
            "only the prepared fixture public ca.pem is accepted")
    with cert.open("rb") as stream:
        raw = stream.read(MAX_PEM + 1)
    require(0 < len(raw) <= MAX_PEM and re.fullmatch(
        rb"-----BEGIN CERTIFICATE-----\n[A-Za-z0-9+/=\n]+\n-----END CERTIFICATE-----\n", raw),
        "expected a single canonical public PEM certificate")
    # Parse only this public file, in private throwaway host storage. Never
    # receive/copy the fixture directory, leaf key or other files.
    with tempfile.TemporaryDirectory(prefix="fenver-public-ca-only-") as dirname:
        tmp = Path(dirname)
        (tmp / "ca.pem").write_bytes(raw)
        require(openssl(tmp, "x509", "-in", "ca.pem", "-outform", "PEM") == raw,
                "noncanonical public certificate")
        detail = openssl(tmp, "x509", "-in", "ca.pem", "-noout", "-subject", "-issuer",
                         "-nameopt", "RFC2253", "-startdate", "-enddate", "-subject_hash_old",
                         "-ext", "basicConstraints,keyUsage").decode("ascii").splitlines()
        require(len(detail) == 9
                and re.fullmatch(r"subject=CN=Fenver disposable CA [0-9a-f]{16}", detail[0])
                and detail[1] == "issuer=" + detail[0].removeprefix("subject=")
                and detail[2].startswith("notBefore=") and detail[3].startswith("notAfter=")
                and re.fullmatch(r"[0-9a-f]{8}", detail[4])
                and detail[5:] == ["X509v3 Basic Constraints: critical", "    CA:TRUE, pathlen:0",
                                   "X509v3 Key Usage: critical", "    Certificate Sign, CRL Sign"],
                "not the short-lived self-issued synthetic fixture root profile")
        start = ssl.cert_time_to_seconds(detail[2].removeprefix("notBefore="))
        end = ssl.cert_time_to_seconds(detail[3].removeprefix("notAfter="))
        now = time.time()
        require(end - start == 86400 and start <= now and end - now >= MIN_REMAINING,
                "fixture root expired, not yet valid, not one day, or too little remaining life")
        openssl(tmp, "verify", "-CAfile", "ca.pem", "-no-CApath", "-no-CAstore",
                "-check_ss_sig", "ca.pem")
        der = openssl(tmp, "x509", "-in", "ca.pem", "-outform", "DER")
    return raw, detail[4] + ".0", {
        "ca_pem_sha256": digest(raw), "ca_der_sha256": digest(der),
        "expires_utc": datetime.fromtimestamp(end, timezone.utc).isoformat(),
    }


def source_patch(root, cert, output):
    root, contents = source_inputs(root)
    # Output must be a new local path outside the immutable source checkout.
    output = Path(output).absolute()
    require(output.resolve() == output and not os.path.lexists(output)
            and output != root and root not in output.parents,
            "fresh output outside source checkout required")
    real_path(output.parent, directory=True)
    raw, filename, ca = fixture_public_ca(cert)
    dest = CERT_DIR + "/" + filename
    prefix = filename.split(".")[0]
    require(not any(p.name.split(".")[0] == prefix for p in (root / CERT_DIR).iterdir()),
            "CA subject hash collision; generate a fresh fixture root instead")
    before = contents[APEX_BP].decode("utf-8")
    require(before.count(ANCHOR) == 1 and before.count('name: "com.android.conscrypt",') == 1,
            "unexpected Conscrypt APEX module configuration")
    module = f'target-cacert-apex-{filename}'
    require(module not in before, "CA module already present")
    after = before.replace(ANCHOR, ANCHOR + f'        "{module}",\n', 1)
    # Patch only two files: existing APEX prebuilt list plus one public PEM.
    # Do not mutate source, install any CA, or edit APK trust settings.
    diff = f"diff --git a/{APEX_BP} b/{APEX_BP}\n"
    diff += "".join(difflib.unified_diff(before.splitlines(keepends=True),
                  after.splitlines(keepends=True), f"a/{APEX_BP}", f"b/{APEX_BP}"))
    diff += f"diff --git a/{dest} b/{dest}\nnew file mode 100644\n"
    diff += "".join(difflib.unified_diff([], raw.decode("ascii").splitlines(keepends=True),
                  "/dev/null", f"b/{dest}"))
    patch = diff.encode("utf-8")
    git(root, "apply", "--check", "-", data=patch)
    require(git(root, "status", "--porcelain=v1", "--untracked-files=all") == b"",
            "source changed during preparation")
    manifest = {
        "scope": ATTESTATION, "source_url": SOURCE_HTTP, "source_tag": SOURCE_TAG,
        "source_commit": SOURCE_HEAD, "source_input_sha256": SOURCE_DIGESTS,
        "source_patch_sha256": digest(patch), "patched_apex_bp_sha256": digest(after.encode("utf-8")),
        "public_ca_source_path": dest,
        "expected_runtime_ca_path": "/apex/com.android.conscrypt/cacerts/" + filename,
        **ca,
        "state": "SOURCE_PATCH_CHECKED_ONLY_NOT_BUILT_OR_BOOTED",
    }
    output.mkdir(mode=0o700)
    # Exclusive files in a private, new directory. A write failure must not
    # leave a plausible complete overlay or touch an existing user path.
    created = []
    try:
        for name, data in (("public-ca-source.patch", patch),
                           ("source-evidence.json", (json.dumps(manifest, indent=2) + "\n").encode())):
            path = output / name
            with path.open("xb") as stream:
                created.append(path)
                stream.write(data)
    except OSError:
        for path in reversed(created):
            path.unlink()
        output.rmdir()
        raise
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--conscrypt-source", required=True, type=Path)
    parser.add_argument("--public-ca", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--attest-disposable-source", required=True, choices=[ATTESTATION])
    args = parser.parse_args(argv)
    try:
        manifest = source_patch(args.conscrypt_source, args.public_ca, args.output)
    except (OSError, ValueError, subprocess.SubprocessError):
        # The errors never need raw command stdout or private path details.
        parser.exit(1, "BLOCKED source-only CA preparation; no image or device changed.\n")
    print("SOURCE_PATCH_CHECKED_ONLY", manifest["source_patch_sha256"])
    print("Actual build, boot, runtime CA and staging TLS/chat remain unverified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
