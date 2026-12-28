"""Real host TLS/fixture requests; mocked ADB guards. Not Android UI evidence."""
import http.client
import json
from pathlib import Path
import ssl
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import trusted_fixture as trusted


class TrustedFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.bundle = Path(cls.tmp.name) / "bundle"
        trusted.prepare(cls.bundle)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def request(self, server, context, method, path, body=None, token=None):
        conn = http.client.HTTPSConnection("127.0.0.1", server.server_address[1],
                                          context=context, timeout=5)
        headers = {"Host": trusted.AUTHORITY}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        try:
            conn.request(method, path, json.dumps(body) if body is not None else None, headers)
            response = conn.getresponse()
            return response.status, response.getheader("X-Fenver-Environment"), response.read()
        finally:
            conn.close()

    def test_certificate_is_real_name_checked_and_not_publicly_trusted(self):
        ctx = ssl.create_default_context(cafile=str(self.bundle / "ca.pem"))
        with trusted.running_fixture(self.bundle) as server:
            # It is a normal chain. A client without this exact synthetic CA rejects it.
            with self.assertRaises(ssl.SSLCertVerificationError):
                self.request(server, ssl.create_default_context(), "GET", "/health")
            # Verify SAN by using a different host identity on the same loopback socket.
            import socket
            with socket.create_connection(server.server_address, timeout=5) as raw:
                with self.assertRaises(ssl.SSLCertVerificationError):
                    ctx.wrap_socket(raw, server_hostname="localhost")
            self.assertEqual(self.request(server, ctx, "GET", "/health")[0:2], (200, "staging"))
            self.assertEqual(server.scenario.counts["health"], 1)

    def test_good_exact_once_scenario_and_canonical_history(self):
        ctx = ssl.create_default_context(cafile=str(self.bundle / "ca.pem"))
        with trusted.running_fixture(self.bundle) as server:
            s = server.scenario
            self.assertFalse(s.complete())
            self.assertEqual(self.request(server, ctx, "GET", "/health")[0], 200)
            login = {"username": s.username, "password": s.password}
            code, marker, raw = self.request(server, ctx, "POST", "/v1/auth/login", login)
            self.assertEqual((code, marker), (200, "staging"))
            token = json.loads(raw)["token"]
            self.assertEqual(self.request(server, ctx, "GET", "/v1/models", token=token)[0], 200)
            sess = self.request(server, ctx, "POST", "/v1/sessions?model=" + trusted.MODEL,
                                token=token)
            self.assertEqual(sess[0], 200)
            sid = json.loads(sess[2])["session_id"]
            payload = {"session_id": sid, "provider": trusted.MODEL, "model": trusted.MODEL,
                       "messages": [{"role": "user", "content": trusted.PROMPT}], "attachments": []}
            code, marker, raw = self.request(server, ctx, "POST", "/v1/chat/stream", payload, token)
            self.assertEqual((code, marker), (200, "staging"))
            frames = [json.loads(line[6:]) for line in raw.decode().splitlines() if line.startswith("data: ")]
            self.assertEqual([f["type"] for f in frames], ["start", "content", "content", "done"])
            self.assertEqual("".join(f["text"] for f in frames[1:-1]), trusted.REPLY)
            self.assertFalse(s.complete(), "HTTP stream alone is not canonical reconciliation")
            hist = self.request(server, ctx, "GET", "/v1/sessions/" + sid, token=token)
            self.assertEqual(hist[0], 200)
            rows = json.loads(hist[2])["messages"]
            self.assertEqual([(r["role"], r["content"]) for r in rows],
                             [("user", trusted.PROMPT), ("assistant", trusted.REPLY)])
            self.assertEqual(rows[0]["message_ref"], frames[0]["user_message_ref"])
            self.assertEqual(rows[1]["message_id"], frames[-1]["message_id"])
            self.assertTrue(s.complete())

    def test_reject_unverified_login_wrong_bearer_and_duplicate(self):
        ctx = ssl.create_default_context(cafile=str(self.bundle / "ca.pem"))
        with trusted.running_fixture(self.bundle) as server:
            s = server.scenario
            login = {"username": s.username, "password": s.password}
            self.assertEqual(self.request(server, ctx, "POST", "/v1/auth/login", login)[0], 403)
            self.assertEqual(self.request(server, ctx, "GET", "/health")[0], 200)
            self.assertEqual(self.request(server, ctx, "POST", "/v1/auth/login",
                                          {"username": s.username, "password": "invalid"})[0], 401)
            self.assertEqual(self.request(server, ctx, "GET", "/v1/models", token="invalid")[0], 401)
            token = json.loads(self.request(server, ctx, "POST", "/v1/auth/login", login)[2])["token"]
            self.assertEqual(self.request(server, ctx, "POST", "/v1/auth/login", login)[0], 409)
            self.assertEqual(self.request(server, ctx, "POST", "/v1/sessions?model=real", token=token)[0], 400)
            self.assertFalse(s.complete())

    def test_fixture_never_retains_root_private_key(self):
        self.assertFalse((self.bundle / "ca.key").exists())
        self.assertEqual(self.bundle.stat().st_mode & 0o777, 0o700)
        self.assertEqual((self.bundle / "server.key").stat().st_mode & 0o777, 0o600)

    def test_duplicate_stream_and_legacy_put_cannot_pass(self):
        ctx = ssl.create_default_context(cafile=str(self.bundle / "ca.pem"))
        with trusted.running_fixture(self.bundle) as server:
            s = server.scenario
            self.request(server, ctx, "GET", "/health")
            login = {"username": s.username, "password": s.password}
            token = json.loads(self.request(server, ctx, "POST", "/v1/auth/login", login)[2])["token"]
            self.request(server, ctx, "GET", "/v1/models", token=token)
            self.request(server, ctx, "POST", "/v1/sessions?model=" + trusted.MODEL, token=token)
            sid = trusted.SESSION
            self.assertEqual(self.request(server, ctx, "GET", "/v1/sessions/" + sid, token=token)[0], 200)
            self.assertEqual(s.counts["canonical"], 0)
            payload = {"session_id": sid, "provider": trusted.MODEL, "model": trusted.MODEL,
                       "messages": [{"role": "user", "content": trusted.PROMPT}], "attachments": []}
            self.assertEqual(self.request(server, ctx, "POST", "/v1/chat/stream", payload, token)[0], 200)
            self.assertEqual(self.request(server, ctx, "GET", "/v1/sessions/" + sid, token=token)[0], 200)
            self.assertTrue(s.complete())
            self.assertEqual(self.request(server, ctx, "POST", "/v1/chat/stream", payload, token)[0], 409)
            self.assertEqual(self.request(server, ctx, "PUT", "/v1/sessions/" + sid + "/messages",
                                          {"messages": []}, token)[0], 404)
            self.assertFalse(s.complete())
            self.assertEqual(s.counts["stream"], 1)

    def test_invalid_uploaded_bundle_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            outside = Path(tmp) / "bundle"
            outside.mkdir(mode=0o700)
            for name in trusted.BUNDLE_FILES:
                (outside / name).symlink_to(self.bundle / name)
            with self.assertRaisesRegex(RuntimeError, "non-fresh or non-local"):
                trusted.check_bundle(outside)

    def test_preflight_checks_trusted_exact_apex_cert_and_never_mutates(self):
        import hashlib
        serial, digest = "emulator-5554", "a" * 64
        apk = "/data/app/~~test/xyz.test-abc==/base.apk"
        cert = "/apex/com.android.conscrypt/cacerts/" + trusted.certificate_filename(self.bundle)
        ca_sha = hashlib.sha256((self.bundle / "ca.pem").read_bytes()).hexdigest()
        outputs = {
            ("adb", "devices"): "List of devices attached\n" + serial + "\tdevice",
            ("adb", "-s", serial, "emu", "avd", "name"): "fenver_ci_api34\nOK",
            ("adb", "-s", serial, "shell", "getprop", "ro.kernel.qemu"): "1",
            ("adb", "-s", serial, "shell", "getprop", "ro.build.version.sdk"): "34",
            ("adb", "-s", serial, "shell", "id", "-u"): "2000",
            ("adb", "-s", serial, "shell", "getenforce"): "Enforcing",
            ("adb", "-s", serial, "shell", "getprop", "ro.boot.verifiedbootstate"): "yellow",
            ("adb", "-s", serial, "shell", "am", "get-current-user"): "0",
            ("adb", "-s", serial, "shell", "pm", "path", trusted.rejection.PACKAGE): "package:" + apk,
            ("adb", "-s", serial, "shell", "sha256sum", apk): digest + "  " + apk,
            ("adb", "-s", serial, "reverse", "--list"): "",
            ("maestro", "--version"): trusted.rejection.VERSION,
            ("adb", "-s", serial, "shell", "sha256sum", cert): ca_sha + "  " + cert,
        }
        with patch.dict(trusted.os.environ, {}, clear=True), patch.object(trusted, "assert_isolation"), \
                patch.object(trusted, "command", side_effect=lambda *args: outputs[args]) as runner:
            trusted.preflight(serial, digest, self.bundle)
            self.assertEqual(runner.call_args_list[-1].args, ("adb", "-s", serial, "shell", "sha256sum", cert))
            with patch.dict(outputs, {("adb", "-s", serial, "shell", "getprop", "ro.boot.verifiedbootstate"): "green"}):
                trusted.preflight(serial, digest, self.bundle)
            for key, wrong in [(("adb", "-s", serial, "shell", "sha256sum", cert), "b" * 64 + "  " + cert),
                               (("adb", "-s", serial, "shell", "sha256sum", apk), "b" * 64 + "  " + apk),
                               (("adb", "-s", serial, "emu", "avd", "name"), "other\nOK"),
                               (("adb", "devices"), "List of devices attached\n" + serial + "\tdevice\nphone\tdevice"),
                               (("adb", "-s", serial, "reverse", "--list"), "preexisting mapping"),
                               (("adb", "-s", serial, "shell", "id", "-u"), "0"),
                               (("adb", "-s", serial, "shell", "getenforce"), "Permissive"),
                               (("adb", "-s", serial, "shell", "getenforce"), ""),
                               (("adb", "-s", serial, "shell", "getprop", "ro.boot.verifiedbootstate"), "orange"),
                               (("adb", "-s", serial, "shell", "getprop", "ro.boot.verifiedbootstate"), "red"),
                               (("adb", "-s", serial, "shell", "getprop", "ro.boot.verifiedbootstate"), "")]:
                with self.subTest(key=key), patch.dict(outputs, {key: wrong}):
                    with patch.object(trusted, "drive_maestro") as drive, \
                            patch.object(trusted, "running_fixture", side_effect=AssertionError("fixture must not start")) as server:
                        with self.assertRaises(RuntimeError):
                            trusted.run_acceptance(serial, digest, self.bundle)
                        drive.assert_not_called()
                        server.assert_not_called()
            self.assertTrue(all(c.args in outputs for c in runner.call_args_list))

    def test_acceptance_cleanup_on_failed_driver(self):
        with patch.object(trusted, "preflight"), patch.object(trusted, "command", return_value="") as adb, \
                patch.object(trusted, "drive_maestro", side_effect=RuntimeError("synthetic error")):
            with self.assertRaisesRegex(RuntimeError, "synthetic error"):
                trusted.run_acceptance("emulator-5554", "a" * 64, self.bundle)
            self.assertEqual(adb.call_args_list[0].args[:5], ("adb", "-s", "emulator-5554", "reverse", "--no-rebind"))
            self.assertEqual(adb.call_args_list[-1].args, ("adb", "-s", "emulator-5554", "reverse", "--remove", trusted.rejection.REMOTE))

    def test_driver_uses_private_java_home_and_no_inherited_secret_env(self):
        scenario = trusted.Scenario()
        paths = []

        def fake(args, **kwargs):
            env = kwargs["env"]
            home = Path(env["HOME"])
            flow = Path(args[-1])
            paths.extend([home, flow])
            self.assertEqual(home.stat().st_mode & 0o777, 0o700)
            self.assertEqual(flow.stat().st_mode & 0o777, 0o600)
            self.assertEqual(env["JAVA_TOOL_OPTIONS"], f"-Duser.home={home}")
            self.assertEqual(env["XDG_STATE_HOME"], str(home / ".local/state"))
            self.assertNotIn("HTTP_PROXY", env)
            self.assertNotIn("API_TOKEN", env)
            self.assertIn(scenario.password, flow.read_text(encoding="utf8"))
            return subprocess.CompletedProcess(args, 0, b"synthetic stdout", b"synthetic stderr")

        with patch.dict(trusted.os.environ, {"CI": "true", "PATH": "/usr/bin", "HTTP_PROXY": "synthetic",
                                             "API_TOKEN": "synthetic", "JAVA_TOOL_OPTIONS": "-Dtest=unsafe"}, clear=True), \
                patch.object(subprocess, "run", side_effect=fake):
            trusted.drive_maestro("emulator-5554", scenario)
        self.assertEqual(len(paths), 2)
        self.assertTrue(all(not p.exists() for p in paths))

    def test_flow_is_fixed_except_generated_synthetic_login(self):
        scenario = trusted.Scenario()
        flow = trusted.render_flow(scenario)
        self.assertIn(scenario.username, flow)
        self.assertIn(scenario.password, flow)
        self.assertIn("https://127\\.0\\.0\\.1:18443", flow)
        self.assertIn(trusted.PROMPT, flow)
        self.assertIn(trusted.REPLY, flow)
        self.assertNotIn(scenario.token, flow)
        self.assertNotIn("clearState: true", flow)
        self.assertNotIn("fenever.xyz", flow)



    def _dual_login(self, server, ctx, account):
        code, _, raw = self.request(server, ctx, "POST", "/v1/auth/login",
                                    {"username": account.username, "password": account.password})
        self.assertEqual(code, 200)
        body = json.loads(raw)
        self.assertEqual(body["user_id"], account.owner)
        return body["token"]

    def _dual_identity(self, server, ctx, token, account):
        code, _, raw = self.request(server, ctx, "GET", "/v1/auth/me", token=token)
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(raw)["user_id"], account.owner)

    def _dual_history(self, server, ctx, token, account):
        code, _, raw = self.request(server, ctx, "GET", "/v1/sessions/" + account.session, token=token)
        self.assertEqual(code, 200)
        body = json.loads(raw)
        self.assertEqual(body["session_id"], account.session)
        rows = body["messages"]
        self.assertEqual([(r["role"], r["content"]) for r in rows],
                         [("user", account.prompt), ("assistant", account.reply)])
        return rows

    def _dual_turn(self, server, ctx, token, account):
        self.assertEqual(self.request(server, ctx, "GET", "/v1/models", token=token)[0], 200)
        code, _, raw = self.request(server, ctx, "GET", "/v1/sessions", token=token)
        self.assertEqual((code, json.loads(raw)["sessions"]), (200, []))
        code, _, raw = self.request(server, ctx, "POST", "/v1/sessions?model=" + trusted.MODEL, token=token)
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(raw)["session_id"], account.session)
        payload = {"session_id": account.session, "provider": trusted.MODEL, "model": trusted.MODEL,
                   "messages": [{"role": "user", "content": account.prompt}], "attachments": []}
        code, _, raw = self.request(server, ctx, "POST", "/v1/chat/stream", payload, token)
        self.assertEqual(code, 200)
        frames = [json.loads(line[6:]) for line in raw.decode().splitlines() if line.startswith("data: ")]
        self.assertEqual("".join(f["text"] for f in frames[1:-1]), account.reply)
        return payload, self._dual_history(server, ctx, token, account)

    def test_dual_account_real_tls_switch_and_canonical_revisit(self):
        ctx = ssl.create_default_context(cafile=str(self.bundle / "ca.pem"))
        with trusted.running_fixture(self.bundle, multi_account=True) as server:
            fixture = server.scenario
            a, b = fixture.accounts
            self.assertNotEqual(a.owner, b.owner)
            self.assertNotEqual(a.session, b.session)
            self.assertEqual(self.request(server, ctx, "GET", "/health")[0], 200)
            ta = self._dual_login(server, ctx, a)
            self._dual_identity(server, ctx, ta, a)
            _, first_a = self._dual_turn(server, ctx, ta, a)
            tb = self._dual_login(server, ctx, b)
            self.assertNotEqual(ta, tb)
            self._dual_identity(server, ctx, tb, b)
            _, first_b = self._dual_turn(server, ctx, tb, b)
            self.assertFalse(fixture.complete(), "two logins alone do not prove returning to account A")
            self.assertNotEqual(first_a, first_b)
            self._dual_identity(server, ctx, ta, a)
            self.assertEqual(self._dual_history(server, ctx, ta, a), first_a)
            self.assertTrue(fixture.complete())
            self.assertEqual(a.counts["stream"], 1)
            self.assertEqual(b.counts["stream"], 1)

    def test_dual_account_rejects_cross_owner_read_and_write(self):
        ctx = ssl.create_default_context(cafile=str(self.bundle / "ca.pem"))
        with trusted.running_fixture(self.bundle, multi_account=True) as server:
            fixture = server.scenario
            a, b = fixture.accounts
            self.request(server, ctx, "GET", "/health")
            ta = self._dual_login(server, ctx, a)
            self._dual_identity(server, ctx, ta, a)
            payload_a, first_a = self._dual_turn(server, ctx, ta, a)
            tb = self._dual_login(server, ctx, b)
            self._dual_identity(server, ctx, tb, b)
            self.assertEqual(self.request(server, ctx, "GET", "/v1/models", token=tb)[0], 200)
            self.assertEqual(self.request(server, ctx, "POST", "/v1/sessions?model=" + trusted.MODEL, token=tb)[0], 200)
            for method, path, body in [
                ("GET", "/v1/sessions/" + a.session, None),
                ("POST", "/v1/chat/stream", payload_a),
                ("PUT", "/v1/sessions/" + a.session + "/messages", {"messages": []}),
            ]:
                code, _, raw = self.request(server, ctx, method, path, body, tb)
                self.assertGreaterEqual(code, 400)
                self.assertNotIn(a.prompt, raw.decode())
                self.assertNotIn(a.reply, raw.decode())
                self.assertNotIn(a.session, raw.decode())
            code, _, raw = self.request(server, ctx, "GET", "/v1/sessions", token=tb)
            self.assertEqual(code, 200)
            self.assertEqual([row["session_id"] for row in json.loads(raw)["sessions"]], [b.session])
            self.assertEqual(self._dual_history(server, ctx, ta, a), first_a)
            self.assertEqual((a.counts["stream"], b.counts["stream"]), (1, 0))
            self.assertFalse(fixture.complete())



    def test_dual_account_wrong_credentials_and_unissued_token(self):
        ctx = ssl.create_default_context(cafile=str(self.bundle / "ca.pem"))
        with trusted.running_fixture(self.bundle, multi_account=True) as server:
            fixture = server.scenario
            a, b = fixture.accounts
            self.request(server, ctx, "GET", "/health")
            self.assertEqual(self.request(server, ctx, "GET", "/v1/auth/me", token=b.token)[0], 401)
            self.assertEqual(self.request(server, ctx, "POST", "/v1/auth/login",
                                          {"username": a.username, "password": b.password})[0], 401)
            ta = self._dual_login(server, ctx, a)
            self.assertEqual(self.request(server, ctx, "POST", "/v1/auth/login",
                                          {"username": b.username, "password": b.password}, token=ta)[0], 403)
            self.assertEqual(self.request(server, ctx, "GET", "/v1/sessions", token="not-issued")[0], 401)
            self.assertEqual(b.counts["login"], 0)
            self.assertFalse(fixture.complete())



    def test_dual_account_same_session_id_keeps_owner_scoped_rows(self):
        ctx = ssl.create_default_context(cafile=str(self.bundle / "ca.pem"))
        with trusted.running_fixture(self.bundle, multi_account=True, shared_session_id=True) as server:
            fixture = server.scenario
            a, b = fixture.accounts
            self.assertEqual(a.session, b.session)
            self.assertNotEqual(a.owner, b.owner)
            self.request(server, ctx, "GET", "/health")
            ta = self._dual_login(server, ctx, a)
            self._dual_identity(server, ctx, ta, a)
            _, rows_a = self._dual_turn(server, ctx, ta, a)
            tb = self._dual_login(server, ctx, b)
            self._dual_identity(server, ctx, tb, b)
            _, rows_b = self._dual_turn(server, ctx, tb, b)
            self.assertNotEqual(rows_a, rows_b)
            self._dual_identity(server, ctx, ta, a)
            self.assertEqual(self._dual_history(server, ctx, ta, a), rows_a)
            self.assertTrue(fixture.complete())


class TrustGuard(unittest.TestCase):
    def test_requires_host_isolation_before_adb(self):
        with patch.dict(trusted.os.environ, {"CI": "true"}, clear=True), \
                patch.object(trusted, "command", return_value="1: lo: <UP>\n2: eth0: <UP>") as call:
            with self.assertRaisesRegex(RuntimeError, "loopback"):
                trusted.assert_isolation()
            self.assertTrue(all(c.args[0] == "ip" for c in call.call_args_list))

    def test_failed_route_probe_is_not_empty(self):
        with patch.dict(trusted.os.environ, {"CI": "true"}, clear=True), \
                patch.object(trusted, "command", side_effect=[
                    "1: lo: <UP,LOWER_UP>", "1: lo: <UP,LOWER_UP>",
                    subprocess.CalledProcessError(1, ["ip"])]) as call:
            with self.assertRaises(subprocess.CalledProcessError):
                trusted.assert_isolation()
            self.assertEqual(call.call_args_list[-1].args, ("ip", "route", "show", "default"))


if __name__ == "__main__":
    unittest.main()
