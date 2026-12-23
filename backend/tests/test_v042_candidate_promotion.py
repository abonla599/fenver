"""Promotion must retrieve exact candidate bytes; never silently rebuild or accept other artifacts."""
import hashlib
import sys
from pathlib import Path
import zipfile

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import promote_v042_candidate as p


def records():
    pin = dict(artifact_id=41, run_attempt=1, archive_sha256='a'*64)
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
def test_metadata_is_immutable(which,key,value):
    parts=records(); assert p.verify_metadata(*parts)==100
    parts[which][key]=value
    with pytest.raises(ValueError): p.verify_metadata(*parts)


@pytest.mark.parametrize('fault', [None,'digest','extra','duplicate','link','sidecar','size','signature'])
def test_archive_is_exact_bounded_and_manifest_checked(tmp_path, monkeypatch, fault):
    apk=b'tested apk bytes'; digest=hashlib.sha256(apk).hexdigest()
    manifest={'size':len(apk),'sha256':digest}; archive=tmp_path/'candidate.zip'
    with zipfile.ZipFile(archive,'w') as z:
        if fault=='link':
            info=zipfile.ZipInfo(p.APK);info.create_system=3;info.external_attr=0o120777<<16;z.writestr(info,apk)
        else: z.writestr(p.APK,apk)
        z.writestr(p.APK+'.sha256',f'{digest if fault!="sidecar" else "0"*64}  {p.APK}\n')
        if fault=='extra': z.writestr('../outside',b'z')
        if fault=='duplicate': z.writestr(p.APK,apk)
    pin={'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest()}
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
    badging="package: name='xyz.fenever.assistant.native' versionCode='77' versionName='0.42.0'"
    cert='Verified using v2 scheme (APK Signature Scheme v2): true\nNumber of signers: 1\nSigner #1 certificate SHA-256 digest: '+p.CERT
    p.verify_badging(badging,cert)
    p.verify_badging(badging,cert.replace('Signer #1 certificate','V2 Signer: certificate'))
    for b,c in [(badging.replace("'77'","'76'"),cert),(badging+'\napplication-debuggable',cert),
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
