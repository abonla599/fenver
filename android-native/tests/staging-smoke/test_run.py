"""Host guard and socket checks only. No Android UI pass is inferred."""
import socket
import subprocess
import unittest
from unittest.mock import patch

import run


class Smoke(unittest.TestCase):
    serial = "emulator-5554"
    digest = "a" * 64
    path = "/data/app/~~stub/xyz.test-aaa==/base.apk"

    def setUp(self):
        self.calls = []
        environment = patch.dict(run.os.environ, {}, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        guard = patch.object(subprocess, "run", side_effect=AssertionError("host tests cannot run CLI"))
        guard.start()
        self.addCleanup(guard.stop)
        self.outputs = {
            "devices": "List of devices attached\n" + self.serial + "\tdevice",
            "ro.kernel.qemu": "1",
            "get-current-user": "0",
            run.PACKAGE: "package:" + self.path,
            self.path: self.digest + "  " + self.path,
            "--list": "",
            "--version": "2.14.0",
        }

    def fake(self, *args, **kwargs):
        self.calls.append(args)
        if "--no-rebind" in args:
            self.port = int(args[-1].split(":")[1])
        elif "test" in args:
            if self.timeout:
                raise subprocess.TimeoutExpired(args, kwargs["timeout"])
            for _ in range(self.count):
                with socket.create_connection(("127.0.0.1", self.port), timeout=6) as conn:
                    conn.sendall(b"\x16")
                    self.assertEqual(conn.recv(1), b"")
            return "fake"
        elif "--remove" not in args:
            return self.outputs[args[-1]]
        return ""

    def execute(self, count=2, timeout=False):
        self.count, self.timeout = count, timeout
        with patch.object(run, "command", self.fake), patch.object(run.time, "sleep"), patch("builtins.print"):
            run.run(self.serial, self.digest)

    def test_refuse_unsafe_target_before_mapping(self):
        for key, bad in [("devices", self.outputs["devices"] + "\nphone\tdevice"),
                         ("ro.kernel.qemu", "0"), ("get-current-user", "10"),
                         (run.PACKAGE, "package:" + self.path + "\npackage:split.apk"),
                         (self.path, "b" * 64 + "  " + self.path),
                         ("--list", "already mapped"), ("--version", "2.0.0")]:
            with self.subTest(key=key), patch.dict(self.outputs, {key: bad}):
                with self.assertRaises(RuntimeError):
                    self.execute()
                self.assertFalse(any("--no-rebind" in call for call in self.calls))

    def test_exact_maestro_version(self):
        self.assertEqual(run.VERSION, "2.14.0")
        for version in ("1.40.3", "2.14.1", "2.14.0-beta", "2.14.0\n2.15.0", ""):
            with self.subTest(version=version), patch.dict(self.outputs, {"--version": version}):
                with self.assertRaisesRegex(RuntimeError, "unexpected Maestro version"):
                    self.execute()
                self.assertFalse(any("--no-rebind" in call or "test" in call
                                     for call in self.calls))

    def test_non_emulator(self):
        with self.assertRaises(RuntimeError):
            run.run("phone", self.digest)

    def test_two_connections(self):
        self.execute()
        self.assertEqual(self.calls[-1][-2:], ("--remove", run.REMOTE))

    def test_stale_error_cannot_pass(self):
        with self.assertRaisesRegex(RuntimeError, "exactly two"):
            self.execute(count=1)
        self.assertEqual(self.calls[-1][-2:], ("--remove", run.REMOTE))

    def test_timeout(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            self.execute(timeout=True)
        self.assertEqual(self.calls[-1][-2:], ("--remove", run.REMOTE))


if __name__ == "__main__":
    unittest.main()
