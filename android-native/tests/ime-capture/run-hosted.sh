#!/usr/bin/env bash
# Run from the checkout root. The build never starts adb.
set -euo pipefail
umask 077
case "${1:-}" in
  build)
    test -z "${APK_KEYSTORE:-}"
    work="${RUNNER_TEMP:?}/fei9"
    mkdir "$work"
    export ANDROID_USER_HOME="$work/android-user"
    mkdir "$ANDROID_USER_HOME"
    git archive HEAD android-native | tar -x -C "$work"
    project="$work/android-native"
    build=(gradle -p "$project" --no-daemon -PimeBenchmark=true :ime-target:assembleImeBenchmark)
    "${build[@]}" :ime-benchmark:assembleImeBenchmark
    pair="$project/ime-benchmark"
    cp "$pair"/target/build/outputs/apk/imeBenchmark/*.apk "$work/target.apk"
    cp "$pair"/build/outputs/apk/imeBenchmark/*.apk "$work/driver.apk"
    # The stock field deliberately discards input. Only this disposable
    # second build accepts a numeric draft, in Compose memory only.
    python3 -I - "$pair/target/src/main/java/OfflineActivity.kt" <<'DRAFT'
from pathlib import Path
import sys
source = Path(sys.argv[1])
old = """            BasicTextField(
                value = TextFieldValue(),
                onValueChange = {}, // No drafts or sends, even on unexpected input."""
new = """            var draft by remember { mutableStateOf(TextFieldValue()) }
            BasicTextField(
                value = draft,
                onValueChange = { if (it.text.length <= 6 && it.text.all { c -> c in '0'..'9' }) draft = it },"""
body = source.read_text()
if body.count(old) != 1:
    raise SystemExit("offline field changed")
marker = 'contentDescription = "$HASH/$session/composer:${probe.state}"'
suffix = ' + "/draft:" + draft.text.length + ":" + MessageDigest.getInstance("SHA-256").digest(draft.text.toByteArray(Charsets.UTF_8)).joinToString("") { "%02x".format(it.toInt() and 0xff) }'
if body.count(marker) != 1:
    raise SystemExit("offline probe changed")
source.write_text(body.replace(old, new).replace(marker, marker + suffix))
DRAFT
    "${build[@]}" --offline
    cp "$pair"/target/build/outputs/apk/imeBenchmark/*.apk "$work/draft.apk"
    keytool -exportcert -keystore "$ANDROID_USER_HOME/debug.keystore" \
      -alias androiddebugkey -storepass android > "$work/debug.der"
    ;;
  run)
    if [[ ${CI:-} != true || ${RUNNER_ENVIRONMENT:-} != github-hosted ||
          ${GITHUB_REF:-} != refs/heads/dev/v052-hosted-ime-smoke-20261228 ]]; then
      echo "hosted only" >&2
      exit 1
    fi
    test "$EUID" -ne 0
    test -c /dev/kvm && test -r /dev/kvm && test -w /dev/kvm || exit 1
    current=$(readlink /proc/self/ns/net)
    test -n "$HOST_NETNS"
    test "$current" != "$HOST_NETNS"
    test "$HOME" = "${RUNNER_TEMP:?}/fenver-home"
    test "$ANDROID_AVD_HOME" = "$RUNNER_TEMP/fenver-avd"
    test -f "$ANDROID_AVD_HOME/fenver_ci_api34.ini"
    mkdir "$HOME"
    ;;
  *) echo "usage: $0 build|run" >&2; exit 2 ;;
esac

export PATH="$ANDROID_HOME/build-tools/34.0.0:$PATH"
exec python3 -I - "$1" "$RUNNER_TEMP/fei9" <<'PYTHON'
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import time
from xml.etree import ElementTree
import zipfile

TARGET = "xyz.fenever.assistant.native.staging.p8afeba6a2bcfaf73dd9c388a.imebench"
DRIVER = "xyz.fenever.assistant.imebench"
HASH = "5d7b2683fb29ee9c6603382a7196ee2b42ee9388741c27e23ef103f53ec3f9c0"
AVD = "fenver_ci_api34"
SERIAL = "emulator-5554"
fixture = runpy.run_path("android-native/tests/ime-capture/capture.py")["fixture"]


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def cmd(*args, timeout=15):
    return subprocess.check_output(args, text=True, timeout=timeout).strip()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def identity(expected, actual, signer, cert, data, permissions):
    check(expected == actual, "package mismatch")
    fingerprints = re.findall(r"^Signer #\d+ certificate SHA-256 digest: (.+)$", signer, re.M)
    check(fingerprints == [cert], "signer mismatch")
    allowed = {expected + ".DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION"}
    if expected == TARGET:
        check(data == fixture() and digest(data) == HASH, "fixture mismatch")
    else:
        allowed.update("android.permission." + p for p in
                       ("INTERNET", "READ_EXTERNAL_STORAGE", "WRITE_EXTERNAL_STORAGE", "REORDER_TASKS"))
    check(permissions <= allowed, "unexpected permissions")


DRAFT_SUFFIX = ' + "/draft:" + draft.text.length + ":" + MessageDigest.getInstance("SHA-256").digest(draft.text.toByteArray(Charsets.UTF_8)).joinToString("") { "%02x".format(it.toInt() and 0xff) }'


def probe_focus_contract(source, draft_source=False):
    # In this isolated fixture the marker exists while Compose focus is
    # active, or only before the first-ever focus while the IME is hidden.
    # A visible marker in an observed session therefore attests actual
    # onFocusChanged state, even if the generic accessibility View is not
    # marked input-focused. Keep the source binding fail-closed.
    gate = """.onFocusChanged {
                        focused = it.isFocused
                        if (focused) started = true
                    }
                    .semantics {
                        if (atEnd && (focused || (!started && probe.state == "hidden"))) {
                            contentDescription = "$HASH/$session/composer:${probe.state}"
                        }
                    }"""
    expected_gate = gate
    if draft_source:
        marker = 'contentDescription = "$HASH/$session/composer:${probe.state}"'
        check(gate.count(marker) == 1 and source.count(DRAFT_SUFFIX) == 1
              and source.count("var draft by remember { mutableStateOf(TextFieldValue()) }") == 1
              and source.count("value = draft,") == 1
              and source.count("onValueChange = { if (it.text.length <= 6 && it.text.all { c -> c in '0'..'9' }) draft = it },") == 1,
              "draft state probe source changed")
        expected_gate = gate.replace(marker, marker + DRAFT_SUFFIX)
    check(source.count(expected_gate) == 1 and source.count("focused =") == 1
          and source.count("started =") == 1 and source.count("contentDescription =") == 1
          and source.count("private val session = UUID.randomUUID().toString()") == 1,
          "focus probe source changed")
    return digest(gate.encode())


PROBE_SOURCE = Path("android-native/ime-benchmark/target/src/main/java/OfflineActivity.kt")


def audit(work):
    focus_gate = probe_focus_contract(PROBE_SOURCE.read_text())
    draft_source = (work / PROBE_SOURCE).read_text()
    check(probe_focus_contract(draft_source, draft_source=True) == focus_gate,
          "draft focus probe differs")
    cert = digest((work / "debug.der").read_bytes())
    hashes = {}
    for name, package in (("driver", DRIVER), ("target", TARGET), ("draft", TARGET)):
        apk = work / (name + ".apk")
        signer = cmd("apksigner", "verify", "--print-certs", apk)
        info = cmd("aapt", "dump", "badging", apk)
        manifest = cmd("aapt", "dump", "xmltree", apk, "AndroidManifest.xml")
        for flag in ("allowBackup", "usesCleartextTraffic"):
            check(re.search(r"android:" + flag + r"\(0x[0-9a-f]+\)=\(type 0x12\)0x0$", manifest, re.M),
                  "unsafe manifest")
        if package == DRIVER:
            check(manifest.count("E: instrumentation ") == 1 and
                  re.search(r'android:targetPackage\(0x[0-9a-f]+\)="' + re.escape(DRIVER) + '"', manifest)
                  and f'="{TARGET}"' in manifest, "wrong driver target")
        else:
            check(manifest.count("E: activity ") == 1 and "E: activity-alias " not in manifest
                  and "E: instrumentation " not in manifest
                  and '="xyz.fenever.assistant.offline.OfflineActivity"' in manifest, "wrong offline entry")
        actual, = re.findall(r"^package: name='([^']+)'", info, re.M)
        permissions = set(re.findall(r"^uses-permission[^:]*: name='([^']+)'", info, re.M))
        data = None
        if package == TARGET:
            check("application-debuggable" not in info, "debuggable target")
            with zipfile.ZipFile(apk) as archive:
                check(archive.namelist().count("assets/fixture.json") == 1, "missing/duplicate fixture")
                data = archive.read("assets/fixture.json")
        identity(package, actual, signer, cert, data, permissions)
        hashes[name] = digest(apk.read_bytes())
    check(len(set(hashes.values())) == 3, "duplicate APK")
    return dict(apk_sha256=hashes, debug_cert_sha256=cert, fixture_sha256=HASH,
                target_package=TARGET, driver_package=DRIVER, focus_probe_sha256=focus_gate,
                draft_probe_source_sha256=digest(draft_source.encode()),
                commit=cmd("git", "rev-parse", "HEAD"), tree=cmd("git", "rev-parse", "HEAD^{tree}"))


def network():
    links = cmd("ip", "-o", "link", "show")
    check(len(links.splitlines()) == 1 and re.match(r"^\d+: lo: <[^>]*\bUP\b", links),
          "expected loopback only")
    for family in ("-4", "-6"):
        check(not cmd("ip", family, "route", "show", "default"), "unexpected route")


def adb(*args, timeout=15):
    return cmd("adb", "-s", SERIAL, *args, timeout=timeout)


def shell(*args):
    return adb("shell", *args)


def devices():
    lines = cmd("adb", "devices").splitlines()
    check(lines and lines[0] == "List of devices attached", "device inventory")
    return "\n".join(lines[1:])


def device(attached, qemu, api, name, accounts, packages, installed=False):
    check(attached == SERIAL + "\tdevice", "unexpected device")
    check((qemu, api, name) == ("1", "34", AVD), "unexpected AVD")
    check(re.findall(r"^\s*Accounts:\s*(\d+)\s*$", accounts, re.M) == ["0"], "account inventory")
    inventory = packages.splitlines()
    check("package:android" in inventory and all(p.startswith("package:") for p in inventory),
          "package inventory")
    check([p for p in inventory if p.startswith("package:xyz.fenever.")] ==
          (["package:" + TARGET] if installed else []), "unexpected FENVER install")


def guard(proc, installed=False):
    network()
    check(proc.poll() is None, "AVD exited")
    attached = devices()
    check(attached == SERIAL + "\tdevice", "unexpected device")
    name, status = adb("emu", "avd", "name").splitlines()
    check(status == "OK", "AVD identity unavailable")
    device(attached, shell("getprop", "ro.kernel.qemu"), shell("getprop", "ro.build.version.sdk"),
           name, shell("dumpsys", "account"), shell("pm", "list", "packages"), installed)


def observe(expected, draft, session=None, draft_probe=False):
    check(not draft or (draft_probe and re.fullmatch(r"[0-9]{1,6}", draft)), "invalid synthetic draft")
    # A fresh file for each query prevents re-reading a previous successful dump.
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        path = "/data/local/tmp/fei9-" + os.urandom(8).hex() + ".xml"
        shell("uiautomator", "dump", path)
        xml = ElementTree.fromstring(shell("cat", path))
        nodes = [n for n in xml.iter("node") if "/composer:" in n.get("content-desc", "")]
        if not nodes:
            continue
        node, = nodes
        package_match = node.get("package") == TARGET
        clazz = node.get("class")
        enabled = node.get("enabled")
        # Android 14 exposes this Compose semantics marker as View before
        # focus even though the underlying widget is BasicTextField. The
        # exact installed APK, target package, fixture/session probe, focus,
        # rendered text and geometry remain the actual acceptance predicates.
        if not (package_match and clazz in {"android.widget.EditText", "android.view.View"} and enabled == "true"):
            # Report fixed shape metadata only. Never print XML, package names,
            # text, probe/session IDs or arbitrary accessibility strings.
            known_classes = {"android.widget.EditText", "android.view.View", "android.view.ViewGroup",
                             "android.widget.TextView", "android.widget.FrameLayout"}
            label = clazz if clazz in known_classes else "other"
            flag = enabled if enabled in {"true", "false"} else "other"
            editable_children = sum(
                child is not node and child.get("class") == "android.widget.EditText"
                and child.get("package") == TARGET for child in node.iter("node"))
            raise ValueError("wrong composer: package_match=" + str(package_match).lower()
                             + " class=" + label + " enabled=" + flag
                             + " target_editable_descendants=" + str(editable_children))
        parts = node.get("content-desc").split("/")
        check(len(parts) == (4 if draft_probe else 3), "wrong probe variant")
        sha, current, state = parts[:3]
        if draft_probe:
            attested = re.fullmatch(r"draft:([0-6]):([0-9a-f]{64})", parts[3])
            check(attested is not None, "invalid draft probe")
        check(sha == HASH and re.fullmatch("[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", current),
              "invalid probe")
        check(state in {"composer:hidden", "composer:visible", "composer:pending"}, "invalid probe state")
        check(session is None or current == session, "session changed")
        left, top, right, bottom = map(int, re.fullmatch(
            r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.get("bounds", "")).groups())
        check(right > left and bottom > top, "empty composer")
        rendered_text = node.get("text")
        if draft_probe:
            # The generic View omits the text field: compare the independent
            # digest of the actual Compose TextFieldValue, never the input
            # command or a predicted value. Nonempty UI text must also match.
            text_match = int(attested.group(1)) == len(draft) and attested.group(2) == digest(draft.encode())
            text_match = text_match and (rendered_text == draft or
                         (clazz == "android.view.View" and rendered_text == ""))
            observed_length = int(attested.group(1))
        else:
            text_match = rendered_text == draft
            observed_length = len(rendered_text or "")
        if state == "composer:" + expected and text_match:
            if session is not None and node.get("focused") != "true":
                check(clazz == "android.view.View", "lost focus")
                probe_focus_contract(PROBE_SOURCE.read_text())
                # same-session, visible then hidden marker can only be emitted
                # by the source-bound actual Compose onFocusChanged gate.
            check(time.monotonic() <= deadline, "late observation")
            return current, state, str((left + right)//2), str((top + bottom)//2), observed_length
    raise ValueError("missing IME or draft observation")


def journey(used, draft):
    component = TARGET + "/xyz.fenever.assistant.offline.OfflineActivity"
    shell("am", "start", "-W", "-S", "-n", component)
    initial = observe("hidden", "", draft_probe=bool(draft))
    session, _, x, y, _ = initial
    check(session not in used, "repeated session")
    used.add(session)
    shell("input", "tap", x, y)
    shown = observe("visible", "", session, draft_probe=bool(draft))
    samples = [initial, shown]
    if draft:
        shell("input", "text", draft)
        samples.append(observe("visible", draft, session, draft_probe=True))
    shell("input", "keyevent", "KEYCODE_BACK")
    samples.append(observe("hidden", draft, session, draft_probe=bool(draft)))
    return dict(session=session, states=[s[1] for s in samples],
                text_lengths=[s[4] for s in samples])


def smoke(proc, work, hashes):
    used = set()
    results = {}
    for name in ("target", "draft"):
        guard(proc)
        check(adb("install", work / (name + ".apk"), timeout=60).splitlines()[-1] == "Success",
              "installation failed")
        guard(proc, True)
        path = shell("pm", "path", TARGET)
        check(re.fullmatch(r"package:/data/app/[\w=+./~-]+/base.apk", path), "unexpected APK path")
        check(shell("sha256sum", path[8:]).split()[0] == hashes[name], "installed APK mismatch")
        results[name] = []
        for index in range(3):
            guard(proc, True)
            results[name].append(journey(used, str(610250 + index) if name == "draft" else ""))
        guard(proc, True)
        check(adb("uninstall", TARGET) == "Success", "uninstall failed")
    guard(proc)
    check(len(used) == 6, "incomplete smoke")
    return results


def run(work, metadata):
    network()
    cmd("adb", "start-server")
    check(not devices(), "pre-existing device")
    with (Path.home() / "emulator.log").open("x") as log:
        proc = subprocess.Popen(["emulator", "-avd", AVD, "-port", "5554", "-no-window",
                                 "-no-audio", "-no-boot-anim", "-no-snapshot", "-wipe-data",
                                 "-accel", "on", "-gpu", "swiftshader_indirect"],
                                stdout=log, stderr=subprocess.STDOUT)
        try:
            adb("wait-for-device", timeout=150)
            deadline = time.monotonic() + 180
            while shell("getprop", "sys.boot_completed") != "1":
                check(proc.poll() is None and time.monotonic() < deadline, "AVD boot failed")
                time.sleep(2)
            guard(proc)
            shell("wm", "dismiss-keyguard")
            shell("settings", "put", "secure", "show_ime_with_hard_keyboard", "1")
            ime = shell("settings", "get", "secure", "default_input_method")
            check(ime.startswith("com.android.inputmethod.latin/"), "unexpected keyboard")
            samples = smoke(proc, work, metadata["apk_sha256"])
            return dict(metadata, capture_kind="synthetic", physical_benchmark="BLOCKED",
                        api=34, avd=AVD, ime=ime, observations=samples)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            cmd("adb", "kill-server")


if __name__ == "__main__":
    work = Path(sys.argv[2])
    metadata = audit(work)
    record = work / "build.json"
    if sys.argv[1] == "build":
        with record.open("x") as out:
            json.dump(metadata, out)
        print("FEI9_BUILD", json.dumps(metadata))
    else:
        check(metadata == json.loads(record.read_text()), "build changed")
        print("FEI9_SYNTHETIC_UI", json.dumps(run(work, metadata)))
PYTHON
