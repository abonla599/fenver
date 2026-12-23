"""Download only the explicitly pinned workflow artifacts, verify original APK bytes."""
import hashlib
import json
import os
import re
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def sha(data):
    return hashlib.sha256(data).hexdigest()


def gh(endpoint):
    return subprocess.check_output(["gh", "api", endpoint], timeout=120)


def verify_entry(repo, info, package, certificate, work, bt):
    # Verify run head + conclusion independently of the artifact display name.
    run = json.loads(gh(f"repos/{repo}/actions/runs/{info['run']}"))
    assert run["head_sha"] == info["head"] and run["conclusion"] == "success"
    artifact_path = f"repos/{repo}/actions/artifacts/{info['artifact']}"
    artifact = json.loads(gh(artifact_path))
    assert artifact["name"] == info["name"] and not artifact["expired"]
    assert artifact["workflow_run"]["id"] == info["run"] and artifact["workflow_run"]["head_sha"] == info["head"]
    data = gh(artifact_path + "/zip")
    assert sha(data) == info["zip_sha256"], "pinned archive bytes mismatch"
    zpath = work / (info["version"] + ".zip")
    zpath.write_bytes(data)
    with zipfile.ZipFile(zpath) as z:
        names = [p for p in z.namelist() if p.endswith(".apk")]
        assert len(names) == 1 and Path(names[0]).name == info["apk_name"]
        apk_bytes = z.read(names[0]) # No extractall / path traversal
        assert len(apk_bytes) == info["apk_bytes"] and sha(apk_bytes) == info["apk_sha256"]
    apk = work / info["apk_name"]
    apk.write_bytes(apk_bytes)
    badging = subprocess.check_output([str(bt / "aapt"), "dump", "badging", str(apk)]).decode()
    assert f"package: name='{package}' versionCode='{info['code']}' versionName='{info['version']}'" in badging
    assert "application-debuggable" not in badging
    sig = subprocess.check_output([str(bt / "apksigner"), "verify", "--verbose", "--print-certs", str(apk)]).decode()
    assert "Verified using v2 scheme (APK Signature Scheme v2): true" in sig
    certs = re.findall(r"Signer #\d+ certificate SHA-256 digest: ([0-9a-f]+)", sig)
    assert certs == [certificate], "not exactly the pinned official signing certificate"
    return {"run": info["run"], "head": info["head"], "artifact": info["artifact"], "apk_sha256": info["apk_sha256"], "code": info["code"], "certificate_sha256": certificate}


def main():
    repo = os.environ["GITHUB_REPOSITORY"]
    assert repo == "abonla599/fenver", "only this repository's artifacts are permitted"
    work = Path(os.environ["RUNNER_TEMP"]) / "fenver-apks"
    work.mkdir(parents=True, exist_ok=True)
    bt = Path(os.environ["ANDROID_HOME"]) / "build-tools/34.0.0"
    manifest = json.loads((ROOT / "signed-candidates.json").read_text())
    results = {key: verify_entry(repo, manifest[key], manifest["package"], manifest["official_certificate_sha256"], work, bt) for key in ("old", "new")}
    (Path(os.environ["EVIDENCE_DIR"]) / "signed-provenance.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
