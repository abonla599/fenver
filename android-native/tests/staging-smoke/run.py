"""Local-only, disposable emulator smoke. Never install or clear an app."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import socketserver
import subprocess
import sys
import threading
import time

ORIGIN = "https://127.0.0.1:18443"
PACKAGE = "xyz.fenever.assistant.native.staging.p" + hashlib.sha256(ORIGIN.encode()).hexdigest()[:24]
FLOW = Path(__file__).with_name("gate.yaml")
REMOTE = "tcp:18443"
VERSION = "2.14.0"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def command(*args, timeout=15):
    result = subprocess.run(args, check=True, timeout=timeout, text=True,
                            stdout=subprocess.PIPE, stdin=subprocess.DEVNULL,
                            env=dict(os.environ, MAESTRO_CLI_NO_ANALYTICS="1",
                                     MAESTRO_CLI_ANALYSIS_NOTIFICATION_DISABLED="true",
                                     MAESTRO_DISABLE_UPDATE_CHECK="true"))
    return result.stdout.strip()


class RejectTLS(socketserver.BaseRequestHandler):
    def handle(self):
        # Only count TLS handshake records. Never store or decode payloads.
        self.request.settimeout(2)
        try:
            if self.request.recv(1) == b"\x16":
                self.server.attempts += 1
                time.sleep(4)  # expose the pending state before closing
        except OSError:
            pass


def run(serial, digest):
    require(re.fullmatch(r"emulator-[0-9]+", serial), "local emulator required")
    require(re.fullmatch(r"[0-9a-f]{64}", digest), "expected trusted staging SHA-256")
    require(FLOW.read_text(encoding="utf8").splitlines()[0] == "appId: " + PACKAGE,
            "flow package mismatch")
    require(not any(os.getenv(k) for k in ("ADB_SERVER_SOCKET", "ANDROID_ADB_SERVER_ADDRESS",
                                          "ANDROID_ADB_SERVER_PORT")), "use default local adb")
    devices = command("adb", "devices").splitlines()
    require(devices == ["List of devices attached", serial + "\tdevice"],
            "connect only the specified disposable emulator")

    def adb(*args):
        return command("adb", "-s", serial, *args)

    require(adb("shell", "getprop", "ro.kernel.qemu") == "1", "emulator check failed")
    require(adb("shell", "am", "get-current-user") == "0", "expected primary user")
    path = adb("shell", "pm", "path", PACKAGE)
    match = re.fullmatch(r"package:(/data/app/[A-Za-z0-9_./=~+-]+/base\.apk)", path)
    require(match, "expected a single installed staging APK")
    installed = adb("shell", "sha256sum", match[1]).split()
    require(installed == [digest, match[1]], "installed APK mismatch")
    require(not adb("reverse", "--list"), "start with no reverse mappings")
    require(command("maestro", "--version") == VERSION, "unexpected Maestro version")
    print("Verified", PACKAGE, digest, flush=True)

    with socketserver.TCPServer(("127.0.0.1", 0), RejectTLS) as server:
        server.attempts = 0
        local = "tcp:" + str(server.server_address[1])
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            adb("reverse", "--no-rebind", REMOTE, local)
            try:
                print(command("maestro", "--device", serial, "test", str(FLOW), timeout=120))
                require(server.attempts == 2, "expected exactly two TLS connections")
            finally:
                adb("reverse", "--remove", REMOTE)
        finally:
            server.shutdown()
            worker.join()
            print("TLS attempts:", server.attempts)
    print("PASS staging gate and retry")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--serial", required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    try:
        run(args.serial, args.sha256)
    except subprocess.TimeoutExpired as exc:
        sys.exit(f"TIMEOUT after {exc.timeout}s: {exc.cmd[0]}")
    except subprocess.CalledProcessError as exc:
        print(exc.stdout or "")
        sys.exit(f"FAIL {exc.cmd[0]} exited {exc.returncode}")
    except (OSError, RuntimeError) as exc:
        sys.exit(f"BLOCKED/FAIL {exc}")
