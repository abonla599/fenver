#!/usr/bin/env python3
"""Disposable emulator only. No credentials, model calls, or production data.

Install the actual staging APK; verify its package, version, launch target and
the visible staging gate. With no staging server, verify the gate fails closed.
This deliberately does NOT claim to cover chat/queue or physical-device behavior.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
import xml.etree.ElementTree as ET

ORIGIN = "https://10.0.2.2:18000"
EXPECTED = "xyz.fenever.assistant.native.staging.p" + hashlib.sha256(ORIGIN.encode("ascii")).hexdigest()[:24]
SERIAL = "emulator-5554"

def run(args: list[str], seconds: int = 45, binary: bool = False):
    return subprocess.check_output(args, timeout=seconds, text=not binary, stderr=subprocess.STDOUT)

def adb(*args, seconds=45, binary=False):
    return run(["adb", "-s", SERIAL, *args], seconds, binary)

def ui():
    adb("shell", "uiautomator", "dump", "/sdcard/fenver-smoke-ui.xml")
    data = adb("shell", "cat", "/sdcard/fenver-smoke-ui.xml")
    return ET.fromstring(data), data

def node_matches(root, label):
    return [node for node in root.iter("node") if label in (node.get("text"), node.get("content-desc"))]

def wait_label(label, secs=60):
    deadline = time.monotonic() + secs
    while time.monotonic() < deadline:
        try:
            root, xml = ui()
            matches = node_matches(root, label)
            if matches:
                return root, xml, matches
        except (subprocess.SubprocessError, ET.ParseError):
            # uiautomator may briefly see a window transition. Retry boundedly.
            pass
        time.sleep(1)
    raise RuntimeError(f"UI label missing: {label!r}")

def tap_unique_label(label):
    _root, _xml, matches = wait_label(label)
    if len(matches) != 1:
        raise RuntimeError(f"Ambiguous UI label: {label!r}")
    bounds = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", matches[0].get("bounds", ""))
    if not bounds:
        raise RuntimeError("No valid tap bounds")
    x1,y1,x2,y2 = map(int, bounds.groups())
    if x2 <= x1 or y2 <= y1:
        raise RuntimeError("Empty tap bounds")
    adb("shell", "input", "tap", str((x1+x2)//2), str((y1+y2)//2))

def evidence(out: Path, label: str, xml: str):
    (out / f"{label}.xml").write_text(xml, encoding="utf-8")
    png = adb("exec-out", "screencap", "-p", binary=True)
    if not png.startswith(b"\x89PNG\r\n\x1a\n"):
        raise RuntimeError("Invalid emulator screenshot")
    (out / f"{label}.png").write_bytes(png)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--apk", required=True, type=Path)
    p.add_argument("--evidence", required=True, type=Path)
    a = p.parse_args()
    if os.environ.get("ANDROID_SERIAL") != SERIAL:
        raise RuntimeError("Refusing non-designated emulator")
    if adb("shell", "getprop", "ro.kernel.qemu").strip() != "1":
        raise RuntimeError("Refusing non-emulator")
    a.evidence.mkdir(parents=True, exist_ok=True)
    home = Path(os.environ["ANDROID_HOME"])
    bins = sorted(home.glob("build-tools/*/aapt"))
    if not bins:
        raise RuntimeError("Missing aapt")
    badging = run([str(bins[-1]), "dump", "badging", str(a.apk)])
    m = re.search(r"^package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'", badging, re.M)
    if not m or m[1] != EXPECTED or not m[3].endswith("-staging"):
        raise RuntimeError("Not isolated staging APK")
    build_gradle = Path("android-native/app/build.gradle").read_text(encoding="utf-8")
    version_code = re.search(r"(?m)^\s*versionCode\s+(\d+)\s*$", build_gradle)
    version_name = re.search(r'(?m)^\s*versionName\s+"([^"]+)"\s*$', build_gradle)
    if not version_code or not version_name or m[2] != version_code[1] or m[3] != version_name[1]+"-staging":
        raise RuntimeError("APK version does not match checked-out source")
    activity = re.search(r"^launchable-activity: name='([^']+)'", badging, re.M)
    if not activity:
        raise RuntimeError("No launchable staging activity")
    if "android.permission.REQUEST_INSTALL_PACKAGES" in badging:
        raise RuntimeError("Staging APK contains updater permission")
    if "Success" not in adb("install", str(a.apk), seconds=90):
        raise RuntimeError("APK install failed")
    installed = adb("shell", "dumpsys", "package", EXPECTED)
    if not re.search(r"\bversionCode="+m[2]+r"\b", installed) or "versionName="+m[3] not in installed:
        raise RuntimeError("Installed version mismatch")
    start = adb("shell", "am", "start", "-W", "-n", f"{EXPECTED}/{activity[1]}")
    if "Status: ok" not in start:
        raise RuntimeError("Staging activity launch failed")
    root, xml, _ = wait_label("Fenver 独立测试版")
    if not node_matches(root, ORIGIN) or not node_matches(root, "连接测试环境"):
        raise RuntimeError("Missing staging origin/button")
    evidence(a.evidence, "01_gate", xml)
    tap_unique_label("连接测试环境")
    root, xml, _ = wait_label("无法验证测试环境，请检查私有网络、证书及测试服务状态。")
    if not node_matches(root, "Fenver 独立测试版") or not node_matches(root, "连接测试环境"):
        raise RuntimeError("Failure left the gate")
    if node_matches(root, "登录") or node_matches(root, "问问 Fenver"):
        raise RuntimeError("Failure unexpectedly reached auth/chat UI")
    evidence(a.evidence, "02_fail_closed", xml)
    result = {
        "commit": run(["git","rev-parse","HEAD"]).strip(),
        "tree": run(["git","rev-parse","HEAD^{tree}"]).strip(),
        "apk_sha256": hashlib.sha256(a.apk.read_bytes()).hexdigest(),
        "package": EXPECTED, "version_code": int(m[2]), "version_name": m[3],
        "android_api": adb("shell","getprop","ro.build.version.sdk").strip(),
        "install": True, "launch": True, "staging_gate_visible": True,
        "missing_backend_fails_closed": True, "queue_ui_tested": False,
        "physical_device_tested": False,
    }
    (a.evidence / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))

if __name__ == "__main__":
    main()
