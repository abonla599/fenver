"""OS-level install/replace and synthetic private-file retention ONLY.

Never launches the signed application. No TLS, authentication, app-level
migration, chat, physical phone, or performance acceptance is claimed.
"""
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = "abonla599/fenver"
BRANCH = "refs/heads/qa/v042-install-only"
PACKAGE = "xyz.fenever.assistant.native"
CANARY = b"fenver-disposable-os-upgrade-canary-v1\n"
DATA = f"/data/user/0/{PACKAGE}"
FILE = f"{DATA}/fenver_qa_install_only_canary"
RULE = "-A OUTPUT ! -o lo -j DROP"


def require_host(env):
    assert env.get("GITHUB_ACTIONS") == "true"
    assert env.get("RUNNER_ENVIRONMENT") == "github-hosted"
    assert env.get("RUNNER_OS") == "Linux"
    assert env.get("GITHUB_REPOSITORY") == REPO
    assert env.get("GITHUB_REF") == BRANCH
    assert env.get("GITHUB_EVENT_NAME") == "push"
    assert not env.get("GH_TOKEN") and not env.get("GITHUB_TOKEN")


def command(args, timeout=30):
    return subprocess.check_output(args, timeout=timeout, stderr=subprocess.STDOUT)


def sole_device():
    lines = command(["adb", "devices", "-l"]).decode().splitlines()
    targets = [line.split()[:2] for line in lines[1:] if line.strip()]
    assert len(targets) == 1
    serial, state = targets[0]
    assert re.fullmatch(r"emulator-[0-9]+", serial) and state == "device"
    return serial


def adb(serial, *args, timeout=30):
    return command(["adb", "-s", serial, *args], timeout=timeout)


def shell(serial, cmd):
    return adb(serial, "shell", cmd).decode().strip()


def root_proof(serial):
    assert sole_device() == serial
    assert shell(serial, "getprop ro.kernel.qemu") == "1"
    assert shell(serial, "getprop sys.boot_completed") == "1"
    boot_id = shell(serial, "cat /proc/sys/kernel/random/boot_id")
    assert re.fullmatch(r"[0-9a-f-]{36}", boot_id)
    adb(serial, "root")
    adb(serial, "wait-for-device", timeout=60)
    assert sole_device() == serial
    assert shell(serial, "id -u") == "0"
    assert shell(serial, "cat /proc/sys/kernel/random/boot_id") == boot_id
    return boot_id


def require_isolation(serial, boot_id):
    assert sole_device() == serial
    assert shell(serial, "id -u") == "0"
    assert shell(serial, "cat /proc/sys/kernel/random/boot_id") == boot_id
    # First rule must deny ALL outbound non-loopback traffic, including root
    # and system UID, IPv4 and IPv6. A later deny behind ACCEPT is insufficient.
    for tool in ("iptables", "ip6tables"):
        lines = shell(serial, f"{tool} -S OUTPUT").splitlines()
        assert len(lines) >= 2 and lines[0].startswith("-P OUTPUT ")
        assert lines[1] == RULE, f"{tool} isolation absent or not first"
        shell(serial, f"{tool} -C OUTPUT ! -o lo -j DROP")


def isolate(serial, boot_id):
    for tool in ("iptables", "ip6tables"):
        shell(serial, f"{tool} -I OUTPUT 1 ! -o lo -j DROP")
    require_isolation(serial, boot_id)


def no_process(serial):
    processes = shell(serial, "ps -A -o NAME").splitlines()
    assert not any(p.strip() == PACKAGE or p.strip().startswith(PACKAGE + ":") for p in processes)
    # Activity Manager process starts are also checked, so a short-lived
    # package process cannot silently pass the instantaneous ps assertion.
    events = adb(serial, "logcat", "-b", "events", "-d", "-s", "am_proc_start:I", "*:S").decode()
    assert PACKAGE not in events, "ActivityManager recorded an app process start"


def metadata(text, code, version):
    def one(pattern):
        values = re.findall(pattern, text, re.M)
        assert len(values) == 1, f"expected one package metadata field: {pattern}"
        return values[0]
    assert one(r"^\s+versionCode=(\d+)\b") == str(code)
    assert one(r"^\s+versionName=(\S+)\s*$") == version
    uid = one(r"^\s+userId=(\d+)\s*$")
    assert 10000 <= int(uid) < 100000
    first = one(r"^\s+firstInstallTime=(.+)$").strip()
    assert first and first != "0"
    user = one(r"^\s+User 0: (.+)$")
    assert re.search(r"\binstalled=true\b", user)
    assert re.search(r"\bstopped=true\b", user)
    return {"uid": int(uid), "firstInstallTime": first, "versionCode": code, "versionName": version}


def status(serial, code, version):
    no_process(serial)
    info = metadata(shell(serial, f"dumpsys package {PACKAGE}"), code, version)
    # Check exact installed package and data UID independently, not just dumpsys.
    listed = shell(serial, f"cmd package list packages -U {PACKAGE}").splitlines()
    assert listed == [f"package:{PACKAGE} uid:{info['uid']}"]
    uid = info["uid"]
    assert shell(serial, f"stat -c %u:%g {DATA}") == f"{uid}:{uid}"
    return info


def canary_metadata(serial, uid):
    assert shell(serial, f"test -f {FILE} && test ! -L {FILE} && stat -c %a:%u:%g {FILE}") == f"600:{uid}:{uid}"
    context = shell(serial, f"ls -Zd {FILE}").split()[0]
    parent = shell(serial, f"ls -Zd {DATA}").split()[0]
    assert context == parent and re.fullmatch(r"u:object_r:app_data_file:s0(?::c\d+(?:,c\d+)*)?", context)
    actual = adb(serial, "exec-out", "cat", FILE)
    assert actual == CANARY, "synthetic app-private bytes changed"
    return {"sha256": hashlib.sha256(actual).hexdigest(), "bytes": len(actual), "owner": uid, "mode": "600", "context": context}


def main():
    require_host(os.environ)
    manifest = json.loads((ROOT / "signed-candidates.json").read_text())
    assert manifest["package"] == PACKAGE
    manifest_result = json.loads((Path(os.environ["EVIDENCE_DIR"]) / "signed-provenance.json").read_text())
    work = Path(os.environ["RUNNER_TEMP"]) / "fenver-apks"
    for key, code, version in (("old", 76, "0.41.0"), ("new", 77, "0.42.0")):
        entry = manifest[key]
        assert entry["code"] == code and entry["version"] == version
        path = work / entry["apk_name"]
        contents = path.read_bytes()
        assert len(contents) == entry["apk_bytes"] and hashlib.sha256(contents).hexdigest() == entry["apk_sha256"]
        assert manifest_result[key] == {"run": entry["run"], "head": entry["head"], "artifact": entry["artifact"],
                                       "apk_sha256": entry["apk_sha256"], "code": code,
                                       "certificate_sha256": manifest["official_certificate_sha256"]}
    serial = sole_device()
    boot_id = root_proof(serial)
    print("INSTALL ONLY: establish IPv4 and IPv6 outbound isolation before either APK", flush=True)
    isolate(serial, boot_id)
    no_process(serial)
    assert not shell(serial, f"cmd package list packages {PACKAGE}")
    file = Path(os.environ["RUNNER_TEMP"]) / "fenver-install-canary"
    file.write_bytes(CANARY)
    assert adb(serial, "install", str(work / manifest["old"]["apk_name"]), timeout=120).decode().strip().endswith("Success")
    require_isolation(serial, boot_id)
    old = status(serial, 76, "0.41.0")
    uid = old["uid"]
    print("INSTALL ONLY: signed code76 installed/stopped, write synthetic file under its real app UID", flush=True)
    assert shell(serial, f"test ! -e {FILE}") == ""
    adb(serial, "push", str(file), FILE, timeout=30)
    context = shell(serial, f"ls -Zd {DATA}").split()[0]
    assert re.fullmatch(r"u:object_r:app_data_file:s0(?::c\d+(?:,c\d+)*)?", context)
    shell(serial, f"chown {uid}:{uid} {FILE} && chmod 600 {FILE} && chcon {context} {FILE}")
    before = canary_metadata(serial, uid)
    require_isolation(serial, boot_id)
    no_process(serial)
    print("INSTALL ONLY: actual adb install -r exact signed code77, no app launch", flush=True)
    assert adb(serial, "install", "-r", str(work / manifest["new"]["apk_name"]), timeout=120).decode().strip().endswith("Success")
    require_isolation(serial, boot_id)
    new = status(serial, 77, "0.42.0")
    assert (old["uid"], old["firstInstallTime"]) == (new["uid"], new["firstInstallTime"])
    assert canary_metadata(serial, uid) == before
    no_process(serial)
    require_isolation(serial, boot_id)
    result = {"scope": "OS_INSTALL_AND_SYNTHETIC_PRIVATE_FILE_RETENTION_ONLY",
              "old": old, "new": new, "canary": before, "same_boot": True,
              "ipv4_ipv6_nonloopback_drop_verified": True, "app_not_launched_by_harness": True,
              "not_validated": ["chat", "login", "app_migration", "TLS", "UI", "physical_phone", "performance", "production"]}
    (Path(os.environ["EVIDENCE_DIR"]) / "install-only-result.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
