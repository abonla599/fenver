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
    pin = dict(artifact_id=41, run_attempt=1, archive_sha256='a'*64,
               apk_sha256='c'*64, apk_size=42)
    repo = dict(id=12, full_name=p.REPO)
    run = dict(id=p.RUN, run_attempt=1, head_sha=p.HEAD, head_branch=p.BRANCH,
               workflow_id=370160503, path='.github/workflows/release-apk.yml', event='workflow_dispatch',
               status='completed', conclusion='success', repository=repo, head_repository=repo)
    artifact = dict(id=41, name=p.ARTIFACT, expired=False, digest='sha256:'+'a'*64, size_in_bytes=100,
                    workflow_run=dict(id=p.RUN, head_sha=p.HEAD, head_branch=p.BRANCH,
                                      repository_id=12, head_repository_id=12))
    return pin, run, artifact


@pytest.mark.parametrize('which,key,value', [(1,'head_sha','b'*40),(1,'event','push'),(1,'conclusion','failure'),
    (1,'run_attempt',2),(1,'workflow_id',4),(1,'head_repository',{'full_name':'foreign/repo'}),
    (2,'id',42),(2,'expired',True),(2,'digest','sha256:'+'b'*64),(2,'workflow_run',None),
    (2,'name','debug'),(2,'size_in_bytes',p.MAX_ARCHIVE+1)])
def test_metadata_is_immutable(which,key,value,monkeypatch):
    monkeypatch.setattr(p, "RUN", 123)
    monkeypatch.setattr(p, "HEAD", "d"*40)
    parts=records(); assert p.verify_metadata(*parts)==100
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
    badging="package: name='xyz.fenever.assistant.native' versionCode='78' versionName='0.42.0'"
    cert='Verified using v2 scheme (APK Signature Scheme v2): true\nNumber of signers: 1\nSigner #1 certificate SHA-256 digest: '+p.CERT
    p.verify_badging(badging,cert)
    p.verify_badging(badging,cert.replace('Signer #1 certificate','V2 Signer: certificate'))
    for b,c in [(badging.replace("'78'","'77'"),cert),(badging.replace("'78'","'76'"),cert),(badging+'\napplication-debuggable',cert),
                (badging,cert.replace(p.CERT,'0'*64)),(badging,cert+'\n'+cert.splitlines()[-1])]:
        with pytest.raises(ValueError): p.verify_badging(b,c)


def test_only_exact_tag_skips_rebuild_and_promotes_before_standard_verification():
    workflow=yaml.safe_load((ROOT/'.github/workflows/release-apk.yml').read_text())
    steps=[step for step in workflow['jobs']['release']['steps'] if 'name' in step]
    named={s['name']:s for s in steps}; names=list(named)
    guard="github.ref != 'refs/tags/v0.42.0'"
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
    assert "revised code78 candidate run not verified" in capsys.readouterr().err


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


def test_revised_loader_requires_new_pin_and_seed_digest(monkeypatch, tmp_path):
    monkeypatch.setattr(p, "RUN", 123)
    monkeypatch.setattr(p, "HEAD", "d"*40)
    (tmp_path / p.PIN_PATH).parent.mkdir(parents=True)
    (tmp_path / p.SEED_PATH).parent.mkdir(parents=True)
    pin, _, _ = records()
    old_pin = tmp_path / "docs/v042-candidate-artifact.json"
    old_pin.write_text(json.dumps(pin))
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
