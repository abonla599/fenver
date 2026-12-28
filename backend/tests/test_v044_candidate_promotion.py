"""Exact identity/candidate provenance gates for the 0.44 installer."""
import hashlib
import subprocess
import sys
from pathlib import Path
import zipfile

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import promote_v044_candidate as p
import promote_v043_candidate as historical
import pre_tag_gate as base_gate
import pre_tag_gate_v044 as gate


VALID = 'versionName "0.44.0"\nversionCode 84'


@pytest.mark.parametrize("text", [VALID, VALID + "\nversionCode 84",
    VALID.replace("84", "83"), VALID.replace("0.44.0", "0.44"),
    VALID.replace("0.44.0", "0.45.0"), VALID.replace("84", "85"),
    VALID.replace('versionCode 84', 'versionCode = 84'),
    'versionName "0.43.0"\nversionCode 83'])
def test_exact_version_and_context(text):
    for ref in ("refs/heads/main", "refs/heads/" + historical.BRANCH,
                "refs/tags/v0.44.0"):
        with pytest.raises(ValueError):
            p.validate_dispatch_declarations(text, ref)
    for ref in ("refs/tags/v0.43.0", "refs/tags/v0.45.0", "refs/heads/" + p.BRANCH):
        with pytest.raises(ValueError):
            p.validate_installer_tag(text, ref)
    if text == VALID:
        assert p.validate_dispatch_declarations(text, "refs/heads/" + p.BRANCH)
        assert p.validate_installer_tag(text, "refs/tags/" + p.TAG) == {
            "versionName": "0.44.0", "versionCode": "84"}
    else:
        with pytest.raises(ValueError):
            p.validate_dispatch_declarations(text, "refs/heads/" + p.BRANCH)
        with pytest.raises(ValueError):
            p.validate_installer_tag(text, "refs/tags/" + p.TAG)


def test_historical_guard_remains_closed_for_future_versions():
    with pytest.raises(ValueError):
        historical.validate_installer_tag(VALID, "refs/tags/v0.44.0")
    with pytest.raises(ValueError):
        historical.validate_dispatch_declarations(VALID, "refs/heads/" + p.BRANCH)


def test_candidate_and_tag_workflow_paths_are_separate():
    workflow = yaml.safe_load((ROOT / p.WORKFLOW).read_text(encoding="utf-8"))
    steps = workflow["jobs"]["release"]["steps"]
    named = {s["name"]: s for s in steps if "name" in s}
    names = list(named)
    tag_gate = "Validate v0.44.0 installer tag before any signing step"
    branch_gate = "Validate v0.44.0 candidate dispatch before signing"
    retrieve = "Retrieve exact tested v0.44.0 signed candidate"
    stage = "Verify and stage v0.44.0 code84 signed candidate"
    upload = "Upload v0.44.0 code84 signed candidate (not a Release)"
    ref_guard = "github.ref == 'refs/tags/v0.44.0'"
    branch_guard = ("github.event_name == 'workflow_dispatch' && "
                    "github.ref == 'refs/heads/" + p.BRANCH + "'")
    assert named[tag_gate]["if"] == named[retrieve]["if"] == ref_guard
    assert all(named[name]["if"] == branch_guard for name in (branch_gate, stage, upload))
    for name in (tag_gate, branch_gate):
        pos = names.index(name)
        assert not named[name].get("continue-on-error")
        assert all("secrets." not in str(named[n].get("env", "")) for n in names[:pos])
        assert names.index(name) < names.index("Assemble release APK")
    assert names.index(retrieve) < names.index("Show which key signed this APK")
    assert named[upload]["with"]["name"] == p.ARTIFACT
    assert named[upload]["with"]["path"].splitlines() == [
        "candidate-output/" + p.APK, "candidate-output/" + p.APK + ".sha256"]
    publish = named["Publish GitHub Release"]
    assert publish["if"] == "startsWith(github.ref, 'refs/tags/')"
    assert "python3 tools/promote_v044_candidate.py --publish notes.md" in publish["run"]
    assert names.index("Verify publish APK against signed seed manifest") < names.index("Publish GitHub Release")
    assert "github.ref != 'refs/tags/v0.44.0'" in named["Assemble release APK"]["if"]


def test_missing_pin_or_wrong_context_stops_before_network(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", p.REPO)
    monkeypatch.setenv("GITHUB_REF", "refs/tags/" + p.TAG)
    monkeypatch.setattr(p, "load_candidate_materials", lambda: p.read_json(tmp_path / p.PIN_PATH))
    monkeypatch.setattr(p, "api", lambda _: pytest.fail("network before verified pin"))
    with pytest.raises(FileNotFoundError):
        p.promote()
    assert not gate.check_v044_candidate_materials(str(tmp_path), False)[0]


@pytest.mark.parametrize("args", [[], ["--check-local", "--allow-unreachable"],
    ["--check-local", "--no-versionname-check"], ["--check-local", "--backend-only"],
    ["--check-local", "--health-url", "https://other.invalid/health"],
    ["--check-local", "--local-health-url", "http://127.0.0.1:18000/health"],
    ["--check-local", "--expect", "v0.43.0"], ["--pre-build", "--check-local"],
    ["--check-loc"]])
def test_paired_release_disallows_waivers_redirects_and_abbreviations(monkeypatch, args):
    monkeypatch.setattr(base_gate, "main", lambda *a: pytest.fail("unexpected base gate call"))
    with pytest.raises(SystemExit) as failure:
        gate.main(args)
    assert failure.value.code != 0


def _historical_gate_fixture(monkeypatch, tmp_path):
    # The historical gate must still execute against the exact code84 identity
    # even after the live development tree moves to a later candidate.
    gradle = tmp_path / "android-native/app/build.gradle"
    gradle.parent.mkdir(parents=True)
    gradle.write_text(VALID, encoding="utf-8")
    monkeypatch.setattr(gate, "ROOT", tmp_path)


def test_historical_gate_rejects_next_installer_identity_before_any_waiver(monkeypatch, tmp_path):
    _historical_gate_fixture(monkeypatch, tmp_path)
    (tmp_path / "android-native/app/build.gradle").write_text(
        'versionName "0.45.0"\nversionCode 85\n', encoding="utf-8")
    monkeypatch.setattr(base_gate, "main", lambda *a: pytest.fail("historical identity bypass"))
    monkeypatch.setattr(gate, "check_v044_candidate_materials",
                        lambda *a: pytest.fail("candidate checked before historical identity"))
    assert gate.main(["--pre-build"]) == 1
    assert gate.main(["--check-local"]) == 1


@pytest.mark.parametrize("mode, runtime", [("--pre-build", False), ("--check-local", True)])
def test_exact_candidate_precedes_unchanged_base_gate(monkeypatch, tmp_path, mode, runtime):
    _historical_gate_fixture(monkeypatch, tmp_path)
    calls = []
    monkeypatch.setattr(base_gate, "note_scope_value", lambda *a: ("installer", None))
    monkeypatch.setattr(base_gate, "check_build_provenance",
                        lambda *a: (True, "ok", "exact tag"))
    def material(root, runtime):
        calls.append(("candidate", runtime))
        return True, "pin verified"
    def base_main(args):
        calls.append(("base", args))
        return 0
    monkeypatch.setattr(gate, "check_v044_candidate_materials", material)
    monkeypatch.setattr(base_gate, "main", base_main)
    assert gate.main([mode]) == 0
    assert calls == [("candidate", runtime), ("base", ["--expect", p.TAG, mode])]


@pytest.mark.parametrize("phase", ["scope", "provenance", "candidate", "base"])
def test_failed_paired_check_cannot_be_waived(monkeypatch, tmp_path, phase):
    _historical_gate_fixture(monkeypatch, tmp_path)
    calls = []
    monkeypatch.setattr(base_gate, "note_scope_value",
                        lambda *a: ("android-only" if phase == "scope" else "installer", None))
    monkeypatch.setattr(base_gate, "check_build_provenance",
                        lambda *a: (phase != "provenance", "bad-tree", "detail"))
    monkeypatch.setattr(gate, "check_v044_candidate_materials",
                        lambda *a, **kw: (phase != "candidate", "pin"))
    def base_main(args):
        calls.append(args)
        return 2
    monkeypatch.setattr(base_gate, "main", base_main)
    assert gate.main(["--check-local"]) != 0
    assert calls == ([["--expect", p.TAG, "--check-local"]] if phase == "base" else [])


@pytest.mark.parametrize("failure", ["missing-pin", "source-drift", "missing-runtime", "seed-fallback", "seed-override", "changed-runtime", "runtime-drift", None])
def test_runtime_requires_exact_signed_seed_source_and_manifest(monkeypatch, tmp_path, failure):
    pin = {"fixture": True}
    seed = {"version": p.TAG[1:]}
    calls = []
    def load(root):
        calls.append("seed")
        if failure == "missing-pin":
            raise FileNotFoundError("pin")
        return pin, seed
    def provenance(got, root):
        assert got is pin
        calls.append("source")
        if failure == "source-drift":
            raise ValueError("source drift")
    runtime_path = tmp_path / "runtime.json"
    runtime_path.write_text('{"version":"0.44.0"}')
    seed_path = Path(base_gate.seed_manifest_path(str(tmp_path)))
    seed_path.parent.mkdir(parents=True)
    seed_path.write_text('{"version":"0.44.0"}')
    if failure == "seed-override":
        # Exercise the real runtime override resolver, not only its mocked return.
        monkeypatch.setenv(base_gate.MANIFEST_ENV_VAR, str(seed_path))
    def runtime(root):
        calls.append("runtime")
        path = seed_path if failure in ("seed-fallback", "seed-override") else runtime_path
        return (None if failure == "missing-runtime" else seed), "fixture", path
    def binding(got, manifest):
        assert got is pin and manifest is seed
        calls.append("binding")
        if failure == "runtime-drift":
            raise ValueError("runtime drift")
    monkeypatch.setattr(p, "load_candidate_materials", load)
    monkeypatch.setattr(p, "verify_candidate_source", provenance)
    monkeypatch.setattr(base_gate, "load_announcement", runtime)
    if failure != "seed-override":
        monkeypatch.setattr(base_gate, "runtime_manifest_path", lambda root: runtime_path)
    if failure == "changed-runtime":
        runtime_path.write_text('{"version":"0.43.0"}')
    monkeypatch.setattr(p, "require_seed_binding", binding)
    ok, _ = gate.check_v044_candidate_materials(tmp_path, runtime=True)
    assert ok is (failure is None)
    stages = {"missing-pin": 1, "source-drift": 2, "missing-runtime": 3,
              "seed-fallback": 3, "seed-override": 3, "changed-runtime": 3,
              "runtime-drift": 4, None: 4}
    assert calls == ["seed", "source", "runtime", "binding"][:stages[failure]]


def test_candidate_must_have_official_single_v2_signer_and_correct_identity():
    badging = "package: name='xyz.fenever.assistant.native' versionCode='84' versionName='0.44.0'"
    certs = ("Verified using v2 scheme (APK Signature Scheme v2): true\n"
             "Number of signers: 1\nSigner #1 certificate SHA-256 digest: " + p.CERT)
    p.verify_badging(badging, certs)
    for bad in (badging.replace("84", "83"), badging.replace("0.44.0", "0.43.0"),
                badging + "\napplication-debuggable", badging.replace("assistant.native", "assistant.native.staging")):
        with pytest.raises(ValueError):
            p.verify_badging(bad, certs)
    for bad in (certs.replace(p.CERT, "0" * 64), certs.replace("true", "false"),
                certs + "\nNumber of signers: 2"):
        with pytest.raises(ValueError):
            p.verify_badging(badging, bad)


def candidate_records():
    pin = dict(run_id=1, run_attempt=1, head_sha="a"*40, built_tree="b"*40,
               android_tree="c"*40, artifact_id=2, archive_sha256="d"*64,
               archive_size=30, apk_sha256="e"*64, apk_size=20)
    repo = dict(id=3, full_name=p.REPO)
    run = dict(id=1, run_attempt=1, head_sha=pin["head_sha"], head_branch=p.BRANCH,
               workflow_id=p.WORKFLOW_ID, path=p.WORKFLOW, event="workflow_dispatch",
               status="completed", conclusion="success", repository=repo, head_repository=repo)
    artifact = dict(id=2, name=p.ARTIFACT, expired=False,
                    digest="sha256:"+pin["archive_sha256"], size_in_bytes=30,
                    workflow_run=dict(id=1, head_sha=pin["head_sha"], head_branch=p.BRANCH,
                                      repository_id=3, head_repository_id=3))
    return pin, run, artifact


@pytest.mark.parametrize("which,key,value", [
    (1, "head_branch", historical.BRANCH), (1, "head_sha", "f"*40),
    (1, "run_attempt", 2), (1, "conclusion", "failure"), (1, "event", "push"),
    (2, "name", historical.ARTIFACT), (2, "digest", "sha256:" + "1"*64),
    (2, "expired", True), (2, "size_in_bytes", 31)])
def test_run_and_artifact_identity_is_exact(which, key, value):
    parts = candidate_records()
    assert p.verify_metadata(*parts) == 30
    parts[which][key] = value
    with pytest.raises(ValueError):
        p.verify_metadata(*parts)


def test_final_source_changes_only_signed_seed_and_pin(tmp_path):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(tmp_path), *args], text=True).strip()
    git("init")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    (tmp_path / "android-native").mkdir()
    (tmp_path / "android-native/build.gradle").write_text(VALID)
    (tmp_path / p.SEED_PATH).parent.mkdir(parents=True)
    (tmp_path / p.SEED_PATH).write_text("previous-seed")
    git("add", ".")
    git("commit", "-m", "candidate")
    pin = candidate_records()[0]
    pin.update(head_sha=git("rev-parse", "HEAD"), built_tree=git("rev-parse", "HEAD^{tree}"),
               android_tree=git("rev-parse", "HEAD:android-native"))
    (tmp_path / p.PIN_PATH).parent.mkdir()
    (tmp_path / p.PIN_PATH).write_text("synthetic-pin")
    (tmp_path / p.SEED_PATH).write_text("synthetic-new-seed")
    git("add", ".")
    git("commit", "-m", "metadata")
    p.verify_candidate_source(pin, tmp_path)
    (tmp_path / "backend/drift.py").write_text("drift")
    git("add", ".")
    git("commit", "-m", "drift")
    with pytest.raises(ValueError, match="release tree differs"):
        p.verify_candidate_source(pin, tmp_path)


def test_archive_rejects_extra_members_and_verifies_exact_byte_binding(tmp_path, monkeypatch):
    pin = candidate_records()[0]
    payload = b"test-only bytes"
    pin.update(apk_size=len(payload), apk_sha256=hashlib.sha256(payload).hexdigest())
    manifest = dict(version=p.TAG[1:], apk_name=p.APK,
                    size=len(payload), sha256=pin["apk_sha256"])
    monkeypatch.setattr(p, "verify_signature", lambda m: None)
    def recorded(tag, dest, seed):
        assert tag == p.TAG and dest.read_bytes() == payload and seed == manifest
    monkeypatch.setattr(p, "verify_release_apk", recorded)
    archive = tmp_path / "archive.zip"
    def write(extra=False):
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr(p.APK, payload)
            bundle.writestr(p.APK + ".sha256", f"{pin['apk_sha256']}  {p.APK}\n")
            if extra:
                bundle.writestr("../bad", b"bad")
        pin.update(archive_size=archive.stat().st_size,
                   archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest())
    write()
    p.verify_archive(archive, tmp_path / p.APK, pin, manifest)
    assert (tmp_path / p.APK).read_bytes() == payload
    write(True)
    with pytest.raises(ValueError, match="unexpected archive entries"):
        p.verify_archive(archive, tmp_path / "unexpected.apk", pin, manifest)


def test_draft_note_cannot_be_signed_or_tagged_even_with_correct_version_and_ref(tmp_path, monkeypatch):
    import gen_changelog
    root = tmp_path
    gradle = root / "android-native/app/build.gradle"
    gradle.parent.mkdir(parents=True)
    gradle.write_text('versionName "0.44.0"\nversionCode 84\n', encoding="utf-8")
    note = root / "docs/releases/v0.44.0.md"
    note.parent.mkdir(parents=True)
    note.write_text("# v0.44.0\n<!-- scope: installer -->\n<!-- publication: draft -->\n"
                    "## 修复了什么\n- fixture\n", encoding="utf-8")
    artifact = Path(gen_changelog.output_path(str(root)))
    artifact.parent.mkdir(parents=True)
    artifact.write_text(gen_changelog.render(gen_changelog.build(str(root))), encoding="utf-8")
    monkeypatch.setattr(p, "ROOT", root)
    monkeypatch.setenv("GITHUB_REPOSITORY", p.REPO)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/" + p.BRANCH)
    with pytest.raises(ValueError, match="publishable paired installer release notes"):
        p.pre_sign()

    monkeypatch.setenv("GITHUB_REF", "refs/tags/" + p.TAG)
    monkeypatch.setattr(p, "load_candidate_materials", lambda: pytest.fail("read pin before note guard"))
    with pytest.raises(ValueError, match="publishable paired installer release notes"):
        p.pre_tag()

    # Promotion is a source state change before candidate signing, not an
    # exception for a branch. A stale public artifact prevents signing.
    note.write_text(note.read_text(encoding="utf-8").replace("<!-- publication: draft -->\n", ""),
                    encoding="utf-8")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/" + p.BRANCH)
    with pytest.raises(ValueError, match="stale public changelog"):
        p.pre_sign()
    artifact.write_text(gen_changelog.render(gen_changelog.build(str(root))), encoding="utf-8")
    p.pre_sign()
    # Draft promotion alone cannot authorize a tag. Existing pin and signed
    # material checks are still required and occur after publication guard.
    monkeypatch.setenv("GITHUB_REF", "refs/tags/" + p.TAG)
    def missing_pin():
        raise FileNotFoundError("missing real candidate pin")
    monkeypatch.setattr(p, "load_candidate_materials", missing_pin)
    with pytest.raises(FileNotFoundError, match="missing real candidate pin"):
        p.pre_tag()
