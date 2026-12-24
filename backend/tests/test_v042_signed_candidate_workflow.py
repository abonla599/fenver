"""Branch-only candidate artifact checks; synthetic SDK output, no credentials."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]
GUARD = "github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/release-prep/v0420-voice-parity-candidate'"
VERIFY = "Verify and stage v0.42.0 signed candidate"
UPLOAD = "Upload v0.42.0 signed candidate (not a Release)"
GUARD79 = "github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/release-prep/v0420-final-code79-candidate'"
VERIFY79 = "Verify and stage v0.42.0 code79 signed candidate"
UPLOAD79 = "Upload v0.42.0 code79 signed candidate (not a Release)"
GUARD80 = "github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/release-prep/v0420-final-code80-candidate'"
VERIFY80 = "Verify and stage v0.42.0 code80 signed candidate"
UPLOAD80 = "Upload v0.42.0 code80 signed candidate (not a Release)"
GUARD81 = "github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/release-prep/v0420-final-code81-candidate'"
VERIFY81 = "Verify and stage v0.42.0 code81 signed candidate"
UPLOAD81 = "Upload v0.42.0 code81 signed candidate (not a Release)"
GUARD82 = "github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/release-prep/v0420-final-code82-candidate'"
VERIFY82 = "Verify and stage v0.42.0 code82 signed candidate"
UPLOAD82 = "Upload v0.42.0 code82 signed candidate (not a Release)"
SIGNATURE = "3431c4a92473abc8d753d1a1fa0536f47cb9063220a98bc0655011ecaa067002"
BADGING = "package: name='xyz.fenever.assistant.native' versionCode='78' versionName='0.42.0' platformBuildVersionName='14'"
CERT = ("Verified using v2 scheme (APK Signature Scheme v2): true\n"
        "Number of signers: 1\nSigner #1 certificate SHA-256 digest: " + SIGNATURE)


V2_CERT = CERT.replace("Signer #1 certificate", "V2 Signer: certificate")


def _steps():
    return {step["name"]: step for step in yaml.safe_load(
        (ROOT / ".github/workflows/release-apk.yml").read_text(encoding="utf-8")
    )["jobs"]["release"]["steps"] if "name" in step}


@pytest.mark.parametrize("verify,upload,guard,code", [
    (VERIFY, UPLOAD, GUARD, 78),
    (VERIFY79, UPLOAD79, GUARD79, 79),
    (VERIFY80, UPLOAD80, GUARD80, 80),
    (VERIFY81, UPLOAD81, GUARD81, 81),
    (VERIFY82, UPLOAD82, GUARD82, 82),
])
def test_candidate_artifact_is_branch_only_and_publication_remains_tag_only(verify, upload, guard, code):
    steps = _steps()
    assert steps[verify]["if"] == steps[upload]["if"] == guard
    assert steps["Stage APK with a friend-friendly filename"]["if"] == "startsWith(github.ref, 'refs/tags/')"
    assert steps["Publish GitHub Release"]["if"] == "startsWith(github.ref, 'refs/tags/')"
    names = list(steps)
    assert names.index("Assemble release APK") < names.index(verify)
    assert names.index("Show which key signed this APK") < names.index(verify)
    assert names.index(verify) < names.index(upload)
    assert steps[upload]["uses"].startswith("actions/upload-artifact@")
    assert steps[upload]["with"] == {
        "name": f"fenver-0.42.0-code{code}-signed-candidate",
        "path": "candidate-output/fenver-0.42.0.apk\ncandidate-output/fenver-0.42.0.apk.sha256\n",
        "retention-days": 3,
        "if-no-files-found": "error",
    }


@pytest.mark.skipif(os.name != "posix" or not shutil.which("bash"),
                    reason="synthetic SDK shell probe runs on the Ubuntu build host")
@pytest.mark.parametrize("verify,code", [(VERIFY, 78), (VERIFY79, 79), (VERIFY80, 80), (VERIFY81, 81), (VERIFY82, 82)])
@pytest.mark.parametrize("badging,cert,tool_rc,ok", [
    # Labels captured from SDK 34 and the newer hosted runner, respectively.
    (BADGING, CERT, "0", True),
    (BADGING, V2_CERT, "0", True),
    (BADGING, V2_CERT.replace(SIGNATURE, "0" * 64), "0", False),
    (BADGING, V2_CERT.replace("V2 Signer", "V3 Signer"), "0", False),
    (BADGING, V2_CERT + "\n" + V2_CERT.splitlines()[-1], "0", False),
    (BADGING, V2_CERT + "\n" + CERT.splitlines()[-1].replace(SIGNATURE, "0" * 64), "0", False),
    (BADGING, CERT + "\n" + V2_CERT.splitlines()[-1], "0", False),
    (BADGING, V2_CERT.replace("Number of signers: 1", "Number of signers: 2"), "0", False),
    (BADGING, V2_CERT.replace("v2): true", "v2): false"), "0", False),
    (BADGING.replace("versionCode='78'", "versionCode='77'"), CERT, "0", False),
    (BADGING.replace("versionCode='78'", "versionCode='76'"), CERT, "0", False),
    (BADGING.replace("0.42.0", "0.41.0"), CERT, "0", False),
    (BADGING.replace(".native", ".native.preview"), CERT, "0", False),
    (BADGING + "\napplication-debuggable", CERT, "0", False),
    (BADGING, CERT.replace(SIGNATURE, "0" * 64), "0", False),
    (BADGING, CERT.replace("v2): true", "v2): false"), "0", False),
    (BADGING, CERT.replace("Number of signers: 1", "Number of signers: 2"), "0", False),
    (BADGING, CERT, "1", False),
])
def test_candidate_gate_rejects_wrong_metadata_and_signing(tmp_path, badging, cert, tool_rc, ok, verify, code):
    _exercise_gate(tmp_path, badging.replace("versionCode='78'", f"versionCode='{code}'"), cert, tool_rc, ok, verify)


@pytest.mark.skipif(os.name != "posix" or not shutil.which("bash"),
                    reason="synthetic SDK shell probe runs on the Ubuntu build host")
@pytest.mark.parametrize("badging,cert", [
    (BADGING, CERT),  # Old code78 is not the new candidate.
    (BADGING.replace("versionCode='78'", "versionCode='79'") + "\n" + BADGING, CERT),
    (BADGING.replace("versionCode='78'", "versionCode='79'"), CERT + "\nNumber of signers: 2"),
    (BADGING.replace("versionCode='78'", "versionCode='79'"), CERT + "\nVerified using v2 scheme (APK Signature Scheme v2): false"),
    (BADGING.replace("versionCode='78'", "versionCode='79'"), CERT + "\nNumber of signers: 1"),
    (BADGING.replace("versionCode='78'", "versionCode='79'"), CERT + "\nVerified using v2 scheme (APK Signature Scheme v2): true"),
])
def test_code79_gate_rejects_old_version_or_ambiguous_metadata(tmp_path, badging, cert):
    _exercise_gate(tmp_path, badging, cert, "0", False, VERIFY79)


@pytest.mark.skipif(os.name != "posix" or not shutil.which("bash"),
                    reason="synthetic SDK shell probe runs on the Ubuntu build host")
@pytest.mark.parametrize("badging,cert", [
    (BADGING, CERT),  # Old code78 is not the new candidate.
    (BADGING.replace("versionCode='78'", "versionCode='79'"), CERT),
    (BADGING.replace("versionCode='78'", "versionCode='80'") + "\n" + BADGING, CERT),
    (BADGING.replace("versionCode='78'", "versionCode='80'"), CERT + "\nNumber of signers: 2"),
    (BADGING.replace("versionCode='78'", "versionCode='80'"), CERT + "\nVerified using v2 scheme (APK Signature Scheme v2): false"),
    (BADGING.replace("versionCode='78'", "versionCode='80'"), CERT + "\nNumber of signers: 1"),
    (BADGING.replace("versionCode='78'", "versionCode='80'"), CERT + "\nVerified using v2 scheme (APK Signature Scheme v2): true"),
])
def test_code80_gate_rejects_old_version_or_ambiguous_metadata(tmp_path, badging, cert):
    _exercise_gate(tmp_path, badging, cert, "0", False, VERIFY80)


@pytest.mark.skipif(os.name != "posix" or not shutil.which("bash"),
                    reason="synthetic SDK shell probe runs on the Ubuntu build host")
@pytest.mark.parametrize("badging,cert", [
    (BADGING, CERT),  # Old code78 is not the new candidate.
    (BADGING.replace("versionCode='78'", "versionCode='79'"), CERT),
    (BADGING.replace("versionCode='78'", "versionCode='80'"), CERT),
    (BADGING.replace("versionCode='78'", "versionCode='81'") + "\n" + BADGING, CERT),
    (BADGING.replace("versionCode='78'", "versionCode='81'"), CERT + "\nNumber of signers: 2"),
    (BADGING.replace("versionCode='78'", "versionCode='81'"), CERT + "\nVerified using v2 scheme (APK Signature Scheme v2): false"),
    (BADGING.replace("versionCode='78'", "versionCode='81'"), CERT + "\nNumber of signers: 1"),
    (BADGING.replace("versionCode='78'", "versionCode='81'"), CERT + "\nVerified using v2 scheme (APK Signature Scheme v2): true"),
])
def test_code81_gate_rejects_old_version_or_ambiguous_metadata(tmp_path, badging, cert):
    _exercise_gate(tmp_path, badging, cert, "0", False, VERIFY81)


@pytest.mark.skipif(os.name != "posix" or not shutil.which("bash"),
                    reason="synthetic SDK shell probe runs on the Ubuntu build host")
@pytest.mark.parametrize("badging,cert", [
    (BADGING, CERT),  # Old code78 is not the new candidate.
    (BADGING.replace("versionCode='78'", "versionCode='79'"), CERT),
    (BADGING.replace("versionCode='78'", "versionCode='80'"), CERT),
    (BADGING.replace("versionCode='78'", "versionCode='81'"), CERT),
    (BADGING.replace("versionCode='78'", "versionCode='82'") + "\n" + BADGING, CERT),
    (BADGING.replace("versionCode='78'", "versionCode='82'"), CERT + "\nNumber of signers: 2"),
    (BADGING.replace("versionCode='78'", "versionCode='82'"), CERT + "\nVerified using v2 scheme (APK Signature Scheme v2): false"),
    (BADGING.replace("versionCode='78'", "versionCode='82'"), CERT + "\nNumber of signers: 1"),
    (BADGING.replace("versionCode='78'", "versionCode='82'"), CERT + "\nVerified using v2 scheme (APK Signature Scheme v2): true"),
])
def test_code82_gate_rejects_old_version_or_ambiguous_metadata(tmp_path, badging, cert):
    _exercise_gate(tmp_path, badging, cert, "0", False, VERIFY82)


def _exercise_gate(tmp_path, badging, cert, tool_rc, ok, verify):
    sdk = tmp_path / "sdk"
    bt = sdk / "build-tools" / "35.0.0"
    bt.mkdir(parents=True)
    for name, body in {
        "aapt": 'printf "%s\\n" "$FAKE_BADGING"\n',
        "apksigner": 'printf "%s\\n" "$FAKE_CERT"\nexit "$FAKE_RC"\n',
    }.items():
        tool = bt / name
        tool.write_text("#!/bin/sh\n" + body)
        tool.chmod(0o755)
    apk = tmp_path / "android-native/app/build/outputs/apk/release/app-release.apk"
    apk.parent.mkdir(parents=True)
    apk.write_bytes(b"synthetic signed APK bytes")
    result = subprocess.run(["bash", "-e", "-c", _steps()[verify]["run"]], cwd=tmp_path,
                            env={**os.environ, "ANDROID_HOME": str(sdk),
                                 "FAKE_BADGING": badging, "FAKE_CERT": cert, "FAKE_RC": tool_rc,
                                 "GUARD_EXEMPT": "0"*64}, capture_output=True, text=True, timeout=10)
    archive = tmp_path / "candidate-output/fenver-0.42.0.apk"
    if ok:
        assert result.returncode == 0, result.stderr
        assert archive.read_bytes() == apk.read_bytes()
        assert archive.with_suffix(".apk.sha256").read_text().split()[0] == hashlib.sha256(apk.read_bytes()).hexdigest()
    else:
        assert result.returncode != 0
        assert not archive.exists()


def test_publication_requires_tag_only_signed_seed_comparison():
    steps = _steps()
    gate = "Verify publish APK against signed seed manifest"
    assert steps[gate]["if"] == "startsWith(github.ref, 'refs/tags/')"
    assert 'python3 tools/verify_release_apk.py --tag "$GITHUB_REF_NAME" --apk "fenver-${GITHUB_REF_NAME#v}.apk"' in steps[gate]["run"]
    names = list(steps)
    assert names.index("Stage APK with a friend-friendly filename") < names.index(gate) < names.index("Publish GitHub Release")
