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
