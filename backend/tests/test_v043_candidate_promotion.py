"""Actual pin absent until independent release candidate verification; fixtures only."""
import hashlib
import json
from pathlib import Path
import sys
import subprocess
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import promote_v043_candidate as p
import pre_tag_gate as gate


def fixture():
    # Deliberately synthetic metadata that never enters the real pin.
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
    manifest = dict(version=p.TAG[1:], apk_name=p.APK, sha256=pin["apk_sha256"], size=20)
    return pin, run, artifact, manifest


@pytest.mark.parametrize("table,key,bad", [
    (0,"head_sha","0"*40), (0,"artifact_id",True), (0,"archive_size",p.MAX_ARCHIVE+1),
    (1,"head_sha","f"*40), (1,"run_attempt",2), (1,"event","push"),
    (1,"head_branch","main"), (1,"conclusion","failure"), (1,"workflow_id",0),
    (1,"head_repository",dict(id=4, full_name=p.REPO)),
    (2,"id",5), (2,"expired",True), (2,"digest","bad"),
    (2,"workflow_run",None), (2,"size_in_bytes",31), (2,"name","wrong")])
def test_metadata_rejects_identity_drift(table, key, bad):
    parts = fixture()
    assert p.verify_metadata(*parts[:3]) == 30
    parts[table][key] = bad
    with pytest.raises(ValueError):
        p.verify_metadata(*parts[:3])


def test_no_pin_fails_before_api_or_signing(tmp_path, monkeypatch):
    monkeypatch.setattr(p, "load_candidate_materials", lambda: p.read_json(tmp_path / p.PIN_PATH))
    monkeypatch.setattr(p, "api", lambda _: pytest.fail("unexpected network call"))
    monkeypatch.setenv("GITHUB_REPOSITORY", p.REPO)
    monkeypatch.setenv("GITHUB_REF", "refs/tags/" + p.TAG)
    with pytest.raises(FileNotFoundError):
        p.promote()
    assert gate.check_v043_candidate_materials(str(tmp_path), False)[0] is False


def make_test_checkout(tmp_path):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(tmp_path), *args], text=True).strip()
    git("init")
    git("config", "user.name", "Fixture")
    git("config", "user.email", "fixture@example.invalid")
    (tmp_path / "android-native").mkdir()
    (tmp_path / "android-native/build.gradle").write_text("versionCode 83")
    (tmp_path / p.SEED_PATH).parent.mkdir(parents=True)
    (tmp_path / p.SEED_PATH).write_text("old-seed")
    git("add", ".")
    git("commit", "-m", "candidate")
    pin = fixture()[0]
    pin.update(head_sha=git("rev-parse", "HEAD"), built_tree=git("rev-parse", "HEAD^{tree}"),
               android_tree=git("rev-parse", "HEAD:android-native"))
    (tmp_path / p.PIN_PATH).parent.mkdir()
    (tmp_path / p.PIN_PATH).write_text("fixture-pin")
    (tmp_path / p.SEED_PATH).write_text("new-seed")
    git("add", ".")
    git("commit", "-m", "metadata")
    return pin, git


def test_source_must_match_all_accepted_code(tmp_path):
    pin, git = make_test_checkout(tmp_path)
    p.verify_candidate_source(pin, tmp_path)
    (tmp_path / "untracked").write_text("dirty")
    with pytest.raises(ValueError, match="worktree is not clean"):
        p.verify_candidate_source(pin, tmp_path)
    (tmp_path / "untracked").unlink()
    (tmp_path / "backend/new-code.py").write_text("drift")
    git("add", ".")
    git("commit", "-m", "drift")
    with pytest.raises(ValueError, match="release tree differs"):
        p.verify_candidate_source(pin, tmp_path)


def test_material_symlink_rejected_even_when_tracked(tmp_path):
    pin, git = make_test_checkout(tmp_path)
    (tmp_path / p.PIN_PATH).unlink()
    (tmp_path / p.PIN_PATH).symlink_to(tmp_path / p.SEED_PATH)
    git("add", ".")
    git("commit", "-m", "symlink")
    with pytest.raises(ValueError, match="tracked regular blob"):
        p.verify_candidate_source(pin, tmp_path)
    with pytest.raises(ValueError, match="tracked regular blob"):
        p.load_candidate_materials(tmp_path)


def test_assume_unchanged_cannot_swallow_material_drift(tmp_path):
    pin, git = make_test_checkout(tmp_path)
    git("update-index", "--assume-unchanged", p.PIN_PATH.as_posix())
    (tmp_path / p.PIN_PATH).write_text("wrong-pin")
    with pytest.raises(ValueError, match="differs from committed blob"):
        p.verify_candidate_source(pin, tmp_path)


def test_archive_only_exact_two_members(tmp_path, monkeypatch):
    pin, _, _, manifest = fixture()
    apk = b"fake-fixture-apk"
    pin.update(apk_sha256=hashlib.sha256(apk).hexdigest(), apk_size=len(apk))
    manifest.update(sha256=pin["apk_sha256"], size=len(apk))
    monkeypatch.setattr(p, "verify_signature", lambda m: None)
    monkeypatch.setattr(p, "verify_release_apk", lambda tag, dest, m: None if dest.read_bytes()==apk else pytest.fail("wrong bytes"))
    archive = tmp_path / "artifact.zip"
    def write(extra=None):
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr(p.APK, apk)
            bundle.writestr(p.APK + ".sha256", f"{pin['apk_sha256']}  {p.APK}\n")
            if extra:
                bundle.writestr(extra, b"evil")
        pin.update(archive_size=archive.stat().st_size,
                   archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest())
    write()
    p.verify_archive(archive, tmp_path / p.APK, pin, manifest)
    assert (tmp_path / p.APK).read_bytes()==apk
    write("../outside")
    with pytest.raises(ValueError, match="unexpected archive entries"):
        p.verify_archive(archive, tmp_path / "other.apk", pin, manifest)


def test_badging_cert_and_non_debuggable_required():
    badging = "package: name='xyz.fenever.assistant.native' versionCode='83' versionName='0.43.0'"
    cert = "\n".join(["Verified using v2 scheme (APK Signature Scheme v2): true",
                      "Number of signers: 1", "Signer #1 certificate SHA-256 digest: " + p.CERT])
    p.verify_badging(badging, cert)
    for b,c in [(badging.replace("83","82"),cert), (badging+"\napplication-debuggable",cert),
                (badging,cert.replace(p.CERT,"a"*64)), (badging,cert+"\nNumber of signers: 2")]:
        with pytest.raises(ValueError):
            p.verify_badging(b,c)


def test_workflow_explicit_version_and_manual_candidate_only():
    text = (ROOT / ".github/workflows/release-apk.yml").read_text()
    assert text.count("if: github.ref != 'refs/tags/v0.42.0' && github.ref != 'refs/tags/v0.43.0' && github.ref != 'refs/tags/v0.44.0'")==4
    assert text.index("Validate v0.43.0 candidate dispatch before signing") < text.index("SIGNING KEY MISSING")
    assert text.index("Retrieve exact tested v0.43.0 signed candidate") < text.index("Show which key signed this APK")
    assert text.index("Verify publish APK against signed seed manifest") < text.index("Publish GitHub Release")
    assert text.count("if: github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/"+p.BRANCH+"'")==2
    assert "run: python3 tools/promote_v043_candidate.py --stage" in text
    assert "v0.43 must be a paired installer release" in text


def test_duplicate_pin_rejected(tmp_path):
    path = tmp_path / "pin.json"
    path.write_text('{"run_id":1,"run_id":2}')
    with pytest.raises(ValueError, match="duplicate JSON key"):
        p.read_json(path)


@pytest.mark.parametrize("text", [
    'versionName "0.43.0"\nversionCode 82',
    'versionName "0.42.0"\nversionCode 83',
    'versionName "0.43.0\nversionCode 82',
    'versionName(\n"0.43.0")\nversionCode 82',
    'versionCode = 83\nversionName "0.42.0"',
    'versionName "0.43.0"\nversionName "0.42.0"\nversionCode 82',
    'versionName "0.42.0"\nversionCode 82\nversionCode 83',
    'versionName "0.43.0"\nversionCode 83; versionCode 82',
])
def test_wrong_branch_cannot_sign_target_even_with_malformed_or_duplicate_declarations(text):
    with pytest.raises(ValueError, match="candidate branch"):
        p.validate_dispatch_declarations(text, "refs/heads/other")


@pytest.mark.parametrize("text", [
    'versionName "0.43.0"\nversionCode 82',
    'versionName "0.42.0"\nversionCode 83',
    'versionName "0.43.0"\nversionName "0.42.0"\nversionCode 83',
    'versionName "0.43.0"\nversionCode 83\nversionCode 82',
    'versionName = "0.43.0"\nversionCode 83',
    'versionName "0.43.0"\nversionCode 83; versionCode 82',
    '   versionName "0.43.0" \nversionCode 83; anything()',
])
def test_candidate_branch_requires_unique_anchored_declarations(text):
    with pytest.raises(ValueError):
        p.validate_dispatch_declarations(text, "refs/heads/" + p.BRANCH)


def test_normal_old_dispatch_and_valid_candidate_declarations():
    assert not p.validate_dispatch_declarations('versionName "0.42.0"\nversionCode 82', "refs/heads/other")
    assert p.validate_dispatch_declarations(' // versionCode explanatory comment\n  versionName "0.43.0" // comment\n  versionCode 83', "refs/heads/" + p.BRANCH)


@pytest.mark.parametrize("extra", [
    ["--health-url","https://staging.invalid/health"],
    ["--local-health-url","http://127.0.0.1:18000/health"],
])
def test_gate_rejects_noncanonical_health_urls_before_any_probe(monkeypatch, extra):
    monkeypatch.setattr(gate, "note_scope_value", lambda *args: ("installer", None))
    monkeypatch.setattr(gate, "fetch_build", lambda *args: pytest.fail("unexpected health call"))
    assert gate.main(["--expect",p.TAG,"--check-local",*extra]) != 0


@pytest.mark.parametrize("data,size,ok", [(b"abcd",4,True),(b"abcde",4,False),(b"abc",4,False)])
def test_download_bounded(tmp_path, data, size, ok):
    dest = tmp_path / "artifact"
    args = [sys.executable,"-c",f"import sys; sys.stdout.buffer.write({data!r})"]
    if ok:
        p.download_bounded(args,dest,size,root=tmp_path)
        assert dest.read_bytes()==data
    else:
        with pytest.raises(ValueError):
            p.download_bounded(args,dest,size,root=tmp_path)
        assert dest.stat().st_size <= size


def test_download_timeout(tmp_path):
    dest = tmp_path / "artifact"
    with pytest.raises(subprocess.TimeoutExpired):
        p.download_bounded([sys.executable,"-c","import time; time.sleep(5)"],dest,4,
                           root=tmp_path,timeout=0.1)
    assert not dest.exists() or dest.stat().st_size <= 4


@pytest.mark.parametrize("text", [
    'versionName "0." + "43.0"\nversionCode 0x53',
    'versionName getVersion()\nversionCode 82',
    'versionName "0.42.0"\nversionCode 40 + 42',
    'versionName "0.42.0"\nversionCode 82\nversionCode 81',
    'versionName "0.42.0"\nversionCode = 82',
    'versionName "0.42.0"\nversionCode 082',
])
def test_all_manual_dispatches_require_literal_anchored_versions(text):
    with pytest.raises(ValueError):
        p.validate_dispatch_declarations(text, "refs/heads/historical")


def test_historical_literal_branch_remains_valid():
    assert not p.validate_dispatch_declarations('versionName "0.10"\nversionCode 12', "refs/heads/historical")


def test_api_pages_complete_and_unavailable_not_absent(monkeypatch):
    calls = []
    def api(path):
        calls.append(path)
        if path.endswith("page=1"):
            return [dict(id=i) for i in range(100)]
        return [dict(id=100)]
    monkeypatch.setattr(p,"api",api)
    assert len(p.api_pages("releases?per_page=100"))==101 and len(calls)==2
    monkeypatch.setattr(p,"api",lambda _: (_ for _ in ()).throw(subprocess.CalledProcessError(1,["gh"])))
    with pytest.raises(subprocess.CalledProcessError):
        p.find_release()
    monkeypatch.setattr(p,"api",lambda _: {"message":"Not Found"})
    with pytest.raises(ValueError):
        p.find_release()


def test_duplicate_release_tag_is_not_absent(monkeypatch):
    monkeypatch.setattr(p,"api_pages",lambda _: [{"tag_name":p.TAG},{"tag_name":p.TAG}])
    with pytest.raises(ValueError, match="duplicate release tag"):
        p.find_release()


@pytest.mark.parametrize("bad", ["wrong_name","duplicate","wrong_size","wrong_digest","unavailable","wrong_bytes"])
def test_existing_asset_fail_closed(bad, monkeypatch):
    pin,_,_,manifest = fixture()
    data=b"fake fixture"
    pin.update(apk_size=len(data),apk_sha256=hashlib.sha256(data).hexdigest())
    manifest.update(size=len(data),sha256=pin["apk_sha256"])
    asset=dict(id=42,name=p.APK,state="uploaded",size=len(data),digest="sha256:"+pin["apk_sha256"])
    assets=[asset]
    if bad=="wrong_name": asset["name"]="other.apk"
    if bad=="duplicate": assets.append(dict(asset))
    if bad=="wrong_size": asset["size"]+=1
    if bad=="wrong_digest": asset["digest"]="sha256:"+"f"*64
    if bad=="unavailable":
        def listing(_):
            raise subprocess.CalledProcessError(1,["gh"])
    else:
        def listing(_):
            return assets
    monkeypatch.setattr(p,"api_pages",listing)
    def download(args,dest,size):
        if bad!="wrong_bytes":
            pytest.fail("unexpected download")
        dest.write_bytes(b"wrong bytes")
    monkeypatch.setattr(p,"download_bounded",download)
    def verify(tag,apk,m):
        p.require(hashlib.sha256(apk.read_bytes()).hexdigest()==m["sha256"],"asset bytes differ")
    monkeypatch.setattr(p,"verify_release_apk",verify)
    with pytest.raises((ValueError,subprocess.CalledProcessError)):
        p.verify_existing_asset(12,pin,manifest)


def test_existing_asset_exact_bytes_or_verified_empty(monkeypatch):
    pin,_,_,manifest=fixture()
    data=b"fixture"
    pin.update(apk_size=len(data),apk_sha256=hashlib.sha256(data).hexdigest())
    manifest.update(size=len(data),sha256=pin["apk_sha256"])
    monkeypatch.setattr(p,"api_pages",lambda _: [])
    assert not p.verify_existing_asset(12,pin,manifest)
    monkeypatch.setattr(p,"api_pages",lambda _: [dict(id=1,name=p.APK,state="uploaded",size=len(data))])
    monkeypatch.setattr(p,"download_bounded",lambda args,dest,size: dest.write_bytes(data))
    monkeypatch.setattr(p,"verify_release_apk",lambda tag,apk,m: p.require(apk.read_bytes()==data,"wrong bytes"))
    assert p.verify_existing_asset(12,pin,manifest)


@pytest.mark.parametrize("scenario",["exact","empty","absent","mismatch","unavailable","post_upload_mismatch","draft_mismatch"])
def test_publish_never_overwrites_or_edits_on_mismatch(scenario,monkeypatch,tmp_path):
    pin,_,_,manifest=fixture()
    monkeypatch.setenv("GITHUB_REPOSITORY",p.REPO)
    monkeypatch.setenv("GITHUB_REF","refs/tags/"+p.TAG)
    monkeypatch.setattr(p,"ROOT",tmp_path)
    monkeypatch.setattr(p,"load_candidate_materials",lambda: (pin,manifest))
    monkeypatch.setattr(p,"verify_release_apk",lambda *args: None)
    releases=iter([None,12] if scenario in ("absent","draft_mismatch") else [12,12])
    def release(**kwargs):
        if scenario=="unavailable":
            raise subprocess.CalledProcessError(1,["gh"])
        return next(releases)
    monkeypatch.setattr(p,"find_release",release)
    asset_results=iter([True] if scenario=="absent" else
                       [False] if scenario=="draft_mismatch" else
                       [False,False] if scenario=="post_upload_mismatch" else
                       [False,True] if scenario=="empty" else [True,True])
    def asset(*args):
        if scenario=="mismatch":
            raise ValueError("wrong asset")
        return next(asset_results)
    monkeypatch.setattr(p,"verify_existing_asset",asset)
    calls=[]
    monkeypatch.setattr(p,"command",lambda *args: calls.append(args))
    if scenario in ("mismatch","unavailable","post_upload_mismatch","draft_mismatch"):
        with pytest.raises((ValueError,subprocess.CalledProcessError)):
            p.publish_exact(tmp_path/"notes.md")
        assert not any("PATCH" in c for c in calls)
        if scenario=="draft_mismatch":
            assert len(calls)==1 and "--draft" in calls[0]
        elif scenario!="post_upload_mismatch":
            assert not calls
    else:
        p.publish_exact(tmp_path/"notes.md")
        if scenario=="exact":
            assert len(calls)==1 and "PATCH" in calls[0]
        elif scenario=="empty":
            assert len(calls)==2 and "upload" in calls[0] and "PATCH" in calls[1]
        else:
            assert len(calls)==2 and "create" in calls[0] and "--verify-tag" in calls[0] and "--draft" in calls[0]
            assert "PATCH" in calls[1] and "draft=false" in calls[1]
    assert not any("--clobber" in c for c in calls)


def test_workflow_preserves_historical_clobber_only_outside_043():
    text=(ROOT/".github/workflows/release-apk.yml").read_text()
    publish=text.split("- name: Publish GitHub Release",1)[1]
    assert 'if [ "$tag" = "v0.43.0" ]; then' in publish
    assert 'python3 tools/promote_v043_candidate.py --publish notes.md' in publish
    assert 'elif gh release view "$tag"' in publish
    assert " --clobber" in publish


def test_existing_draft_is_not_silently_published(monkeypatch):
    monkeypatch.setattr(p,"api_pages",lambda _: [dict(tag_name=p.TAG,id=42,draft=True,prerelease=False)])
    with pytest.raises(ValueError,match="visibility"):
        p.find_release()
    assert p.find_release(created_draft=True)==42


@pytest.mark.parametrize("version,code", [
    ("0.44", 84), ("0.44.0", 84), ("0.44.0", 82),
    ("0.43.1", 83), ("0.42.0", 84), ("1.0.0", 1),
    ("0.100.0", 83), ("0.43.0", 84),
])
def test_unwired_installer_never_enters_signing_lane(version, code):
    text = f'versionName "{version}"\nversionCode {code}'
    with pytest.raises(ValueError, match="promotion path"):
        p.validate_installer_tag(text, "refs/tags/v" + version)
    # Future declaration with a low old code and future code with an old
    # declaration must both be rejected by every manual branch entry.
    for ref in ("refs/heads/historical", "refs/heads/" + p.BRANCH):
        with pytest.raises(ValueError):
            p.validate_dispatch_declarations(text, ref)


@pytest.mark.parametrize("version,code", [("0.10", 12), ("0.42.0", 82), ("0.43.0", 83)])
def test_installer_tag_preserves_existing_release_path(version, code):
    text = f'versionName "{version}"\nversionCode {code}'
    assert p.validate_installer_tag(text, "refs/tags/v" + version) == {
        "versionName": version, "versionCode": str(code),
    }


@pytest.mark.parametrize("text,ref", [
    ('versionName "0.43.0"\nversionCode 82', "refs/tags/v0.43.0"),
    ('versionName "0.42.0"\nversionCode 83', "refs/tags/v0.42.0"),
    ('versionName "0.43"\nversionCode 83', "refs/tags/v0.43"),
    ('versionName "0.43.0"\nversionCode 83', "refs/tags/v0.44.0"),
    ('versionName "0.43.0"\nversionCode 83', "refs/heads/other"),
    ('versionName "0.43.0"\nversionCode 83\nversionCode 84', "refs/tags/v0.43.0"),
    ('versionName "0.43.0"\nversionCode 80 + 3', "refs/tags/v0.43.0"),
])
def test_installer_tag_rejects_malformed_or_mismatched_identity(text, ref):
    with pytest.raises(ValueError):
        p.validate_installer_tag(text, ref)


def test_unwired_installer_tag_guard_is_fail_closed_before_release_secrets():
    import yaml
    workflow = yaml.safe_load((ROOT / ".github/workflows/release-apk.yml").read_text())
    release = workflow["jobs"]["release"]
    # A declared server-only release skips the installer job entirely.
    assert release["needs"] == "scope"
    assert release["if"] == "needs.scope.outputs.server_only != 'true'"
    steps = release["steps"]
    guard_name = "Reject installer tag without a verified promotion path"
    guard_pos = next(i for i, step in enumerate(steps) if step.get("name") == guard_name)
    guard = steps[guard_pos]
    assert guard["if"] == "startsWith(github.ref, 'refs/tags/') && github.ref != 'refs/tags/v0.44.0'"
    assert guard["run"] == "python3 tools/promote_v043_candidate.py --pre-tag"
    assert "continue-on-error" not in guard
    assert all("secrets." not in str(step.get("env", "")) for step in steps[:guard_pos])
    assert all("assembleRelease" not in str(step.get("run", "")) for step in steps[:guard_pos])
    # In a branch dispatch, pre-sign must still precede release secrets.
    dispatch_pos = next(i for i, step in enumerate(steps)
                        if step.get("name") == "Validate v0.43.0 candidate dispatch before signing")
    secret_pos = next(i for i, step in enumerate(steps) if "SIGNING KEY MISSING" in step.get("name", ""))
    assert guard_pos < dispatch_pos < secret_pos
    assert "continue-on-error" not in steps[dispatch_pos]
