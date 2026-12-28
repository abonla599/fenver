"""Exercise the hosted script's fail-closed network preflight without a device."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("run-hosted.sh")


class HostedNetworkGuard(unittest.TestCase):
    def test_refuses_before_adb_without_isolation(self):
        for failure in ("not_ci", "other_link", "ipv4_route", "ipv6_route",
                        "ipv4_error", "ipv6_error", "isolated"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                # Provide the APK path so a missing build cannot mask a guard failure.
                script = root / "tests/staging-smoke/run-hosted.sh"
                script.parent.mkdir(parents=True)
                shutil.copyfile(SCRIPT, script)
                apk = root / "app/build/outputs/apk/staging/app-staging.apk"
                apk.parent.mkdir(parents=True)
                apk.write_bytes(b"synthetic")
                reached = root / "adb-reached"
                fake_ip = root / "ip"
                fake_ip.write_text(
                    "#!/bin/sh\n"
                    'case "$*" in\n'
                    '  "-o link show") printf "1: lo: <UP>\\n"; '
                    '[ "$FAILURE" = other_link ] && printf "2: eth0: <UP>\\n"; exit 0 ;;\n'
                    '  "-o link show lo") printf "1: lo: <UP>\\n" ;;\n'
                    '  "route show default") [ "$FAILURE" = ipv4_error ] && exit 2; '
                    '[ "$FAILURE" = ipv4_route ] && '
                    'printf "default via 192.0.2.1\\n"; exit 0 ;;\n'
                    '  "-6 route show default") [ "$FAILURE" = ipv6_error ] && exit 2; '
                    '[ "$FAILURE" = ipv6_route ] && '
                    'printf "default via 2001:db8::1\\n"; exit 0 ;;\n'
                    '  *) exit 1 ;;\n'
                    'esac\n',
                    encoding="utf-8",
                )
                fake_adb = root / "adb"
                fake_adb.write_text('#!/bin/sh\n: > "$REACHED"\nexit 99\n', encoding="utf-8")
                for executable in (fake_ip, fake_adb):
                    executable.chmod(0o700)
                result = subprocess.run(
                    ["bash", str(script)],
                    env=dict(
                        PATH=f"{root}:/usr/bin:/bin",
                        CI="false" if failure == "not_ci" else "true",
                        FAILURE=failure,
                        REACHED=str(reached),
                        HOME=str(root),
                    ),
                    capture_output=True,
                    timeout=10,
                )
                self.assertNotEqual(result.returncode, 0)
                if failure == "isolated":
                    self.assertTrue(reached.exists(), result.stderr)
                    self.assertEqual(result.returncode, 99)
                else:
                    self.assertFalse(reached.exists(), "unsafe namespace reached ADB")


if __name__ == "__main__":
    unittest.main()
