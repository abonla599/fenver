"""Host-only acceptance tests. No real ADB, lease, or device is used."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import subprocess

import preflight as p


class Preflight(unittest.TestCase):
    serial = "localhost:39871"  # synthetic local endpoint reported by an approved ADB transport
    transport = "23"
    now = dt.datetime(2026, 12, 28, 3, 0, tzinfo=dt.timezone.utc)

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.apk = self.root / "fixture.apk"
        self.apk.write_bytes(b"synthetic staging fixture")
        self.digest = hashlib.sha256(self.apk.read_bytes()).hexdigest()
        self.lease = self.root / "lease.json"
        self.record = {"provider": "android-device-streaming", "transport": "adb-over-tls",
                       "serial": self.serial, "lease_ref": "fixture-lease", "test_only": True,
                       "expires_utc": "2026-12-28T03:20:00Z"}
        self.path = "/data/app/~~stub/" + p.PACKAGE + "-xyz==/base.apk"
        self.calls = []
        self.reverse = ""
        self.send = b"\x16\x03\x03\x00\x20\x01"
        self.fail_add = False
        self.rebind = False
        self.replace_mapping = False
        self.changed_target = False
        self.outputs = {
            ("get-serialno",): self.serial,
            ("shell", "getprop", "ro.kernel.qemu"): "",
            ("shell", "getprop", "ro.boot.qemu"): "0",
            ("shell", "getprop", "sys.boot_completed"): "1",
            ("shell", "getprop", "ro.build.version.sdk"): "34",
            ("shell", "am", "get-current-user"): "0",
            ("shell", "pm", "path", p.PACKAGE): "package:" + self.path,
            ("shell", "sha256sum", self.path): self.digest + "  " + self.path,
        }
        env = patch.dict(os.environ, {}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        forbid = patch.object(subprocess, "run", side_effect=AssertionError("never run real ADB in tests"))
        forbid.start()
        self.addCleanup(forbid.stop)
        cmd = patch.object(p, "command", self.fake)
        cmd.start()
        self.addCleanup(cmd.stop)

    def fake(self, *args):
        self.calls.append(args)
        if args == ("adb", "devices", "-l"):
            if self.changed_target:
                return "List of devices attached\nother:1234 device transport_id:24"
            return self.inventory
        self.assertEqual(args[:3], ("adb", "-t", self.transport))
        suffix = args[3:]
        if suffix == ("reverse", "--list"):
            return self.reverse
        if suffix[:2] == ("reverse", "--no-rebind"):
            self.assertEqual(suffix[2], p.REMOTE)
            self.assertEqual(self.reverse, "")
            self.reverse = "UsbFfs " + " ".join(suffix[2:])
            if self.fail_add:
                raise RuntimeError("synthetic ambiguous add")
            if self.send is not None:
                port = int(suffix[3][4:])
                with socket.create_connection(("127.0.0.1", port), timeout=1) as connection:
                    connection.sendall(self.send)
            if self.rebind:
                self.changed_target = True
            if self.replace_mapping:
                self.reverse = "UsbFfs tcp:18443 tcp:1"
            return ""
        if suffix == ("reverse", "--remove", p.REMOTE):
            self.reverse = ""
            return ""
        return self.outputs[suffix]

    @property
    def inventory(self):
        return "List of devices attached\n" + self.serial + " device product:fixture model:fixture device:fixture transport_id:" + self.transport

    def execute(self, probe=False, timeout=5, confirm="fixture-lease", record=None):
        self.lease.write_text(json.dumps(self.record if record is None else record), encoding="utf-8")
        return p.run(self.serial, self.digest, self.apk, self.lease, confirm,
                     probe_seconds=timeout if probe else None, now=lambda: self.now)

    def assert_no_mapping(self):
        self.assertFalse(any("--no-rebind" in x or "--remove" in x for x in self.calls))

    def test_check_read_only(self):
        self.assertEqual(self.execute(), "READY: operator-attested staging lease; reverse untested")
        self.assert_no_mapping()
        self.assertTrue(all(x == ("adb", "devices", "-l") or x[1:3] == ("-t", self.transport) for x in self.calls))

    def test_refuse_lease_before_device_access(self):
        for change in ({"serial": "other:1234"}, {"transport": "cleartext"}, {"provider": "unverified"},
                       {"test_only": False}, {"expires_utc": "2026-12-28T02:59:00Z"},
                       {"expires_utc": "2026-12-29T03:00:00Z"}, {"lease_ref": "wrong"},
                       {"secret": "not allowed"}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                self.execute(record=dict(self.record, **change))
            self.assertEqual(self.calls, [])
        with self.assertRaises(RuntimeError):
            self.execute(confirm="wrong")
        self.assertEqual(self.calls, [])

    def test_reject_environment_and_apk_digest_mismatch_before_adb(self):
        with patch.dict(os.environ, {"ADB_SERVER_SOCKET": "tcp:somewhere"}), self.assertRaises(RuntimeError):
            self.execute()
        self.apk.write_bytes(b"different")
        with self.assertRaises(RuntimeError):
            self.execute()
        self.assertEqual(self.calls, [])

    def test_inventory_failures(self):
        good = self.inventory
        for bad in (good + "\nother:1234 device transport_id:24", good.replace(" device ", " offline ", 1),
                    good.replace(" transport_id:23", ""), good.replace(" product:", " usb:1-2 product:"),
                    good.replace(self.serial, "emulator-5554")):
            with self.subTest(bad=bad), patch.object(Preflight, "inventory", new=property(lambda _: bad)):
                with self.assertRaises(RuntimeError):
                    self.execute(probe=True)
                self.assert_no_mapping()

    def test_reject_device_and_installed_package(self):
        for key, value in ((('get-serialno',), 'other'), (('shell', 'getprop', 'ro.kernel.qemu'), '1'),
                           (('shell', 'getprop', 'ro.boot.qemu'), '1'), (('shell', 'am', 'get-current-user'), '10'),
                           (('shell', 'getprop', 'sys.boot_completed'), '0'),
                           (('shell', 'pm', 'path', p.PACKAGE), 'package:/data/app/another/base.apk'),
                           (('shell', 'pm', 'path', p.PACKAGE), 'package:' + self.path + '\npackage:split.apk'),
                           (('shell', 'sha256sum', self.path), 'b'*64 + ' ' + self.path)):
            with self.subTest(key=key), patch.dict(self.outputs, {key: value}), self.assertRaises(RuntimeError):
                self.execute(probe=True)
            self.assert_no_mapping()
        self.reverse = "UsbFfs tcp:18443 tcp:12345"
        with self.assertRaises(RuntimeError):
            self.execute(probe=True)
        self.assert_no_mapping()

    def test_probe_clienthello_and_exact_cleanup(self):
        self.assertEqual(self.execute(probe=True), "PASS: loopback TLS ClientHello reached fixture; TLS trust/UI untested")
        self.assertEqual(self.reverse, "")
        adds = [x for x in self.calls if "--no-rebind" in x]
        removes = [x for x in self.calls if "--remove" in x]
        self.assertEqual(len(adds), 1)
        self.assertEqual(removes, [("adb", "-t", self.transport, "reverse", "--remove", p.REMOTE)])
        self.assertFalse(any("--remove-all" in x or "kill-server" in x for x in self.calls))

    def test_probe_malformed_tls_rejected_cleanup(self):
        self.send = b"GET / "
        with self.assertRaisesRegex(RuntimeError, "TLS"):
            self.execute(probe=True)
        self.assertEqual(self.reverse, "")

    def test_probe_timeout_cleanup(self):
        self.send = None
        with self.assertRaisesRegex(RuntimeError, "TLS"):
            self.execute(probe=True)
        self.assertEqual(self.reverse, "")

    def test_ambiguous_add_removes_only_exact_mapping(self):
        self.fail_add = True
        with self.assertRaises(RuntimeError):
            self.execute(probe=True)
        self.assertEqual(self.reverse, "")

    def test_target_changes_never_remove(self):
        self.rebind = True
        with self.assertRaisesRegex(RuntimeError, "cleanup"):
            self.execute(probe=True)
        self.assertNotEqual(self.reverse, "")
        self.assertFalse(any("--remove" in x for x in self.calls))

    def test_mapping_changes_never_remove(self):
        self.replace_mapping = True
        with self.assertRaisesRegex(RuntimeError, "cleanup"):
            self.execute(probe=True)
        self.assertEqual(self.reverse, "UsbFfs tcp:18443 tcp:1")
        self.assertFalse(any("--remove" in x for x in self.calls))

    def test_lease_recheck_before_mapping_after_slow_validation(self):
        original = p.verify_installed
        count = 0
        def slow(*args):
            nonlocal count
            original(*args)
            count += 1
            if count == 2:
                self.now += dt.timedelta(minutes=19, seconds=30)
        with patch.object(p, "verify_installed", slow), self.assertRaisesRegex(RuntimeError, "lease time"):
            self.execute(probe=True)
        self.assert_no_mapping()

    def test_duplicate_json_fields_rejected_before_device_access(self):
        self.lease.write_text(json.dumps(self.record)[:-1] + ',"test_only":true}', encoding="utf-8")
        with self.assertRaises(RuntimeError):
            p.run(self.serial, self.digest, self.apk, self.lease, "fixture-lease", now=lambda: self.now)
        self.assertEqual(self.calls, [])

    def test_short_lease_refuse_probe_before_adb(self):
        record = dict(self.record, expires_utc="2026-12-28T03:00:30Z")
        with self.assertRaises(RuntimeError):
            self.execute(probe=True, record=record)
        self.assertEqual(self.calls, [])


class CommandBoundary(unittest.TestCase):
    def test_subprocess_receives_no_provider_credentials_or_shell(self):
        output = subprocess.CompletedProcess(("adb", "devices", "-l"), 0, stdout="readonly", stderr="")
        with patch.dict(os.environ, {"PATH": "/test/bin", "HOME": "/no-user-data",
                                    "FENVER_ACCESS_TOKEN": "synthetic-token", "OPENAI_API_KEY": "synthetic-key"}, clear=True), \
                patch.object(subprocess, "run", return_value=output) as command:
            self.assertEqual(p.command("adb", "devices", "-l"), "readonly")
        args, kwargs = command.call_args
        self.assertEqual(args, (("adb", "devices", "-l"),))
        self.assertEqual(kwargs["env"], {"PATH": "/test/bin", "HOME": "/no-user-data"})
        self.assertFalse(kwargs.get("shell", False))
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)


if __name__ == "__main__":
    unittest.main()
