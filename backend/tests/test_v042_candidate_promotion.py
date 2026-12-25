"""Promotion must retrieve exact candidate bytes; never silently rebuild or accept other artifacts."""
import hashlib
import json
import sys
from pathlib import Path
import zipfile

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import promote_v042_candidate as p
import pre_tag_gate as gate


def records():
    pin = dict(p.VERIFIED_PIN)
    repo = dict(id=12, full_name=p.REPO)
    run = dict(id=p.RUN, run_attempt=1, head_sha=p.HEAD, head_branch=p.BRANCH,
               workflow_id=370160503, path='.github/workflows/release-apk.yml', event='workflow_dispatch',
               status='completed', conclusion='success', repository=repo, head_repository=repo)
    artifact = dict(id=pin["artifact_id"], name=p.ARTIFACT, expired=False, digest="sha256:"+pin["archive_sha256"], size_in_bytes=p.VERIFIED_ARCHIVE_SIZE,
                    workflow_run=dict(id=p.RUN, head_sha=p.HEAD, head_branch=p.BRANCH,
                                      repository_id=12, head_repository_id=12))
    return pin, run, artifact


@pytest.mark.parametrize('which,key,value', [(1,'head_sha','b'*40),(1,'event','push'),(1,'conclusion','failure'),
    (1,'run_attempt',2),(1,'workflow_id',4),(1,'head_repository',{'full_name':'foreign/repo'}),
    (2,'id',42),(2,'expired',True),(2,'digest','sha256:'+'b'*64),(2,'workflow_run',None),
    (2,'name','debug'),(2,'size_in_bytes',p.MAX_ARCHIVE+1)])
def test_metadata_is_immutable(which,key,value,monkeypatch):
    parts=records(); assert p.verify_metadata(*parts)==p.VERIFIED_ARCHIVE_SIZE
    parts[which][key]=value
    with pytest.raises(ValueError): p.verify_metadata(*parts)


@pytest.mark.parametrize('fault', [None,'digest','extra','duplicate','link','sidecar','size','signature'])
def test_archive_is_exact_bounded_and_manifest_checked(tmp_path, monkeypatch, fault):
    apk=b'tested apk bytes'; digest=hashlib.sha256(apk).hexdigest()
    manifest={'version':p.TAG[1:], 'apk_name':p.APK, 'size':len(apk),'sha256':digest}; archive=tmp_path/'candidate.zip'
    with zipfile.ZipFile(archive,'w') as z:
        if fault=='link':
            info=zipfile.ZipInfo(p.APK);info.create_system=3;info.external_attr=0o120777<<16;z.writestr(info,apk)
        else: z.writestr(p.APK,apk)
        z.writestr(p.APK+'.sha256',f'{digest if fault!="sidecar" else "0"*64}  {p.APK}\n')
        if fault=='extra': z.writestr('../outside',b'z')
        if fault=='duplicate': z.writestr(p.APK,apk)
    pin=dict(artifact_id=41, run_attempt=1, archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
             apk_sha256=digest, apk_size=len(apk))
    if fault=='digest':pin['archive_sha256']='0'*64
    if fault=='size':manifest['size']+=1
    monkeypatch.setattr(p, 'VERIFIED_PIN', dict(pin))
    calls=[]
    def verify(tag, dest, m):
        calls.append((tag,dest,m)); assert dest.read_bytes()==apk
        if fault=='signature': raise ValueError('bad signed seed')
    monkeypatch.setattr(p,'verify_release_apk',verify)
    dest=tmp_path/p.APK
    if fault:
        with pytest.raises(ValueError): p.verify_archive(archive,dest,pin,archive.stat().st_size,manifest)
    else:
        p.verify_archive(archive,dest,pin,archive.stat().st_size,manifest)
        assert calls==[(p.TAG,dest,manifest)]
    assert not (tmp_path.parent/'outside').exists()


def test_official_cert_and_version():
    badging="package: name='xyz.fenever.assistant.native' versionCode='82' versionName='0.42.0'"
    cert='Verified using v2 scheme (APK Signature Scheme v2): true\nNumber of signers: 1\nSigner #1 certificate SHA-256 digest: '+p.CERT
    p.verify_badging(badging,cert)
    p.verify_badging(badging,cert.replace('Signer #1 certificate','V2 Signer: certificate'))
    for b,c in [(badging.replace("'82'","'81'"),cert),(badging.replace("'82'","'80'"),cert),(badging.replace("'82'","'79'"),cert),(badging.replace("'82'","'78'"),cert),(badging.replace("'82'","'77'"),cert),
                (badging.replace("'82'","'76'"),cert),(badging+'\napplication-debuggable',cert),
                (badging+'\n'+badging,cert),(badging,cert+'\nNumber of signers: 2'),
                (badging,cert+'\nVerified using v2 scheme (APK Signature Scheme v2): false'),
                (badging,cert.replace(p.CERT,'0'*64)),(badging,cert+'\n'+cert.splitlines()[-1])]:
        with pytest.raises(ValueError): p.verify_badging(b,c)


def test_only_exact_tag_skips_rebuild_and_promotes_before_standard_verification():
    workflow=yaml.safe_load((ROOT/'.github/workflows/release-apk.yml').read_text())
    steps=[step for step in workflow['jobs']['release']['steps'] if 'name' in step]
    named={s['name']:s for s in steps}; names=list(named)
    guard="github.ref != 'refs/tags/v0.42.0' && github.ref != 'refs/tags/v0.43.0' && github.ref != 'refs/tags/v0.44.0'"
    for prefix in ('SIGNING KEY MISSING','SIGNING KEY CORRUPTED','SIGNING KEY UNREADABLE','Assemble release APK'):
        assert next(s for s in steps if s['name'].startswith(prefix))['if']==guard
    promotion='Retrieve exact tested v0.42.0 signed candidate'
    assert named[promotion]['if']=="github.ref == 'refs/tags/v0.42.0'"
    assert named[promotion]['run']=='python3 tools/promote_v042_candidate.py'
    assert names.index(promotion)<names.index('Show which key signed this APK')<names.index('Stage APK with a friend-friendly filename')<names.index('Verify publish APK against signed seed manifest')<names.index('Publish GitHub Release')
    for n in ('Stage APK with a friend-friendly filename','Verify publish APK against signed seed manifest','Publish GitHub Release'):
        assert named[n]['if']=="startsWith(github.ref, 'refs/tags/')"
    assert workflow['jobs']['release']['if']=="needs.scope.outputs.server_only != 'true'"
    assert workflow['permissions']['actions']=='read'


def test_unverified_revision_stops_before_api_or_artifact_write(monkeypatch, capsys):
    monkeypatch.setattr(p, "RUN", None)
    monkeypatch.setattr(p, "HEAD", None)
    monkeypatch.setenv("GITHUB_REPOSITORY", p.REPO)
    monkeypatch.setenv("GITHUB_REF", "refs/tags/" + p.TAG)
    def refused(*args, **kwargs):
        pytest.fail("attempted API, Git, or SDK access before revised candidate binding")
    monkeypatch.setattr(p, "api", refused)
    monkeypatch.setattr(p, "command", refused)
    assert p.main() == 1
    assert "code82 candidate run not verified" in capsys.readouterr().err


@pytest.mark.parametrize("old_binding", [(51378529908, "d"*40),
    (123, "cabde5a1558d2dc8cf94d241df0603550acbd761")])
def test_exact_code77_run_and_head_cannot_be_reused(monkeypatch, old_binding):
    monkeypatch.setattr(p, "RUN", old_binding[0])
    monkeypatch.setattr(p, "HEAD", old_binding[1])
    with pytest.raises(ValueError, match="retired code77"):
        p.validate_binding()


@pytest.mark.parametrize("key,value", [
    ("artifact_id", p.OLD_ARTIFACT_ID),
    ("archive_sha256", p.OLD_ARCHIVE_SHA256),
    ("apk_sha256", p.OLD_APK_SHA256),
])
def test_old_pin_values_cannot_be_reused(key, value):
    pin, _, _ = records()
    pin[key] = value
    with pytest.raises(ValueError, match="retired code77"):
        p.validate_pin(pin)


@pytest.mark.parametrize("run,head", [(51474335912, "d"*40),
    (123, "0a2cb9e4d165bea03c56bb47197cd6041f681862")])
def test_exact_code78_run_and_head_cannot_be_reused(monkeypatch, run, head):
    monkeypatch.setattr(p, "RUN", run)
    monkeypatch.setattr(p, "HEAD", head)
    with pytest.raises(ValueError, match="retired code78"):
        p.validate_binding()


@pytest.mark.parametrize("key", ["artifact_id", "archive_sha256", "apk_sha256"])
def test_code78_pin_values_cannot_be_reused(key):
    pin, _, _ = records()
    pin[key] = p.CODE78_PIN[key]
    with pytest.raises(ValueError, match="retired code78"):
        p.validate_pin(pin)


@pytest.mark.parametrize("run,head", [(51504348918, "d"*40),
    (123, "29deb5fb78d68234ff9d1d3ea9b063a29026f926")])
def test_exact_code79_run_and_head_cannot_be_reused(monkeypatch, run, head):
    monkeypatch.setattr(p, "RUN", run)
    monkeypatch.setattr(p, "HEAD", head)
    with pytest.raises(ValueError, match="retired code79"):
        p.validate_binding()


@pytest.mark.parametrize("key", ["artifact_id", "archive_sha256", "apk_sha256"])
def test_code79_pin_values_cannot_be_reused(key):
    pin, _, _ = records()
    pin[key] = p.CODE79_PIN[key]
    with pytest.raises(ValueError, match="retired code79"):
        p.validate_pin(pin)


@pytest.mark.parametrize("run,head", [(51511953420, "d"*40),
    (123, "f91de76b1790d3edc3987f9bafe46aa8762282b4")])
def test_exact_code80_run_and_head_cannot_be_reused(monkeypatch, run, head):
    monkeypatch.setattr(p, "RUN", run)
    monkeypatch.setattr(p, "HEAD", head)
    with pytest.raises(ValueError, match="retired code80"):
        p.validate_binding()


@pytest.mark.parametrize("key", ["artifact_id", "archive_sha256", "apk_sha256"])
def test_code80_pin_values_cannot_be_reused(key):
    pin, _, _ = records()
    pin[key] = p.CODE80_PIN[key]
    with pytest.raises(ValueError, match="retired code80"):
        p.validate_pin(pin)


@pytest.mark.parametrize("run,head", [(51514836285, "d"*40),
    (123, "9a1932939019a05cfae4a8d2d8c198f0ad6d171d")])
def test_exact_code81_run_and_head_cannot_be_reused(monkeypatch, run, head):
    monkeypatch.setattr(p, "RUN", run)
    monkeypatch.setattr(p, "HEAD", head)
    with pytest.raises(ValueError, match="retired code81"):
        p.validate_binding()


@pytest.mark.parametrize("key", ["artifact_id", "archive_sha256", "apk_sha256"])
def test_code81_pin_values_cannot_be_reused(key):
    pin, _, _ = records()
    pin[key] = p.CODE81_PIN[key]
    with pytest.raises(ValueError, match="retired code81"):
        p.validate_pin(pin)


@pytest.mark.parametrize("key,value", [
    ("artifact_id", 41), ("archive_sha256", "a"*64), ("apk_sha256", "c"*64),
    ("run_attempt", 2), ("apk_size", 42),
])
def test_only_verified_artifact_pin_allowed(key, value):
    pin, _, _ = records()
    pin[key] = value
    with pytest.raises(ValueError, match="differs from independently verified"):
        p.validate_pin(pin)


def test_checked_in_pin_is_exact_and_historical_pin_files_preserved():
    assert json.loads((ROOT / p.PIN_PATH).read_text()) == p.VERIFIED_PIN
    assert json.loads((ROOT / "docs/v042-code79-candidate-artifact.json").read_text()) == p.CODE79_PIN
    assert json.loads((ROOT / "docs/v042-code80-candidate-artifact.json").read_text()) == p.CODE80_PIN
    assert json.loads((ROOT / "docs/v042-code81-candidate-artifact.json").read_text()) == p.CODE81_PIN
    assert json.loads((ROOT / "docs/v042-voice-parity-candidate-artifact.json").read_text()) == p.CODE78_PIN
    assert json.loads((ROOT / "docs/v042-candidate-artifact.json").read_text())["artifact_id"] == p.OLD_ARTIFACT_ID


@pytest.mark.parametrize("wrong_tree", [None, p.HEAD+"^{tree}", p.HEAD+":android-native", "HEAD:android-native"])
def test_source_tree_is_exact_and_built_commit_is_ancestor(monkeypatch, wrong_tree):
    calls=[]
    def command(*args, root):
        calls.append(args)
        if args[:3] == ("git", "merge-base", "--is-ancestor"):
            assert args[3:] == (p.HEAD, "HEAD")
            return ""
        assert args[:2] == ("git", "rev-parse")
        if args[2] == wrong_tree:
            return "0"*40
        return p.BUILT_TREE if args[2] == p.HEAD+"^{tree}" else p.ANDROID_TREE
    monkeypatch.setattr(p, "command", command)
    if wrong_tree is None:
        p.verify_candidate_source(ROOT)
    else:
        with pytest.raises(ValueError, match="tree differs|source differs"):
            p.verify_candidate_source(ROOT)
    assert calls[0] == ("git", "merge-base", "--is-ancestor", p.HEAD, "HEAD")


def test_revised_loader_requires_new_pin_and_seed_digest(monkeypatch, tmp_path):
    monkeypatch.setattr(p, "RUN", 123)
    monkeypatch.setattr(p, "HEAD", "d"*40)
    (tmp_path / p.PIN_PATH).parent.mkdir(parents=True)
    (tmp_path / p.SEED_PATH).parent.mkdir(parents=True)
    pin, _, _ = records()
    old_pin = tmp_path / "docs/v042-candidate-artifact.json"
    old_pin.write_text(json.dumps(pin))
    (tmp_path / "docs/v042-voice-parity-candidate-artifact.json").write_text(json.dumps(p.CODE78_PIN))
    (tmp_path / "docs/v042-code79-candidate-artifact.json").write_text(json.dumps(p.CODE79_PIN))
    (tmp_path / "docs/v042-code80-candidate-artifact.json").write_text(json.dumps(p.CODE80_PIN))
    (tmp_path / "docs/v042-code81-candidate-artifact.json").write_text(json.dumps(p.CODE81_PIN))
    with pytest.raises(FileNotFoundError):
        p.load_candidate_materials(tmp_path)
    (tmp_path / p.PIN_PATH).write_text(json.dumps(pin))
    seed = dict(version=p.TAG[1:], apk_name=p.APK, size=pin["apk_size"], sha256=p.OLD_APK_SHA256)
    (tmp_path / p.SEED_PATH).write_text(json.dumps(seed))
    with pytest.raises(ValueError, match="seed does not match"):
        p.load_candidate_materials(tmp_path)
    seed["sha256"] = pin["apk_sha256"]
    (tmp_path / p.SEED_PATH).write_text(json.dumps(seed))
    with pytest.raises(ValueError, match="signature missing"):
        p.load_candidate_materials(tmp_path)


def test_production_guard_refuses_missing_revision_or_stale_runtime(monkeypatch, tmp_path):
    monkeypatch.setattr(p, "RUN", None)
    assert gate.check_v042_candidate_materials(str(tmp_path), runtime=False)[0] is False
    assert gate.check_v042_candidate_materials(str(tmp_path), runtime=True)[0] is False
    pin, _, _ = records()
    seed = dict(version=p.TAG[1:], apk_name=p.APK, size=pin["apk_size"],
                sha256=pin["apk_sha256"])
    monkeypatch.setattr(p, "load_candidate_materials", lambda root: (pin, seed))
    monkeypatch.setattr(p, "verify_candidate_source", lambda root: None)
    signed = []
    monkeypatch.setattr(p, "verify_signature", lambda manifest: signed.append(manifest))
    # Before deployment the older runtime announcement is expected; this is
    # strictly a check of the revised checkout pin/seed and source.
    assert gate.check_v042_candidate_materials(str(tmp_path), runtime=False)[0] is True
    old = dict(seed, sha256=p.OLD_APK_SHA256)
    monkeypatch.setattr(gate, "load_announcement", lambda root: (old, "", "test"))
    assert gate.check_v042_candidate_materials(str(tmp_path), runtime=True)[0] is False
    assert signed == []
    monkeypatch.setattr(gate, "load_announcement", lambda root: (seed, "", "test"))
    assert gate.check_v042_candidate_materials(str(tmp_path), runtime=True)[0] is True
    assert signed == [seed]


def test_missing_revised_pin_cannot_pass_pre_build_entrypoint(monkeypatch, capsys):
    monkeypatch.setattr(p, "RUN", None)
    monkeypatch.setattr(gate, "check_build_provenance", lambda *args: (True, "ok", "synthetic"))
    assert gate.main(["--expect", "v0.42.0", "--pre-build"]) != 0
    assert "v042-candidate-unverified" in capsys.readouterr().out


def test_code80_signed_seed_cannot_pass_code82_binding():
    pin, _, _ = records()
    old_seed = dict(version=p.TAG[1:], apk_name=p.APK, size=p.CODE80_PIN["apk_size"],
                    sha256=p.CODE80_PIN["apk_sha256"])
    with pytest.raises(ValueError, match="seed does not match verified code82 pin"):
        p.require_seed_binding(pin, old_seed)


def test_code81_signed_seed_cannot_pass_code82_binding():
    pin, _, _ = records()
    old_seed = dict(version=p.TAG[1:], apk_name=p.APK, size=p.CODE81_PIN["apk_size"],
                    sha256=p.CODE81_PIN["apk_sha256"])
    with pytest.raises(ValueError, match="seed does not match verified code82 pin"):
        p.require_seed_binding(pin, old_seed)


def test_missing_raw_run_attempt_cannot_promote():
    pin, run, artifact = records()
    del run["run_attempt"]
    with pytest.raises(ValueError, match="run/attempt mismatch"):
        p.verify_metadata(pin, run, artifact)
