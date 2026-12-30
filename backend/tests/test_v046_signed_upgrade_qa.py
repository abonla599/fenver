"""Synthetic contract tests; no emulator, GitHub access or deployment."""
from contextlib import redirect_stdout, redirect_stderr
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import call, patch
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import v046_signed_upgrade_qa as qa


def badging(identity=qa.NEW, extra=""):
    return (f"package: name='{qa.PACKAGE}' versionCode='{identity['code']}' "
            f"versionName='{identity['version']}'\n" + extra)


CERTS = ("Verified using v2 scheme (APK Signature Scheme v2): true\n"
         "Number of signers: 1\nSigner #1 certificate SHA-256 digest: " + qa.CERT + "\n")


def package_dump(identity, granted=False, uid=10234, first="2026-12-30 01:00:00"):
    return f"""Packages:
  Package [{qa.PACKAGE}] (4b02ce0):
    userId={uid}
    codePath=/data/app/~~abc/xyz.fenever.assistant.native-abc
    versionCode={identity['code']} minSdk=26 targetSdk=35
    versionName={identity['version']}
    User 0: ceDataInode=123 installed=true hidden=false suspended=false stopped=true
      firstInstallTime={first}
      runtime permissions:
        {qa.PERMISSION}: granted={str(granted).lower()}, flags=[ USER_SET ]
    User 10: installed=false
      runtime permissions:
        {qa.PERMISSION}: granted=true, flags=[ USER_SET ]

Queries:
"""


def record():
    return dict(id=qa.RUN, run_attempt=1, created_at="2026-12-30T06:30:59Z",
                updated_at="2026-12-30T06:35:14Z", head_branch=qa.SIGN_BRANCH, head_sha=qa.BASE,
                event="workflow_dispatch", path=qa.SIGN_WORKFLOW, workflow_id=370160503,
                status="completed", conclusion="success", repository=dict(id=qa.RID, full_name=qa.REPO),
                head_repository=dict(id=qa.RID, full_name=qa.REPO))


def artifact():
    return dict(id=qa.ARTIFACT, expired=False, name="fenver-0.46.0-code86-signed-candidate",
                size_in_bytes=qa.ARCHIVE_SIZE, digest="sha256:" + qa.ARCHIVE_SHA,
                workflow_run=dict(id=qa.RUN, head_sha=qa.BASE, head_branch=qa.SIGN_BRANCH,
                                  repository_id=qa.RID, head_repository_id=qa.RID))


def release():
    return dict(id=qa.OLD_RELEASE, target_commitish=qa.OLD_SOURCE, tag_name="v0.45.0",
                draft=False, prerelease=False, published_at="2026-12-28T11:06:17Z",
                assets=[dict(id=qa.OLD_ASSET, name=qa.OLD["name"], state="uploaded", size=qa.OLD["size"],
                             digest="sha256:" + qa.OLD["sha"],
                             browser_download_url=f"https://github.com/{qa.REPO}/releases/download/v0.45.0/{qa.OLD['name']}")])


class Contracts(unittest.TestCase):
    def test_source_context_and_no_publisher(self):
        ref = "refs/heads/" + qa.BRANCH
        head = "a"*40
        env = dict(GITHUB_REPOSITORY=qa.REPO, GITHUB_REPOSITORY_ID=str(qa.RID), GITHUB_EVENT_NAME="push",
                   GITHUB_REF=ref, GITHUB_REF_TYPE="branch", GITHUB_REF_NAME=qa.BRANCH,
                   GITHUB_SHA=head, GITHUB_WORKFLOW_SHA=head, GITHUB_WORKFLOW_REF=f"{qa.REPO}/{qa.WORKFLOW}@{ref}",
                   GITHUB_SERVER_URL="https://github.com", GITHUB_API_URL="https://api.github.com",
                   GITHUB_RUN_ATTEMPT="1")
        self.assertEqual(qa.context(env), head)
        for key, val in (("GITHUB_REF", "refs/tags/v0.46.0"), ("GITHUB_REF", "refs/heads/main"),
                         ("GITHUB_EVENT_NAME", "pull_request"), ("GITHUB_RUN_ATTEMPT", "2"),
                         ("GITHUB_REPOSITORY_ID", "1"), ("GITHUB_WORKFLOW_SHA", "b"*40)):
            with self.subTest(key=key, value=val), self.assertRaises(ValueError):
                qa.context(dict(env, **{key:val}))
        workflow=(ROOT/qa.WORKFLOW).read_text()
        self.assertIn("contents: read\n  actions: read", workflow)
        self.assertNotIn("contents: write", workflow)
        self.assertNotIn("secrets.", workflow)
        self.assertIn("persist-credentials: false", workflow)
        self.assertIn("sudo unshare --net", workflow)
        self.assertIn("env -i", workflow)
        self.assertIn("refs/heads/"+qa.BRANCH, workflow)

    def test_combined_checkout_pins_final_separately_from_signed_candidate(self):
        self.assertNotEqual(qa.BASE,qa.QA_BASE)
        self.assertEqual(qa.BASE,"9cdf54f30c1ea40535c4ed23a824037c501f21dd")
        self.assertEqual(qa.TREE,"9d6d531f3504aa1f5eec1a32748b068b73f7008c")
        self.assertEqual(qa.QA_BASE,"1dbc79cb74a9f661f0071feebf0d47b56712d736")
        self.assertEqual(qa.QA_TREE,"316713299d7b9e935014a02a21f9fde6678f3176")
        self.assertEqual(qa.QA_FAILED,"94312db9b9e58a03ee74fe6126507667b04854b4")
        self.assertEqual(qa.QA_FAILED_TREE,"94312eb887444cc632fbf83eb2b7c68646ea4ca1")
        self.assertEqual(qa.CORRECTION_PATHS,{qa.WORKFLOW,"tools/v046_signed_upgrade_qa.py",
                                             "backend/tests/test_v046_signed_upgrade_qa.py"})
        head="a"*40
        exact={
            ("git","rev-parse","HEAD"):head,
            ("git","rev-parse",qa.BASE+"^{tree}"):qa.TREE,
            ("git","rev-parse",qa.QA_BASE+"^{tree}"):qa.QA_TREE,
            ("git","rev-parse",qa.QA_FAILED+"^{tree}"):qa.QA_FAILED_TREE,
            ("git","status","--porcelain"):"",
            ("git","merge-base",qa.BASE,qa.QA_BASE):qa.BASE,
            ("git","rev-list","--parents","-n","1",qa.QA_FAILED):f"{qa.QA_FAILED} {qa.QA_BASE}\n",
            ("git","rev-list","--parents","-n","1",head):f"{head} {qa.QA_FAILED}\n",
            ("git","diff","--name-only","--no-renames",qa.QA_FAILED,head):
                "\n".join(sorted(qa.CORRECTION_PATHS))+"\n",
            ("git","diff","--name-only","--no-renames",qa.QA_BASE,qa.QA_FAILED):
                "\n".join(sorted(qa.QA_PATHS))+"\n",
            ("git","diff","--name-only","--no-renames",qa.QA_BASE,head):
                "\n".join(sorted(qa.QA_PATHS))+"\n",
            ("git","show",qa.QA_FAILED+":"+qa.WORKFLOW):
                (ROOT/qa.WORKFLOW).read_text().replace(qa.BRANCH,qa.WINDOWS_BRANCH),
        }
        with patch.object(qa,"run",side_effect=lambda *args:exact[args]):
            qa.verify_source(head)
        for key,bad in (
            (("git","rev-parse",qa.QA_BASE+"^{tree}"),"0"*40),
            (("git","rev-parse",qa.BASE+"^{tree}"),"0"*40),
            (("git","rev-parse",qa.QA_FAILED+"^{tree}"),"0"*40),
            (("git","merge-base",qa.BASE,qa.QA_BASE),"0"*40),
            (("git","rev-list","--parents","-n","1",qa.QA_FAILED),f"{qa.QA_FAILED} {qa.BASE}"),
            (("git","rev-list","--parents","-n","1",qa.QA_FAILED),f"{qa.QA_FAILED} {qa.QA_BASE} {'b'*40}"),
            (("git","rev-list","--parents","-n","1",head),f"{head} {qa.QA_FAILED} {'b'*40}"),
            (("git","rev-list","--parents","-n","1",head),f"{head} {qa.QA_BASE}"),
            (("git","rev-list","--parents","-n","1",head),f"{head} {qa.BASE}"),
            (("git","diff","--name-only","--no-renames",qa.QA_FAILED,head),
             "\n".join(sorted(qa.CORRECTION_PATHS|{qa.WINDOWS_WORKFLOW}))),
            (("git","diff","--name-only","--no-renames",qa.QA_FAILED,head),
             "tools/v046_signed_upgrade_qa.py"),
            (("git","diff","--name-only","--no-renames",qa.QA_BASE,qa.QA_FAILED),
             "\n".join(sorted(qa.QA_PATHS-{qa.WINDOWS_WORKFLOW}))),
            (("git","status","--porcelain")," M backend/app/main.py"),
            (("git","show",qa.QA_FAILED+":"+qa.WORKFLOW),
             exact[("git","show",qa.QA_FAILED+":"+qa.WORKFLOW)].replace("contents: read","contents: write")),
            (("git","diff","--name-only","--no-renames",qa.QA_BASE,head),
             exact[("git","diff","--name-only","--no-renames",qa.QA_BASE,head)]+"backend/app/main.py\n"),
            (("git","diff","--name-only","--no-renames",qa.QA_BASE,head),
             "\n".join(sorted(qa.QA_PATHS-{qa.WINDOWS_WORKFLOW}))),
        ):
            with self.subTest(key=key), patch.object(qa,"run",side_effect=lambda *args:{**exact,key:bad}[args]):
                with self.assertRaises(ValueError):
                    qa.verify_source(head)

    def test_original_windows_context_shares_frozen_initial_gate_without_artifact_api(self):
        ref="refs/heads/"+qa.WINDOWS_BRANCH
        head=qa.QA_FAILED
        env=dict(GITHUB_REPOSITORY=qa.REPO,GITHUB_REPOSITORY_ID=str(qa.RID),GITHUB_EVENT_NAME="push",
                 GITHUB_REF=ref,GITHUB_REF_TYPE="branch",GITHUB_REF_NAME=qa.WINDOWS_BRANCH,GITHUB_SHA=head,
                 GITHUB_WORKFLOW_SHA=head,GITHUB_WORKFLOW_REF=f"{qa.REPO}/{qa.WINDOWS_WORKFLOW}@{ref}",
                 GITHUB_SERVER_URL="https://github.com",GITHUB_API_URL="https://api.github.com",
                 GITHUB_RUN_ATTEMPT="1",RUNNER_ENVIRONMENT="github-hosted",RUNNER_OS="Windows",
                 ImageOS="win22",GITHUB_ACTIONS="true")
        with patch.object(qa,"verify_initial_source") as verify,patch.object(qa,"api") as api:
            qa.verify_windows_checkout(env)
            verify.assert_called_once_with(head)
            api.assert_not_called()
        for key,bad in (("GITHUB_WORKFLOW_REF",f"{qa.REPO}/{qa.WORKFLOW}@{ref}"),
                        ("RUNNER_ENVIRONMENT","self-hosted"),("RUNNER_OS","Linux"),
                        ("ImageOS","win25"),("GITHUB_RUN_ATTEMPT","2"),("GITHUB_REF","refs/heads/main"),
                        ("GITHUB_REF","refs/heads/"+qa.BRANCH)):
            with self.subTest(key=key), patch.object(qa,"verify_initial_source") as verify,patch.object(qa,"api") as api:
                with self.assertRaises(ValueError):
                    qa.verify_windows_checkout(dict(env,**{key:bad}))
                verify.assert_not_called()
                api.assert_not_called()

    def test_windows_source_gate_retains_exact_direct_parent_and_scope(self):
        head=qa.QA_FAILED
        exact={
            ("git","rev-parse","HEAD"):head,
            ("git","status","--porcelain"):"",
            ("git","rev-parse",qa.BASE+"^{tree}"):qa.TREE,
            ("git","rev-parse",qa.QA_BASE+"^{tree}"):qa.QA_TREE,
            ("git","rev-parse",qa.QA_FAILED+"^{tree}"):qa.QA_FAILED_TREE,
            ("git","merge-base",qa.BASE,qa.QA_BASE):qa.BASE,
            ("git","rev-list","--parents","-n","1",qa.QA_FAILED):f"{qa.QA_FAILED} {qa.QA_BASE}\n",
            ("git","diff","--name-only","--no-renames",qa.QA_BASE,qa.QA_FAILED):
                "\n".join(sorted(qa.QA_PATHS))+"\n",
        }
        with patch.object(qa,"run",side_effect=lambda *args:exact[args]):
            qa.verify_initial_source(head)
            with self.assertRaises(ValueError):
                qa.verify_initial_source("a"*40)
        for key,bad in (
            (("git","rev-parse","HEAD"),"a"*40),
            (("git","status","--porcelain")," M backend/app/main.py"),
            (("git","rev-parse",qa.QA_FAILED+"^{tree}"),"0"*40),
            (("git","rev-list","--parents","-n","1",qa.QA_FAILED),f"{qa.QA_FAILED} {qa.BASE}"),
            (("git","diff","--name-only","--no-renames",qa.QA_BASE,qa.QA_FAILED),
             "\n".join(sorted(qa.QA_PATHS|{"backend/app/main.py"}))),
        ):
            with self.subTest(key=key), patch.object(qa,"run",side_effect=lambda *args:{**exact,key:bad}[args]):
                with self.assertRaises(ValueError):
                    qa.verify_initial_source(head)

    def test_separate_branch_triggers_preserve_original_windows_workflow(self):
        import yaml
        self.assertNotEqual(qa.BRANCH,qa.WINDOWS_BRANCH)
        android=(ROOT/qa.WORKFLOW).read_text(encoding="utf-8")
        windows=(ROOT/qa.WINDOWS_WORKFLOW).read_text(encoding="utf-8")
        a=yaml.load(android,Loader=yaml.BaseLoader)
        w=yaml.load(windows,Loader=yaml.BaseLoader)
        self.assertEqual(a["on"],{"push":{"branches":[qa.BRANCH]}})
        self.assertEqual(w["on"],{"push":{"branches":[qa.WINDOWS_BRANCH]}})
        self.assertIn("refs/heads/"+qa.BRANCH,a["jobs"]["signed-upgrade"]["if"])
        self.assertNotIn(qa.WINDOWS_BRANCH,a["jobs"]["signed-upgrade"]["if"])
        self.assertIn("refs/heads/"+qa.WINDOWS_BRANCH,w["jobs"]["windows-real-lifecycle"]["if"])
        self.assertNotIn(qa.BRANCH,w["jobs"]["windows-real-lifecycle"]["if"])
        self.assertEqual(windows,qa.run("git","show",qa.QA_FAILED+":"+qa.WINDOWS_WORKFLOW))
        original=qa.run("git","show",qa.QA_FAILED+":"+qa.WORKFLOW)
        self.assertEqual(original.count(qa.WINDOWS_BRANCH),2)
        self.assertEqual(android,original.replace(qa.WINDOWS_BRANCH,qa.BRANCH))

    def test_official_origins_only(self):
        qa.verify_origin(record(), artifact())
        self.assertEqual(qa.old_asset(release()), qa.OLD_ASSET)
        for key, bad in (("id", 22), ("head_sha","0"*40), ("head_branch","wrong"), ("run_attempt",2),
                         ("conclusion","failure"), ("path","other")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                qa.verify_origin(dict(record(), **{key:bad}), artifact())
        for key, bad in (("digest","sha256:"+"0"*64), ("expired",True), ("size_in_bytes",1), ("id",1)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                qa.verify_origin(record(), dict(artifact(), **{key:bad}))
        wrong=artifact()
        wrong["workflow_run"]["head_repository_id"]=99
        with self.assertRaises(ValueError):
            qa.verify_origin(record(), wrong)
        for key, bad in (("draft",True), ("tag_name","v0.46.0"), ("prerelease",True),
                         ("id",9), ("target_commitish","0"*40)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                qa.old_asset(dict(release(), **{key:bad}))
        wrong=release()
        wrong["assets"][0]["browser_download_url"]="https://other.invalid/a.apk"
        with self.assertRaises(ValueError):
            qa.old_asset(wrong)

    def test_current_release_and_signing_steps_fail_closed(self):
        def jobs(rid, signing):
            steps = []
            for name in ("Verify code86 dispatch and authoritative CI",
                         "Build exact code86 candidate with existing signing key",
                         "Recheck and stage official code86 candidate", "Upload code86 candidate only"):
                steps.append(dict(name=name, status="completed",
                                  conclusion="success" if signing or name.startswith("Verify") else "skipped"))
            job=dict(name="code86_candidate", id=qa.SIGNING_JOB_IDS[rid], run_id=rid, run_attempt=1,
                     head_sha=qa.BASE, status="completed",
                     conclusion="success", steps=steps)
            return dict(total_count=1,jobs=[job])
        responses={
            "commits/v0.45.0":{"sha":qa.OLD_SOURCE},
            "releases/tags/v0.45.0":release(),"releases/latest":release(),
            f"actions/runs/{qa.VERIFY_RUN}":dict(record(),id=qa.VERIFY_RUN,updated_at="2026-12-30T06:30:30Z"),
            f"actions/runs/{qa.RUN}":record(),
            f"actions/artifacts/{qa.ARTIFACT}":artifact(),
            f"actions/runs/{qa.VERIFY_RUN}/jobs?filter=latest&per_page=100":jobs(qa.VERIFY_RUN,False),
            f"actions/runs/{qa.RUN}/jobs?filter=latest&per_page=100":jobs(qa.RUN,True),
        }
        with patch.object(qa,"api",side_effect=responses.__getitem__):
            self.assertEqual(qa.current_old(),qa.OLD_ASSET)
            qa.current_new()
        for key,bad in (
            ("commits/v0.45.0",{"sha":"0"*40}),
            ("releases/latest",dict(release(),tag_name="v0.46.0")),
            ("releases/tags/v0.45.0",dict(release(),assets=[dict(release()["assets"][0],digest=None)])),
        ):
            with patch.object(qa,"api",side_effect=dict(responses,**{key:bad}).__getitem__),self.assertRaises(ValueError):
                qa.current_old()
        verify_key=f"actions/runs/{qa.VERIFY_RUN}"
        with patch.object(qa,"api",side_effect=dict(responses,**{
            verify_key:dict(responses[verify_key],updated_at="2026-12-30T07:00:00Z")}).__getitem__),self.assertRaises(ValueError):
            qa.current_new()
        for rid,signing in ((qa.VERIFY_RUN,False),(qa.RUN,True)):
            key=f"actions/runs/{rid}/jobs?filter=latest&per_page=100"
            bad=jobs(rid,signing)
            bad["jobs"][0]["steps"][1]["conclusion"]="failure"
            with patch.object(qa,"api",side_effect=dict(responses,**{key:bad}).__getitem__),self.assertRaises(ValueError):
                qa.current_new()
            bad=jobs(rid,signing)
            bad["total_count"]=2
            with patch.object(qa,"api",side_effect=dict(responses,**{key:bad}).__getitem__),self.assertRaises(ValueError):
                qa.current_new()
            for field,value in (("id",123),("run_attempt",2)):
                bad=jobs(rid,signing)
                bad["jobs"][0][field]=value
                with patch.object(qa,"api",side_effect=dict(responses,**{key:bad}).__getitem__),self.assertRaises(ValueError):
                    qa.current_new()

    def test_badging_and_cert_exact(self):
        for identity in (qa.OLD, qa.NEW):
            qa.verify_badging(badging(identity), CERTS, identity)
        for b,c in ((badging(qa.OLD), CERTS), (badging(extra="application-debuggable\n"), CERTS),
                    (badging().replace("versionCode='86'","versionCode='86' versionCode='1'"), CERTS),
                    (badging(), CERTS.replace("true","false")),
                    (badging(), CERTS.replace(qa.CERT,"0"*64)),
                    (badging(), CERTS.replace("signers: 1","signers: 2"))):
            with self.subTest(b=b,c=c), self.assertRaises(ValueError):
                qa.verify_badging(b,c,qa.NEW)

    def test_file_and_archive_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"fixture"
            path.write_bytes(b"test")
            digest=hashlib.sha256(b"test").hexdigest()
            qa.exact_file(path,4,digest)
            with self.assertRaises(ValueError):
                qa.exact_file(path,4,"0"*64)
            with self.assertRaises(ValueError):
                qa.exact_file(path,5,digest)
            link=Path(d)/"link";link.symlink_to(path)
            with self.assertRaises(ValueError):
                qa.exact_file(link,4,digest)
            # Archive mutations with exact synthetic hashes do not bypass member policy.
            apk=b"synthetic"
            pin=dict(qa.NEW,size=len(apk),sha=hashlib.sha256(apk).hexdigest())
            def fixture(extra=False, wrong_side=False):
                archive=io.BytesIO()
                with zipfile.ZipFile(archive,"w") as z:
                    z.writestr(pin["name"],apk)
                    z.writestr(pin["name"]+".sha256",("0"*64 if wrong_side else pin["sha"])+"  "+pin["name"]+"\n")
                    if extra:
                        z.writestr("../escape","bad")
                return archive.getvalue()
            for extra,wrong_side in ((False,False),(True,False),(False,True)):
                data=fixture(extra,wrong_side)
                source=Path(d)/("archive-"+str(extra)+str(wrong_side));source.write_bytes(data)
                dest=Path(d)/("apk-"+str(extra)+str(wrong_side))
                with patch.object(qa,"NEW",pin),patch.object(qa,"ARCHIVE_SHA",hashlib.sha256(data).hexdigest()),\
                     patch.object(qa,"ARCHIVE_SIZE",len(data)):
                    if extra or wrong_side:
                        with self.assertRaises(ValueError):
                            qa.extract_new(source,dest)
                        self.assertFalse(dest.exists())
                    else:
                        qa.extract_new(source,dest)
                        self.assertEqual(dest.read_bytes(),apk)

    def test_download_media_type_is_exact_for_each_pinned_endpoint(self):
        old_path=f"releases/assets/{qa.OLD_ASSET}"
        new_path=f"actions/artifacts/{qa.ARTIFACT}/zip"
        dest=Path("/synthetic/pinned")
        prefix=["gh","api","--hostname","github.com","--method","GET","-H"]
        with patch.object(qa,"download_bounded") as download:
            qa.download_asset(old_path,dest,qa.OLD["size"])
            qa.download_asset(new_path,dest,qa.ARCHIVE_SIZE)
            self.assertEqual(download.call_args_list,[
                call(prefix+["Accept: application/octet-stream",f"repos/{qa.REPO}/{old_path}"],
                     dest,qa.OLD["size"],root=qa.ROOT),
                call(prefix+["Accept: application/vnd.github+json",f"repos/{qa.REPO}/{new_path}"],
                     dest,qa.ARCHIVE_SIZE,root=qa.ROOT),
            ])
            download.reset_mock()
            for path,size in ((old_path,qa.ARCHIVE_SIZE),(new_path,qa.OLD["size"]),
                              ("actions/artifacts/1/zip",qa.ARCHIVE_SIZE),
                              ("https://other.invalid/download",qa.ARCHIVE_SIZE)):
                with self.subTest(path=path),self.assertRaises(ValueError):
                    qa.download_asset(path,dest,size)
            download.assert_not_called()

    def test_fetch_media_type_refusal_stops_before_install_and_logs_only_stage(self):
        # Simulated HTTP failure has a deliberately sensitive-looking detail.
        # The static diagnostic must not echo it, and must not retry.
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()) as out, \
             redirect_stderr(io.StringIO()) as err, patch.object(qa,"verify_checkout"), \
             patch.object(qa,"current_old",return_value=qa.OLD_ASSET) as old, \
             patch.object(qa,"current_new") as new, \
             patch.object(qa,"download_bounded",side_effect=[None,ValueError("private signed URL: token-example")]) as download, \
             patch.object(qa,"extract_new") as extract, patch.object(qa,"verify_apk") as verify, \
             patch.object(qa,"exercise") as exercise:
            self.assertEqual(qa.main(["fetch",str(Path(tmp)/"apk-dir")]),1)
            self.assertEqual(download.call_count,2)
            self.assertEqual(old.call_count,1)
            self.assertEqual(new.call_count,1)
            extract.assert_not_called()
            verify.assert_not_called()
            exercise.assert_not_called()
            self.assertIn("SIGNED-UPGRADE-QA=PASS:old-release-download",out.getvalue())
            self.assertIn("SIGNED-UPGRADE-QA=START:new-actions-zip-download",out.getvalue())
            self.assertIn("SIGNED-UPGRADE-QA=FAIL:new-actions-zip-download",err.getvalue())
            self.assertNotIn("SIGNED-UPGRADE-QA=PASS:new-actions-zip-download",out.getvalue())
            self.assertNotIn("token-example",out.getvalue()+err.getvalue())
            self.assertNotIn("private signed URL",out.getvalue()+err.getvalue())

    def test_user_zero_permission_and_identity(self):
        before=qa.parse_dump(package_dump(qa.OLD, True),qa.OLD,True)
        after=qa.parse_dump(package_dump(qa.NEW, True),qa.NEW,True)
        qa.continuity(before,after)
        qa.parse_dump(package_dump(qa.OLD,False),qa.OLD,False)
        for altered in (package_dump(qa.OLD,False), package_dump(qa.NEW,True),
                        package_dump(qa.OLD,True).replace("installed=true","installed=false"),
                        package_dump(qa.OLD,True).replace("versionCode=85","versionCode=85\n    versionCode=85"),
                        package_dump(qa.OLD,True).replace("firstInstallTime","notFirstInstallTime")):
            with self.subTest(altered=altered),self.assertRaises(ValueError):
                qa.parse_dump(altered,qa.OLD,True)
        for bad in (dict(after,uid="12345"),dict(after,first_install_time="2026-12-30 02:00:00"),
                    dict(after,granted=False),dict(after,code=85)):
            with self.assertRaises(ValueError):
                qa.continuity(before,bad)

    def test_installed_apk_path_and_hash_must_be_exact(self):
        path="/data/app/~~abc/xyz.fenever.assistant.native-abc/base.apk"
        good=[package_dump(qa.NEW,True), "package:"+path, qa.NEW["sha"]+"  "+path]
        with patch.object(qa,"adb",side_effect=good) as adb:
            self.assertEqual(qa.installed(qa.NEW,True)["code"],86)
            self.assertEqual(adb.call_args_list,[call("shell","dumpsys","package",qa.PACKAGE),
                call("shell","pm","path","--user","0",qa.PACKAGE),call("shell","sha256sum",path)])
        for bad in ([good[0],"package:/data/user/0/private/base.apk",good[2]],
                    [good[0],good[1],"0"*64+"  "+path],
                    [good[0],good[1]+"\npackage:/other.apk",good[2]]):
            with patch.object(qa,"adb",side_effect=bad),self.assertRaises(ValueError):
                qa.installed(qa.NEW,True)

    def test_install_requires_success_and_replacement_only(self):
        with patch.object(qa,"adb",return_value="Performing Streamed Install\nSuccess") as adb:
            qa.install(Path("/fixture/old.apk"))
            qa.install(Path("/fixture/new.apk"),replace=True)
            self.assertEqual(adb.call_args_list,[call("install","--user","0","/fixture/old.apk",timeout=180),
                call("install","-r","--user","0","/fixture/new.apk",timeout=180)])
        with patch.object(qa,"adb",return_value="Failure [INSTALL_FAILED_UPDATE_INCOMPATIBLE]"),self.assertRaises(ValueError):
            qa.install(Path("/fixture/new.apk"),replace=True)

    def test_exercise_uses_only_synthetic_system_permission(self):
        directory=Path("/fixture")
        first=qa.parse_dump(package_dump(qa.OLD,False),qa.OLD,False)
        old=qa.parse_dump(package_dump(qa.OLD,True),qa.OLD,True)
        new=qa.parse_dump(package_dump(qa.NEW,True),qa.NEW,True)
        with patch.object(qa,"assert_isolated") as isolated,patch.object(qa,"verify_apk"),\
             patch.object(qa,"build_tools"),patch.object(qa,"install") as install,\
             patch.object(qa,"installed",side_effect=[first,old,new]) as installed,\
             patch.object(qa,"adb",return_value="") as adb,patch("builtins.print") as output:
            qa.exercise(directory)
            self.assertEqual(isolated.call_count,2)
            self.assertEqual(install.call_args_list,[call(directory/qa.OLD["name"]),
                                                   call(directory/qa.NEW["name"],replace=True)])
            self.assertEqual(installed.call_args_list,[call(qa.OLD,granted=False),call(qa.OLD,granted=True),
                                                      call(qa.NEW,granted=True)])
            self.assertEqual(adb.call_args_list,[call("shell","pm","list","packages","--user","0",qa.PACKAGE),
                call("shell","pm","grant","--user","0",qa.PACKAGE,qa.PERMISSION)])
            result=json.loads(output.call_args.args[0])
            self.assertEqual(result["result"],"PASS")
            self.assertIn("private app data/migrations",result["not_tested"])
            self.assertIn("rollback",result["not_tested"])
        with patch.object(qa,"assert_isolated",side_effect=ValueError("not isolated")),\
             patch.object(qa,"install") as install,self.assertRaises(ValueError):
            qa.exercise(directory)
            install.assert_not_called()

    def test_isolation_refuses_external_interface_or_device(self):
        answers=["1: lo: <LOOPBACK,UP,LOWER_UP> mtu 65536\n","","",
                 "List of devices attached\nemulator-5554\tdevice\n\n"]
        with patch.dict(qa.os.environ,{"CI":"true"},clear=True),patch.object(qa,"run",side_effect=answers),\
             patch.object(qa,"adb",side_effect=["1","34",qa.AVD+"\nOK","0"]):
            qa.assert_isolated()
        for index, val in ((0,answers[0]+"2: eth0: <UP> mtu 1500\n"),
                           (1,"default via 10.0.0.1"),(2,"default via fe80::1"),
                           (3,answers[3]+"other-device\tdevice\n")):
            changed=answers.copy();changed[index]=val
            with patch.dict(qa.os.environ,{"CI":"true"},clear=True),patch.object(qa,"run",side_effect=changed),\
                 patch.object(qa,"adb") as adb,self.assertRaises(ValueError):
                qa.assert_isolated()
                adb.assert_not_called()
