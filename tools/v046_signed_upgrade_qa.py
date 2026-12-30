"""Exact public code85 -> signed candidate code86 isolated emulator QA only.

'fetch' prepares verified bytes on the hosted runner. 'exercise' runs only
inside an isolated network namespace, with no app launch, sandbox reads,
personal data, sign/publish/deployment authority or rollback claim.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import zipfile

from promote_v044_candidate import download_bounded, require, unique_object

REPO = "abonla599/fenver"
RID = 1395293569
BASE = "9cdf54f30c1ea40535c4ed23a824037c501f21dd"
TREE = "9d6d531f3504aa1f5eec1a32748b068b73f7008c"
# BASE/TREE identify the signed APK source, not the later QA checkout base.
QA_BASE = "1dbc79cb74a9f661f0071feebf0d47b56712d736"
QA_TREE = "316713299d7b9e935014a02a21f9fde6678f3176"
# Exact initial QA commit whose hosted fetch refused a media type (HTTP 415).
# This is the sole reviewed correction predecessor, not a new release source.
QA_FAILED = "94312db9b9e58a03ee74fe6126507667b04854b4"
QA_FAILED_TREE = "94312eb887444cc632fbf83eb2b7c68646ea4ca1"
BRANCH = "dev/v046-signed-upgrade-correction-20261230"
WINDOWS_BRANCH = "dev/v046-release-rehearsals-20261230"
PACKAGE = "xyz.fenever.assistant.native"
CERT = "3431c4a92473abc8d753d1a1fa0536f47cb9063220a98bc0655011ecaa067002"
PERMISSION = "android.permission.POST_NOTIFICATIONS"
OLD_SOURCE = "530072a8c42f98dcc5828bf38a5140eff2825c5d"
OLD_RELEASE = 500734443
OLD_ASSET = 957949127
OLD = dict(name="fenver-0.45.0.apk", version="0.45.0", code=85, size=8770807,
           sha="f1e010ef726f0194dbdf354aedf8edc1d2b8021d81f2068ad3c4c3fb5f15c83f")
NEW = dict(name="fenver-0.46.0.apk", version="0.46.0", code=86, size=8772547,
           sha="518642b543c466e2fd18fe9ce2ac84ed6de39fc9119f38135614854e65384826")
ARCHIVE_SIZE = 8405317
ARCHIVE_SHA = "04511d0db24ee0fd538cd5f0c16294826c731672d2eb921bf4659cf73755418f"
VERIFY_RUN = 52695121666
RUN = 52695250305
ARTIFACT = 18218122390
SIGNING_JOB_IDS = {VERIFY_RUN: 163080988926, RUN: 163081382884}
SIGN_BRANCH = "release-prep/v0460-final-code86-candidate"
SIGN_WORKFLOW = ".github/workflows/release-apk.yml"
SERIAL = "emulator-5554"
AVD = "fenver_code86_upgrade_api34"
WORKFLOW = ".github/workflows/v046-signed-upgrade-qa.yml"
WINDOWS_WORKFLOW = ".github/workflows/windows-real-lifecycle-rehearsal.yml"
ROOT = Path(__file__).resolve().parents[1]
# Exact union of the two isolated rehearsal lanes. No runtime or release gate
# files may change; these are the complete reviewed QA workflow/test helpers.
QA_PATHS = frozenset({
    WORKFLOW, WINDOWS_WORKFLOW,
    "backend/tests/test_machine_read_pointers.py",
    "backend/tests/test_v0350_lock_comment_stripping_scope.py",
    "backend/tests/test_v046_prepublication.py",
    "backend/tests/test_v046_signed_upgrade_qa.py",
    "backend/tests/test_windows_real_lifecycle_workflow.py",
    "deploy/rehearsal-embedding-fixture.py",
    "deploy/rehearse-real-windows-lifecycle.ps1",
    "deploy/test-rehearsal-child-exit.ps1",
    "deploy/test-rehearsal-guard-matches.ps1",
    "deploy/test-rehearsal-health-gate.ps1",
    "tools/run_v046_signed_upgrade_qa.sh", "tools/v046_signed_upgrade_qa.py",
})
CORRECTION_PATHS = frozenset({
    WORKFLOW, "tools/v046_signed_upgrade_qa.py", "backend/tests/test_v046_signed_upgrade_qa.py",
})
FETCH_STAGES = frozenset({
    "checkout", "prepare-directory", "old-metadata", "new-metadata",
    "old-release-download", "new-actions-zip-download", "new-archive",
    "old-apk", "new-apk", "new-metadata-recheck", "old-metadata-recheck",
})




def run(*args, timeout=60):
    return subprocess.check_output(args, cwd=ROOT, text=True, timeout=timeout,
                                   stderr=subprocess.STDOUT)


def context(env, workflow=WORKFLOW):
    require(workflow in (WORKFLOW, WINDOWS_WORKFLOW), "unknown rehearsal workflow")
    branch = WINDOWS_BRANCH if workflow == WINDOWS_WORKFLOW else BRANCH
    ref = "refs/heads/" + branch
    head = env.get("GITHUB_SHA", "")
    require(re.fullmatch("[0-9a-f]{40}", head) is not None, "invalid head")
    expected = dict(GITHUB_REPOSITORY=REPO, GITHUB_REPOSITORY_ID=str(RID),
                    GITHUB_EVENT_NAME="push", GITHUB_REF=ref, GITHUB_REF_TYPE="branch",
                    GITHUB_REF_NAME=branch, GITHUB_WORKFLOW_REF=f"{REPO}/{workflow}@{ref}",
                    GITHUB_WORKFLOW_SHA=head, GITHUB_SERVER_URL="https://github.com",
                    GITHUB_API_URL="https://api.github.com", GITHUB_RUN_ATTEMPT="1")
    require(all(env.get(k) == v for k, v in expected.items()), "wrong QA run context")
    return head


def verify_initial_ancestry():
    require(run("git", "rev-parse", BASE + "^{tree}").strip() == TREE
            and run("git", "rev-parse", QA_BASE + "^{tree}").strip() == QA_TREE
            and run("git", "rev-parse", QA_FAILED + "^{tree}").strip() == QA_FAILED_TREE,
            "wrong signed, final or initial QA source tree")
    require(run("git", "merge-base", BASE, QA_BASE).strip() == BASE,
            "signed candidate not ancestor of exact corrected final development source")
    require(run("git", "rev-list", "--parents", "-n", "1", QA_FAILED).split() == [QA_FAILED, QA_BASE],
            "initial combined QA was not a single child of the exact corrected final source")
    original = set(run("git", "diff", "--name-only", "--no-renames", QA_BASE, QA_FAILED).splitlines())
    require(original == QA_PATHS, "initial QA branch changed unexpected path")


def verify_initial_source(head):
    # The original Windows job is independently frozen to the original QA
    # source/branch. A correction commit cannot pose as that Windows run.
    require(head == QA_FAILED and run("git", "rev-parse", "HEAD").strip() == head
            and run("git", "status", "--porcelain") == "", "wrong or dirty initial QA checkout")
    verify_initial_ancestry()


def verify_source(head):
    require(run("git", "rev-parse", "HEAD").strip() == head
            and run("git", "status", "--porcelain") == "", "wrong or dirty QA checkout")
    verify_initial_ancestry()
    require(run("git", "rev-list", "--parents", "-n", "1", head).split() == [head, QA_FAILED],
            "correction must be a single child of the exact reviewed failed QA source")
    correction = set(run("git", "diff", "--name-only", "--no-renames", QA_FAILED, head).splitlines())
    require(correction == CORRECTION_PATHS, "correction changed unexpected path")
    paths = set(run("git", "diff", "--name-only", "--no-renames", QA_BASE, head).splitlines())
    require(paths == QA_PATHS, "QA branch changed unexpected path")
    original_workflow = run("git", "show", QA_FAILED + ":" + WORKFLOW)
    old_ref, new_ref = WINDOWS_BRANCH, BRANCH
    require(original_workflow.count(old_ref) == 2
            and (ROOT / WORKFLOW).read_text(encoding="utf-8") == original_workflow.replace(old_ref, new_ref),
            "Android correction workflow changed beyond exact branch exclusion")


def verify_checkout(env):
    verify_source(context(env))


def verify_windows_checkout(env):
    """The Windows build lane shares the pure exact source gate, not APK APIs."""
    head = context(env, workflow=WINDOWS_WORKFLOW)
    expected = dict(RUNNER_ENVIRONMENT="github-hosted", RUNNER_OS="Windows",
                    ImageOS="win22", GITHUB_ACTIONS="true")
    require(all(env.get(k) == v for k, v in expected.items()), "wrong hosted Windows QA context")
    verify_initial_source(head)


def api(path):
    require(re.fullmatch(r"(?:releases/tags/v0[.]45[.]0|releases/latest|commits/v0[.]45[.]0|"
                         r"actions/runs/(?:52695250305|52695121666)"
                         r"(?:/jobs[?]filter=latest&per_page=100)?|actions/artifacts/18218122390)", path) is not None, "unexpected API path")
    return json.loads(run("gh", "api", "--hostname", "github.com", "--method", "GET",
                          f"repos/{REPO}/{path}"), object_pairs_hook=unique_object)


def old_asset(release):
    require(release.get("id") == OLD_RELEASE and release.get("tag_name") == "v" + OLD["version"]
            and release.get("target_commitish") == OLD_SOURCE
            and release.get("draft") is False and release.get("prerelease") is False
            and release.get("published_at") == "2026-12-28T11:06:17Z", "not exact official published code85")
    assets = [x for x in release["assets"] if x["name"] == OLD["name"]]
    require(len(assets) == 1, "ambiguous code85 asset")
    asset = assets[0]
    require(type(asset.get("id")) is int and asset["id"] == OLD_ASSET
            and asset.get("state") == "uploaded" and asset.get("size") == OLD["size"]
            and asset.get("browser_download_url") ==
                f"https://github.com/{REPO}/releases/download/v{OLD['version']}/{OLD['name']}"
            and asset.get("digest") == "sha256:" + OLD["sha"], "wrong code85 asset")
    return asset["id"]


def current_old():
    require(api("commits/v0.45.0").get("sha") == OLD_SOURCE, "old tag source changed")
    by_tag = old_asset(api("releases/tags/v0.45.0"))
    require(old_asset(api("releases/latest")) == by_tag, "code85 is no longer latest installer")
    return by_tag


def verify_run(record, run_id):
    require(record.get("id") == run_id and record.get("run_attempt") == 1
            and record.get("head_sha") == BASE and record.get("head_branch") == SIGN_BRANCH
            and record.get("event") == "workflow_dispatch" and record.get("path") == SIGN_WORKFLOW
            and record.get("workflow_id") == 370160503 and record.get("status") == "completed"
            and record.get("conclusion") == "success", "wrong official signing run")
    for key in ("repository", "head_repository"):
        require(record[key].get("id") == RID and record[key].get("full_name") == REPO,
                "wrong signing repository")


def verify_origin(record, artifact):
    verify_run(record, RUN)
    require(artifact.get("id") == ARTIFACT and artifact.get("expired") is False
            and artifact.get("name") == "fenver-0.46.0-code86-signed-candidate"
            and artifact.get("size_in_bytes") == ARCHIVE_SIZE
            and artifact.get("digest") == "sha256:" + ARCHIVE_SHA, "wrong code86 archive")
    origin = artifact["workflow_run"]
    require(all(origin.get(k) == v for k, v in dict(id=RUN, head_sha=BASE, head_branch=SIGN_BRANCH,
                                                   repository_id=RID, head_repository_id=RID).items()),
            "wrong code86 origin")


def verify_signing_job(jobs, run_id, signing):
    require(type(jobs.get("total_count")) is int
            and jobs["total_count"] == len(jobs["jobs"]) <= 100, "incomplete official jobs")
    matches = [j for j in jobs["jobs"] if j.get("name") == "code86_candidate"]
    require(len(matches) == 1, "missing signing job")
    job = matches[0]
    require(job.get("id") == SIGNING_JOB_IDS[run_id] and job.get("run_attempt") == 1
            and job.get("run_id") == run_id and job.get("head_sha") == BASE
            and job.get("status") == "completed" and job.get("conclusion") == "success",
            "signing job not successful")
    final_outcome = "success" if signing else "skipped"
    expected = {
        "Verify code86 dispatch and authoritative CI": "success",
        "Build exact code86 candidate with existing signing key": final_outcome,
        "Recheck and stage official code86 candidate": final_outcome,
        "Upload code86 candidate only": final_outcome,
    }
    for name, outcome in expected.items():
        require([(s.get("status"), s.get("conclusion")) for s in job["steps"] if s.get("name") == name]
                == [("completed", outcome)], "missing or incorrect signing step")


def current_new():
    verify = api(f"actions/runs/{VERIFY_RUN}")
    sign = api(f"actions/runs/{RUN}")
    verify_run(verify, VERIFY_RUN)
    require(isinstance(verify.get("updated_at"), str) and isinstance(sign.get("created_at"), str)
            and verify["updated_at"] <= sign["created_at"], "verify-only must precede signing")
    verify_origin(sign, api(f"actions/artifacts/{ARTIFACT}"))
    for rid, signing in ((VERIFY_RUN, False), (RUN, True)):
        verify_signing_job(api(f"actions/runs/{rid}/jobs?filter=latest&per_page=100"), rid, signing)


def exact_file(path, size, digest):
    path = Path(path)
    require(stat.S_ISREG(path.lstat().st_mode) and path.stat().st_size == size, "wrong file size/type")
    with path.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == digest, "wrong file hash")


def extract_new(archive, dest):
    exact_file(archive, ARCHIVE_SIZE, ARCHIVE_SHA)
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        require(len(entries) == 2 and {e.filename for e in entries} == {NEW["name"], NEW["name"] + ".sha256"},
                "unexpected archive members")
        for e in entries:
            limit = NEW["size"] if e.filename == NEW["name"] else 256
            require(not e.is_dir() and stat.S_IFMT(e.external_attr >> 16) in (0, stat.S_IFREG)
                    and not e.flag_bits & 1 and 0 < e.file_size <= limit, "unsafe archive member")
        require(z.read(NEW["name"] + ".sha256") == f"{NEW['sha']}  {NEW['name']}\n".encode("ascii"),
                "wrong archive checksum sidecar")
        require(z.getinfo(NEW["name"]).file_size == NEW["size"], "wrong APK length")
        with z.open(NEW["name"]) as src, dest.open("xb") as out:
            total = 0
            while chunk := src.read(131072):
                total += len(chunk)
                require(total <= NEW["size"], "oversized APK member")
                out.write(chunk)
            require(total == NEW["size"], "short APK member")
    exact_file(dest, NEW["size"], NEW["sha"])


def verify_badging(badging, certs, identity):
    lines = [s for s in badging.splitlines() if s.startswith("package:")]
    expected = f"package: name='{PACKAGE}' versionCode='{identity['code']}' versionName='{identity['version']}'"
    require(len(lines) == 1 and (lines[0] == expected or lines[0].startswith(expected + " "))
            and all(len(re.findall(r"\b" + field + "=", lines[0])) == 1
                    for field in ("name", "versionName", "versionCode"))
            and not any(s.startswith("application-debuggable") for s in badging.splitlines()),
            "wrong or debuggable APK")
    lines = certs.splitlines()
    prefix = "Verified using v2 scheme (APK Signature Scheme v2): "
    require([s for s in lines if s.startswith(prefix)] == [prefix + "true"]
            and [s for s in lines if s.startswith("Number of signers:")] == ["Number of signers: 1"]
            and [s for s in lines if "certificate SHA-256 digest:" in s] in
                (["Signer #1 certificate SHA-256 digest: " + CERT],
                 ["V2 Signer: certificate SHA-256 digest: " + CERT]), "wrong APK signature")


def verify_apk(path, identity, build_tools):
    exact_file(path, identity["size"], identity["sha"])
    verify_badging(run(str(build_tools / "aapt"), "dump", "badging", str(path)),
                   run(str(build_tools / "apksigner"), "verify", "--verbose", "--print-certs", str(path)),
                   identity)


def build_tools():
    return Path(os.environ["ANDROID_HOME"]) / "build-tools" / "34.0.0"


def stage(label, action, *args, **kwargs):
    # Only static labels; never echo command arguments, exception details,
    # credentials, signed redirect URLs or an arbitrary remote response.
    require(label in FETCH_STAGES, "unknown fetch stage")
    print("SIGNED-UPGRADE-QA=START:" + label, flush=True)
    try:
        result = action(*args, **kwargs)
    except Exception:
        print("SIGNED-UPGRADE-QA=FAIL:" + label, file=sys.stderr, flush=True)
        raise
    print("SIGNED-UPGRADE-QA=PASS:" + label, flush=True)
    return result


def download_asset(path, target, size):
    # GitHub documents different media types for release-asset binary
    # download and the Actions artifact ZIP redirect. Preserve the exact
    # endpoint/size pins and fail closed; no fallback or unpinned URL.
    if path == f"releases/assets/{OLD_ASSET}":
        require(size == OLD["size"], "wrong release asset size")
        accept = "application/octet-stream"
    elif path == f"actions/artifacts/{ARTIFACT}/zip":
        require(size == ARCHIVE_SIZE, "wrong signed archive size")
        accept = "application/vnd.github+json"
    else:
        raise ValueError("unexpected download path")
    download_bounded(["gh", "api", "--hostname", "github.com", "--method", "GET",
                      "-H", "Accept: " + accept, f"repos/{REPO}/{path}"],
                     target, size, root=ROOT)


def verify_old_recheck(aid):
    require(current_old() == aid, "old release asset changed")


def fetch(directory):
    stage("checkout", verify_checkout, os.environ)
    stage("prepare-directory", directory.mkdir, mode=0o700)
    aid = stage("old-metadata", current_old)
    stage("new-metadata", current_new)
    stage("old-release-download", download_asset, f"releases/assets/{aid}",
          directory / OLD["name"], OLD["size"])
    archive = directory / "code86.zip"
    stage("new-actions-zip-download", download_asset, f"actions/artifacts/{ARTIFACT}/zip",
          archive, ARCHIVE_SIZE)
    stage("new-archive", extract_new, archive, directory / NEW["name"])
    stage("old-apk", lambda: verify_apk(directory / OLD["name"], OLD, build_tools()))
    stage("new-apk", lambda: verify_apk(directory / NEW["name"], NEW, build_tools()))
    stage("new-metadata-recheck", current_new)
    stage("old-metadata-recheck", verify_old_recheck, aid)
    print("Verified exact official origin, both APK digests and package identities, single signer v2")


def adb(*args, timeout=60):
    return run("adb", "-s", SERIAL, *args, timeout=timeout).strip()


def assert_isolated():
    # No external interface, IPv4/IPv6 default routes or bearer-token env.
    links = run("ip", "-o", "link", "show").splitlines()
    require(len(links) == 1 and re.match(r"^\d+: lo: <[^>]*\bUP\b", links[0])
            and run("ip", "route", "show", "default").strip() == ""
            and run("ip", "-6", "route", "show", "default").strip() == "",
            "not an isolated loopback namespace")
    require(os.environ.get("CI") == "true" and not any("TOKEN" in k or "SECRET" in k
                                                       for k in os.environ), "unexpected runner credentials")
    require(run("adb", "devices").strip().splitlines() == ["List of devices attached", SERIAL + "\tdevice"],
            "not one fresh disposable emulator")
    for key, value in (("ro.kernel.qemu", "1"), ("ro.build.version.sdk", "34")):
        require(adb("shell", "getprop", key) == value, "unexpected device type")
    require(adb("emu", "avd", "name") == AVD + "\nOK", "unexpected AVD")
    require(adb("shell", "am", "get-current-user") == "0", "unexpected Android user")


def parse_dump(text, identity, granted):
    lines = text.splitlines()
    starts = [i for i, x in enumerate(lines) if re.match(r"^  Package \[" + re.escape(PACKAGE) + r"\] \(", x)]
    require(len(starts) == 1, "missing one installed package")
    block = []
    for x in lines[starts[0] + 1:]:
        if x.strip() and len(x) - len(x.lstrip(" ")) <= 2:
            break
        block.append(x)
    body = "\n".join(block)
    def one(pattern, text=body):
        values = re.findall(pattern, text, re.M)
        require(len(values) == 1, "missing/ambiguous package field")
        return values[0]
    code = one(r"^    versionCode=(\d+)(?: |$)")
    name = one(r"^    versionName=([^\r\n]+)$")
    uid = one(r"^    (?:userId|appId)=(\d+)$")
    require(code == str(identity["code"]) and name == identity["version"] and int(uid) >= 10000,
            "unexpected installed version or app UID")
    users = [i for i, x in enumerate(block) if re.match(r"^    User 0:", x)]
    require(len(users) == 1, "missing user 0 package state")
    user = [block[users[0]]]
    for x in block[users[0] + 1:]:
        if x.strip() and len(x) - len(x.lstrip(" ")) <= 4:
            break
        user.append(x)
    require(re.search(r"\binstalled=true\b", user[0]) is not None, "package not installed")
    # PackageManager Android 14 exposes firstInstallTime in user state; older
    # output can also expose a package-level field. Require consistent identity.
    dates = re.findall(r"^\s+firstInstallTime=([^\r\n]+)$", body, re.M)
    require(dates and len(set(dates)) == 1
            and re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", dates[0])
            and not dates[0].startswith("1970-"), "unavailable install identity")
    state = "\n".join(user)
    permission = one(r"^\s+" + re.escape(PERMISSION) + r": granted=(true|false)(?:,|$)", state)
    require(permission == ("true" if granted else "false"), "synthetic permission state differs")
    return dict(uid=uid, first_install_time=dates[0], granted=granted, version=name, code=int(code))


def installed(identity, granted):
    state = parse_dump(adb("shell", "dumpsys", "package", PACKAGE), identity, granted)
    # The installed base.apk is package code, not private app data.
    path = adb("shell", "pm", "path", "--user", "0", PACKAGE)
    require(re.fullmatch(r"package:/data/app/[A-Za-z0-9._/~=+-]+/base[.]apk", path) is not None,
            "unexpected installed base APK path")
    apk = path.removeprefix("package:")
    result = adb("shell", "sha256sum", apk)
    require(re.fullmatch(re.escape(identity["sha"]) + r"\s+" + re.escape(apk), result) is not None,
            "installed APK digest differs")
    return state


def install(path, replace=False):
    args = ("install", "-r", "--user", "0", str(path)) if replace else ("install", "--user", "0", str(path))
    result = adb(*args, timeout=180)
    require(result.splitlines()[-1:] == ["Success"], "installation not successful")


def continuity(before, after):
    require(before["uid"] == after["uid"] and before["first_install_time"] == after["first_install_time"]
            and before["granted"] is True and after["granted"] is True
            and before["code"] == OLD["code"] and after["code"] == NEW["code"], "package state lost")


def exercise(directory):
    assert_isolated()
    # Independently revalidate both artifacts after crossing into the offline namespace.
    for identity in (OLD, NEW):
        verify_apk(directory / identity["name"], identity, build_tools())
    require(adb("shell", "pm", "list", "packages", "--user", "0", PACKAGE) == "",
            "package already installed")
    install(directory / OLD["name"])
    installed(OLD, granted=False)
    # Synthetic system-owned setting: grant notifications, not microphone or
    # storage. No app launch, private-data access or credential handling.
    adb("shell", "pm", "grant", "--user", "0", PACKAGE, PERMISSION)
    before = installed(OLD, granted=True)
    install(directory / NEW["name"], replace=True)
    after = installed(NEW, granted=True)
    continuity(before, after)
    assert_isolated()
    print(json.dumps({"result":"PASS", "scope":"offline emulator replacement install only",
                      "old_sha256":OLD["sha"], "new_sha256":NEW["sha"], "certificate_sha256":CERT,
                      "old":before, "new":after,
                      "not_tested":["app launch/UI", "private app data/migrations",
                                    "real account or device", "rollback", "production"]}, sort_keys=True))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("fetch", "exercise"))
    parser.add_argument("directory", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == "fetch":
            fetch(args.directory)
        else:
            exercise(args.directory)
    except Exception as exc:
        # Avoid logging unreviewed command stderr or environment values.
        print(f"SIGNED-UPGRADE-QA=REFUSED:{type(exc).__name__}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
