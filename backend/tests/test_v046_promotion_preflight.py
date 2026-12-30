"""Synthetic offline checks; no real APK, credentials or remote write."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import preflight_v046_promotion as gate


def run(id_, source, **extra):
    row = dict(id=id_, run_attempt=1, head_branch=gate.lane.BRANCH if source == gate.CANDIDATE else gate.FINAL_BRANCH,
               head_sha=source["commit"], event="push", status="completed", conclusion="success",
               repository={"id": gate.lane.OFFICIAL_REPO_ID, "full_name": gate.old.REPO},
               head_repository={"id": gate.lane.OFFICIAL_REPO_ID, "full_name": gate.old.REPO})
    row.update(extra)
    return row


def jobs(row, name, steps):
    return {"total_count": 1, "jobs": [dict(name=name, run_id=row["id"], head_sha=row["head_sha"],
        status="completed", conclusion="success", steps=[
            dict(name=n, status="completed", conclusion=outcome) for n, outcome in steps.items()])]}


def ci(source, paths, start=10):
    out = []
    for i, path in enumerate(sorted(paths), start):
        wid, name, job, steps = gate.lane.CI_WORKFLOWS[path]
        row = run(i, source, workflow_id=wid, path=path, name=name)
        out.append({"run": row, "jobs": jobs(row, job, {s: "success" for s in steps})})
    return out


def pin(apk=b"SYNTHETIC-NOT-APK"):
    return dict(head_sha=gate.CANDIDATE["commit"], built_tree=gate.CANDIDATE["tree"],
                android_tree=gate.CANDIDATE["android_tree"], run_id=101, run_attempt=1,
                artifact_id=102, archive_size=1, archive_sha256="a"*64,
                apk_size=len(apk), apk_sha256=hashlib.sha256(apk).hexdigest())


def manifest(p):
    return dict(version=gate.VERSION, apk_name=gate.APK, size=p["apk_size"], sha256=p["apk_sha256"],
                url="https://ai.fenever.xyz/site/android.apk", changelog=gate.TAG, signature="SYNTHETIC")


def signing(p):
    observations = []
    for id_, outcome in ((100, "skipped"), (101, "success")):
        row = run(id_, gate.CANDIDATE, workflow_id=gate.old.WORKFLOW_ID, path=gate.old.WORKFLOW,
                  event="workflow_dispatch", created_at=f"2026-12-30T0{id_ - 99}:00:00Z",
                  updated_at=f"2026-12-30T0{id_ - 99}:30:00Z")
        required = {"Verify code86 dispatch and authoritative CI": "success"}
        required.update({name: outcome for name in gate.SIGN_STEPS})
        observations.append({"run": row, "jobs": jobs(row, "code86_candidate", required)})
    artifact = dict(id=p["artifact_id"],name=gate.ARTIFACT,expired=False,
        size_in_bytes=p["archive_size"],digest="sha256:"+p["archive_sha256"],
        workflow_run=dict(id=p["run_id"],head_sha=gate.CANDIDATE["commit"],head_branch=gate.lane.BRANCH,
        repository_id=gate.lane.OFFICIAL_REPO_ID,head_repository_id=gate.lane.OFFICIAL_REPO_ID))
    return (*observations, artifact)


class MetadataTests(unittest.TestCase):
    def test_exact_candidate_ci_and_mutations(self):
        good = ci(gate.CANDIDATE,gate.CANDIDATE_CI)
        self.assertEqual(len(gate.verify_ci_snapshot(gate.CANDIDATE,good,gate.CANDIDATE_CI)),6)
        changes = [
            lambda r:r.pop(),lambda r:r.__setitem__(1,deepcopy(r[0])),
            lambda r:r[0]["run"].__setitem__("head_sha","f"*40),
            lambda r:r[0]["run"].__setitem__("head_branch","main"),
            lambda r:r[0]["run"].__setitem__("workflow_id",1),
            lambda r:r[0]["run"].__setitem__("run_attempt",True),
            lambda r:r[0]["run"].__setitem__("conclusion","failure"),
            lambda r:r[0]["run"]["repository"].__setitem__("id",3),
            lambda r:r[0]["jobs"].__setitem__("total_count",2),
            lambda r:r[0]["jobs"]["jobs"][0]["steps"][0].__setitem__("conclusion","skipped")]
        for i, change in enumerate(changes):
            with self.subTest(i=i):
                bad=deepcopy(good); change(bad)
                with self.assertRaises(ValueError): gate.verify_ci_snapshot(gate.CANDIDATE,bad,gate.CANDIDATE_CI)

    def test_verify_only_and_signing_are_distinct(self):
        p=pin(); good=signing(p)
        self.assertEqual(gate.verify_signing_snapshot(p,*good),{100,101})
        changes=[
            lambda v,s,a:s["run"].__setitem__("run_attempt",2),
            lambda v,s,a:v["run"].__setitem__("updated_at","2026-12-30T03:00:00Z"),
            lambda v,s,a:v["jobs"]["jobs"][0]["steps"][1].__setitem__("conclusion","success"),
            lambda v,s,a:s["jobs"]["jobs"][0]["steps"][-1].__setitem__("conclusion","skipped"),
            lambda v,s,a:a.__setitem__("expired",True),
            lambda v,s,a:a.__setitem__("digest","sha256:"+"b"*64),
            lambda v,s,a:a.__setitem__("size_in_bytes",True),
            lambda v,s,a:a["workflow_run"].__setitem__("head_sha","c"*40),
            lambda v,s,a:a["workflow_run"].__setitem__("repository_id",True)]
        for i, change in enumerate(changes):
            with self.subTest(i=i):
                bad=deepcopy(good); change(*bad)
                with self.assertRaises(ValueError): gate.verify_signing_snapshot(p,*bad)

    def test_pin_and_seed_identity(self):
        p=pin(); m=manifest(p); gate.require_manifest_pin(p,m)
        for key,value in (("version","0.45.0"),("size",True),("sha256","b"*64),
                          ("apk_name","old.apk"),("url","https://example.invalid"),("changelog","v0.45.0")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                gate.require_manifest_pin(p,dict(m,**{key:value}))
        for key,value in (("head_sha","b"*40),("built_tree","b"*40),("android_tree","b"*40),
                          ("run_attempt",2),("artifact_id",True)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                gate.require_manifest_pin(dict(p,**{key:value}),m)


class ArchiveTests(unittest.TestCase):
    def test_zip_calls_real_crypto_interfaces_in_order(self):
        apk=b"SYNTHETIC-NOT-APK"
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); archive=root/"bundle.zip"; p=pin(apk)
            with zipfile.ZipFile(archive,"w") as z:
                z.writestr(gate.APK,apk)
                z.writestr(gate.APK+".sha256",f"{p['apk_sha256']}  {gate.APK}\n")
            p.update(archive_size=archive.stat().st_size,archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest())
            calls=[]
            # Mocks prove call ordering only; no real crypto claim.
            def signed(tag,path,m):
                self.assertEqual((tag,path.read_bytes()),(gate.TAG,apk)); calls.append("manifest")
            def sdk(path):
                self.assertEqual(path.read_bytes(),apk); calls.append("sdk")
            with patch.object(gate,"verify_release_apk",side_effect=signed),patch.object(gate.lane,"sdk_verify",side_effect=sdk):
                gate.verify_archive(archive,root/gate.APK,p,manifest(p))
            self.assertEqual(calls,["manifest","sdk","manifest"])

    def test_extra_member_or_wrong_sidecar_refused(self):
        for extra,sidecar in ((True,True),(False,False)):
            with self.subTest(extra=extra),tempfile.TemporaryDirectory() as folder:
                root=Path(folder); archive=root/"bundle.zip"; apk=b"SYNTHETIC-NOT-APK"; p=pin(apk)
                with zipfile.ZipFile(archive,"w") as z:
                    z.writestr(gate.APK,apk)
                    z.writestr(gate.APK+".sha256",f"{p['apk_sha256']}  {gate.APK}\n" if sidecar else "wrong")
                    if extra:z.writestr("unexpected.txt","bad")
                p.update(archive_size=archive.stat().st_size,archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest())
                with patch.object(gate,"verify_release_apk") as verify:
                    with self.assertRaises(ValueError): gate.verify_archive(archive,root/gate.APK,p,manifest(p))
                    verify.assert_not_called()


class SourceTests(unittest.TestCase):
    def test_real_candidate_ancestry_and_metadata_only(self):
        # Real Git ancestry, synthetic final metadata, no artifact/signature proof.
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/"source"
            subprocess.run(["git","clone","--quiet","--shared","--no-checkout",str(ROOT),str(root)],check=True)
            def git(*args):return subprocess.check_output(["git","-C",str(root),*args],text=True).strip()
            git("checkout","--detach",gate.CANDIDATE["commit"])
            git("config","user.name","Synthetic Fixture");git("config","user.email","fixture@example.invalid")
            p=pin()
            def put(name,text):
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text,encoding="utf-8")
            def edit(name,old,new):
                text=(root/name).read_text(encoding="utf-8");self.assertIn(old,text);put(name,text.replace(old,new))
            put(gate.draft.PIN,json.dumps(p));put(gate.old.SEED,json.dumps(manifest(p)))
            edit(gate.draft.NOTE,"<!-- publication: draft -->\n","")
            edit(gate.draft.NOTE,"候选草稿（未发布、不可安装）。以下改动仍待真机和发布验收。","Synthetic fixture only.")
            edit(gate.old.NATIVE_GUIDE,"0.45.0","0.46.0")
            edit(gate.old.NATIVE_GUIDE,"`versionCode` 为 85","`versionCode` 为 86")
            edit(gate.old.USER_GUIDE,"0.45.0","0.46.0")
            put(gate.old.README,(root/gate.old.README).read_text(encoding="utf-8")+
                "\n**0.46.0**\n- [Synthetic fixture]("+gate.draft.NOTE+")\n")
            put(gate.old.CHANGELOG,gate.gen_changelog.render(gate.gen_changelog.build(str(root))))
            git("add","-f","--",gate.draft.PIN);git("add","-u");git("commit","--quiet","-m","synthetic final")
            def identity():return dict(commit=git("rev-parse","HEAD"),tree=git("rev-parse","HEAD^{tree}"),
                android_tree=git("rev-parse","HEAD:android-native"))
            self.assertEqual(gate.check_final_source(root,identity()),(p,manifest(p)))
            put("backend/app/memory/signals.py","synthetic mutation")
            git("add","-u");git("commit","--quiet","-m","synthetic bad code change")
            with self.assertRaisesRegex(ValueError,"beyond required metadata-only"):
                gate.check_final_source(root,identity())


if __name__=="__main__":
    unittest.main()
