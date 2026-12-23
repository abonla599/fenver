"""Host-side fixture/contract tests; do not pretend these are device results."""
import hashlib
import http.client
import json
import os
import re
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET

from fixture_server import FixtureServer, TOKEN, SID, TITLE, USER_TEXT, ASSISTANT_TEXT
from exercise import matches, bounds, SOURCE
from fetch_signed import sha


class FixtureTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.log = Path(self.tmp.name) / "requests.jsonl"
        self.server = FixtureServer(("127.0.0.1", 0), self.log)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.tmp.cleanup()

    def call(self, method, path, authorized=True):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=2)
        conn.request(method, path, headers={"Authorization": "Bearer " + TOKEN} if authorized else {})
        response = conn.getresponse()
        result = response.status, json.loads(response.read())
        conn.close()
        return result

    def test_authenticated_history_immutable_and_no_generation(self):
        self.assertEqual(401, self.call("GET", f"/v1/sessions/{SID}", False)[0])
        status, body = self.call("GET", f"/v1/sessions/{SID}")
        self.assertEqual(200, status)
        self.assertEqual(TITLE, body["title"])
        self.assertEqual([USER_TEXT, ASSISTANT_TEXT], [m["content"] for m in body["messages"]])
        self.assertEqual(409, self.call("PUT", f"/v1/sessions/{SID}/messages")[0])
        self.assertEqual(409, self.call("POST", "/v1/chat/stream")[0])
        self.assertEqual(body, self.call("GET", f"/v1/sessions/{SID}")[1])
        self.assertNotIn(TOKEN, self.log.read_text())

    def test_new_session_does_not_modify_old_and_update_disabled(self):
        old = self.call("GET", f"/v1/sessions/{SID}")
        status, new = self.call("POST", "/v1/sessions?model=qa-model")
        self.assertEqual(200, status)
        self.assertEqual([], new["messages"])
        self.assertNotEqual(SID, new["session_id"])
        self.assertEqual(old, self.call("GET", f"/v1/sessions/{SID}"))
        self.assertEqual(503, self.call("GET", "/v1/update/info", False)[0])

    def test_ui_matching_does_not_count_zero_area_visible_marker(self):
        root = ET.fromstring('<hierarchy><node text="CTA" bounds="[1,1][1,20]" clickable="true"/><node text="CTA" bounds="[12,3][40,50]" clickable="false"/><node content-desc="CTA" bounds="[10,10][60,80]" clickable="true"/></hierarchy>')
        self.assertEqual(2, len(matches(root, "CTA")))
        self.assertEqual((10, 10, 60, 80), bounds(matches(root, "CTA", clickable=True)[0]))
        self.assertEqual(48, len(re.findall(r'"[^"\n]+", "([^"\n]+)",\n\s*"[^"\n]+",\n\s*HomeRecommendationKind\.', SOURCE.read_text())))

    def test_sdk_path_is_exported_to_current_and_later_workflow_steps(self):
        # Host-only shell regression. Deliberately stop at AVD creation before
        # touching KVM, root or launching an emulator; this isn't device evidence.
        root = Path(self.tmp.name)
        sdk = root / "sdk"
        tools = sdk / "cmdline-tools/latest/bin"
        platform = sdk / "platform-tools"
        emulator = sdk / "emulator"
        for directory in (tools, platform, emulator):
            directory.mkdir(parents=True)
        def helper(path, body):
            path.write_text("#!/bin/sh\n" + body + "\n")
            path.chmod(0o755)

        helper(tools / "sdkmanager", "exit 0")
        helper(platform / "adb", 'test "$1" = version')
        helper(tools / "avdmanager",
               'test "$(command -v adb)" = "$ANDROID_HOME/platform-tools/adb" || exit 91\n'
               'grep -Fx "$ANDROID_HOME/platform-tools" "$GITHUB_PATH" || exit 92\n'
               'grep -Fx "$ANDROID_HOME/emulator" "$GITHUB_PATH" || exit 93\n'
               'exit 47')
        github_path = root / "github-path"
        env = {**os.environ, "ANDROID_HOME": str(sdk), "RUNNER_TEMP": str(root),
               "EVIDENCE_DIR": str(root / "evidence"), "GITHUB_PATH": str(github_path),
               "PATH": "/usr/bin:/bin"}
        script = Path(__file__).with_name("start_emulator.sh")
        result = subprocess.run(["bash", str(script)], env=env,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(47, result.returncode, result.stderr)
        self.assertEqual([str(platform), str(emulator)], github_path.read_text().splitlines())
        # Missing SDK adb must not proceed to the AVD/emulator path.
        (platform / "adb").unlink()
        github_path.unlink()
        result = subprocess.run(["bash", str(script)], env=env,
                                capture_output=True, text=True, timeout=10)
        self.assertNotEqual(0, result.returncode)
        self.assertNotEqual(47, result.returncode)
        self.assertFalse(github_path.exists())

    def test_fixture_adb_requires_sole_emulator_changed_boot_and_bounded_call(self):
        # Mock executable verifies shell orchestration only; no actual ADB,
        # device root, KVM or network operations occur in this unit test.
        root = Path(self.tmp.name)
        adb_stub = root / "adb"
        adb_stub.write_text("""#!/bin/sh
if [ "$1" = devices ]; then
  printf 'List of devices attached\n%s\n' "$FAKE_DEVICES"
  exit 0
fi
test "$1" = -s && test "$2" = emulator-5554 || exit 90
shift 2
case "$*" in
  "shell cat /proc/sys/kernel/random/boot_id") printf '%s\n' "$FAKE_BOOT_ID" ;;
  "shell getprop sys.boot_completed") echo 1 ;;
  "wait-for-device") sleep 4 ;;
  *) exit 91 ;;
esac
""")
        adb_stub.chmod(0o755)
        helper = Path(__file__).with_name("adb_fixture.sh")
        prior = "11111111-1111-1111-1111-111111111111"
        current = "22222222-2222-2222-2222-222222222222"
        env = {**os.environ, "PATH": str(root) + ":/usr/bin:/bin",
               "GITHUB_ENV": str(root / "github-env"),
               "FAKE_DEVICES": "emulator-5554 device product:sdk",
               "FAKE_BOOT_ID": current}

        def run(body, **changes):
            return subprocess.run(["bash", "-ec", 'source "$1"; ' + body,
                                   "fixture-probe", str(helper), prior],
                                  env={**env, **changes}, capture_output=True,
                                  text=True, timeout=8)

        result = run('fixture_select_emulator; fixture_wait_for_new_boot "$2" 1')
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("ANDROID_SERIAL=emulator-5554", (root / "github-env").read_text())
        self.assertNotEqual(0, run("fixture_select_emulator",
                                 FAKE_DEVICES="physical-device device").returncode)
        self.assertNotEqual(0, run("fixture_select_emulator",
                                 FAKE_DEVICES="emulator-5554 device\nphysical-device device").returncode)
        stale = run('fixture_select_emulator; fixture_wait_for_new_boot "$2" 1',
                    FAKE_BOOT_ID=prior)
        self.assertNotEqual(0, stale.returncode)
        self.assertIn("changed boot ID", stale.stderr)
        # A stuck wait is a failure, not a successful synthetic device result.
        bounded = run('fixture_select_emulator; fixture_adb 1s wait-for-device')
        self.assertEqual(124, bounded.returncode)

    def test_offline_reconnect_retains_same_emulator_and_changed_boot_id(self):
        root = Path(self.tmp.name)
        stub = root / "adb"
        reconnected = root / "reconnected"
        stub.write_text("""#!/bin/sh
if [ "$1" = devices ]; then
  echo 'List of devices attached'
  if [ -f "$FAKE_RECONNECTED" ]; then echo 'emulator-5554 device'; else echo 'emulator-5554 offline'; fi
  exit 0
fi
test "$1" = -s && test "$2" = emulator-5554 || exit 90
shift 2
case "$*" in
  "reconnect offline") touch "$FAKE_RECONNECTED" ;;
  "shell cat /proc/sys/kernel/random/boot_id") echo 22222222-2222-2222-2222-222222222222 ;;
  "shell getprop sys.boot_completed") echo 1 ;;
  *) exit 91 ;;
esac
""")
        stub.chmod(0o755)
        helper = Path(__file__).with_name("adb_fixture.sh")
        env = {**os.environ, "PATH": str(root) + ":/usr/bin:/bin",
               "FAKE_RECONNECTED": str(reconnected)}
        result = subprocess.run(["bash", "-ec",
                                 'source "$1"; FIXTURE_SERIAL=emulator-5554; fixture_wait_for_new_boot "$2" 5',
                                 "fixture-probe", str(helper), "11111111-1111-1111-1111-111111111111"],
                                env=env, capture_output=True, text=True, timeout=8)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(reconnected.exists())

    def test_direct_remount_requires_actual_certificate_readback_and_metadata(self):
        # Host-only stub: it inspects the actual script's bounded behavior.
        # A real hosted emulator still must perform the CA write and APK HTTPS.
        root = Path(self.tmp.name)
        stub = root / "adb"
        log = root / "commands"
        cert = b"synthetic fixture CA bytes"
        cert_file = root / "fixture-ca"
        cert_file.write_bytes(cert)
        stub.write_text("""#!/bin/sh
if [ "$1" = devices ]; then
  echo 'List of devices attached'
  echo 'emulator-5554 device'
  exit 0
fi
test "$1" = -s && test "$2" = emulator-5554 || exit 90
shift 2
printf '%s\n' "$*" >> "$FAKE_LOG"
case "$*" in
  remount)
    if [ "$FAKE_REMOUNT" = needs_reboot ] && [ ! -f "$FAKE_REBOOTED" ]; then
      echo 'Now reboot your device for settings to take effect'
    elif [ "$FAKE_REMOUNT" = fails ]; then
      echo 'remount operation refused' ; exit 1
    else
      echo 'remount succeeded'
    fi ;;
  reboot) touch "$FAKE_REBOOTED" ;;
  "shell cat /proc/sys/kernel/random/boot_id")
     if [ -f "$FAKE_REBOOTED" ]; then
       echo 22222222-2222-2222-2222-222222222222
     else
       echo 11111111-1111-1111-1111-111111111111
     fi ;;
  "shell getprop sys.boot_completed") echo 1 ;;
  root|wait-for-device) exit 0 ;;
  "shell id -u") echo 0 ;;
  "shell ls /system/etc/security/cacerts") echo bbbbbbbb.0 ;;
  "shell ls -Zd /system/etc/security/cacerts/bbbbbbbb.0") echo "u:object_r:system_file:s0 /system/etc/security/cacerts/bbbbbbbb.0" ;;
  "shell test -f /system/etc/security/cacerts/aaaaaaaa.0") exit 0 ;;
  "exec-out cat /system/etc/security/cacerts/aaaaaaaa.0")
      if [ "$FAKE_TRUST_BYTES" = wrong ]; then echo wrong; else cat "$FAKE_CA"; fi ;;
  "shell stat -c %a:%u:%g /system/etc/security/cacerts/aaaaaaaa.0") echo "$FAKE_MODE" ;;
  "shell ls -Zd /system/etc/security/cacerts/aaaaaaaa.0") echo "$FAKE_CONTEXT /system/etc/security/cacerts/aaaaaaaa.0" ;;
  *) exit 91 ;;
esac
""")
        stub.chmod(0o755)
        helper = Path(__file__).with_name("adb_fixture.sh")
        env = {**os.environ, "PATH": str(root) + ":/usr/bin:/bin",
               "EVIDENCE_DIR": str(root), "FAKE_LOG": str(log),
               "FAKE_REBOOTED": str(root / "rebooted"),
               "FAKE_CA": str(cert_file), "FAKE_MODE": "644:0:0",
               "FAKE_CONTEXT": "u:object_r:system_file:s0",
               "FAKE_TRUST_BYTES": "okay", "FAKE_REMOUNT": "okay"}
        script = ('source "$1"; fixture_select_emulator; fixture_remount_system; '
                  'peer=$(fixture_peer_ca_context /system/etc/security/cacerts/aaaaaaaa.0); '
                  'fixture_verify_ca /system/etc/security/cacerts/aaaaaaaa.0 "$2" "$peer"')

        def run(**changes):
            log.unlink(missing_ok=True)
            (root / "rebooted").unlink(missing_ok=True)
            return subprocess.run(["bash", "-ec", script, "fixture-probe",
                                   str(helper), hashlib.sha256(cert).hexdigest()],
                                  env={**env, **changes}, capture_output=True,
                                  text=True, timeout=10)

        direct = run()
        self.assertEqual(0, direct.returncode, direct.stderr)
        self.assertNotIn("reboot", log.read_text())
        self.assertIn("exec-out cat", log.read_text())
        self.assertNotIn("disable-verity", log.read_text())
        for change in ({"FAKE_TRUST_BYTES": "wrong"}, {"FAKE_MODE": "777:0:0"},
                       {"FAKE_MODE": "644:2000:2000"},
                       {"FAKE_CONTEXT": "u:object_r:unlabeled:s0"},
                       {"FAKE_REMOUNT": "fails"}):
            self.assertNotEqual(0, run(**change).returncode, change)
        explicit = run(FAKE_REMOUNT="needs_reboot")
        self.assertEqual(0, explicit.returncode, explicit.stderr)
        commands = log.read_text().splitlines()
        self.assertEqual(1, commands.count("reboot"))
        self.assertEqual(2, commands.count("remount"))
        self.assertNotIn("disable-verity", commands)

    def test_pinned_manifest_has_distinct_same_package_artifacts(self):
        m = json.loads(Path(__file__).with_name("signed-candidates.json").read_text())
        self.assertEqual("xyz.fenever.assistant.native", m["package"])
        self.assertEqual((76, 77), (m["old"]["code"], m["new"]["code"]))
        self.assertNotEqual(m["old"]["apk_sha256"], m["new"]["apk_sha256"])
        for field in ["official_certificate_sha256"]:
            self.assertRegex(m[field], r"^[0-9a-f]{64}$")
        self.assertEqual(sha(b"fixture"), hashlib.sha256(b"fixture").hexdigest())

if __name__ == "__main__":
    unittest.main()
