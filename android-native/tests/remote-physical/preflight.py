"""Fail-closed leased-device staging route preflight, not physical UI acceptance.

Only read an independently authorized ADB-over-TLS lease's installed staging
package. The optional probe forwards a single staging port to a private host
loopback TLS-rejection fixture. It does not establish trusted TLS or log in.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import socketserver
import subprocess
import sys
from dataclasses import dataclass
from typing import Callable

ORIGIN = "https://127.0.0.1:18443"
PACKAGE = "xyz.fenever.assistant.native.staging.p" + hashlib.sha256(ORIGIN.encode()).hexdigest()[:24]
REMOTE = "tcp:18443"
LEASE_FIELDS = {"provider", "transport", "serial", "lease_ref", "test_only", "expires_utc"}
# Default local ADB only. A lease is independently connected via the provider,
# never by this script. No ambient ADB server or device selector override.
# Allow for bounded ADB calls before and after the operator-controlled window.
PROBE_MARGIN = 100
CLEANUP_MARGIN = 50
ADB_OVERRIDES = ("ADB_SERVER_SOCKET", "ANDROID_ADB_SERVER_ADDRESS", "ANDROID_ADB_SERVER_PORT",
                 "ADB_SERVER_PORT", "ANDROID_SERIAL", "ADB_TRACE", "ADB_VENDOR_KEYS")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def utcnow():
    return dt.datetime.now(dt.timezone.utc)


def load_lease(path, serial, confirm, now, reserve=0):
    require(re.fullmatch(r"(?:[A-Za-z0-9._-]{1,180}:[0-9]{1,5}|adb-[A-Za-z0-9._-]{1,180})", serial)
            and not serial.startswith("emulator-"), "explicit remote lease serial required")
    if ":" in serial:
        require(1 <= int(serial.rsplit(":", 1)[1]) <= 65535, "invalid remote serial port")
    require(path.is_file() and not path.is_symlink(), "regular local lease attestation required")
    with path.open("rb") as stream:
        raw = stream.read(4097)
    require(len(raw) <= 4096, "invalid lease attestation")
    try:
        def unique(pairs):
            out = {}
            for key, value in pairs:
                require(key not in out, "invalid lease attestation")
                out[key] = value
            return out
        lease = json.loads(raw, object_pairs_hook=unique)
        require(isinstance(lease, dict) and set(lease) == LEASE_FIELDS, "invalid lease attestation")
        require(isinstance(lease["expires_utc"], str), "invalid lease expiry")
        expiry = dt.datetime.strptime(lease["expires_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    except (ValueError, UnicodeError, TypeError) as exc:
        raise RuntimeError("invalid lease attestation") from exc
    require(lease["provider"] == "android-device-streaming" and lease["transport"] == "adb-over-tls"
            and lease["serial"] == serial and lease["test_only"] is True,
            "operator-attested disposable ADB-over-TLS lease required")
    require(isinstance(lease["lease_ref"], str) and re.fullmatch(r"[A-Za-z0-9._-]{1,64}", lease["lease_ref"])
            and confirm == lease["lease_ref"], "confirm the non-secret lease reference")
    require(reserve < (expiry - now()).total_seconds() <= 1800,
            "lease expired, exceeds 30 minutes, or insufficient time for cleanup")
    return expiry


def verify_local_apk(apk, digest):
    require(re.fullmatch(r"[0-9a-f]{64}", digest), "expected trusted staging APK SHA-256")
    require(apk.is_file() and not apk.is_symlink(), "regular local staging APK required")
    sha = hashlib.sha256()
    with apk.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
    require(sha.hexdigest() == digest, "local staging APK digest mismatch")


def command(*args):
    # No shell interpolation; do not print device stdout, stderr or lease details.
    # The already-connected local ADB client needs only OS path/home/temp
    # settings; do not pass project credentials or provider configuration.
    allowed = {"PATH", "HOME", "TMPDIR", "TEMP", "TMP", "USERPROFILE", "SYSTEMROOT",
               "WINDIR", "LANG", "LC_ALL", "ANDROID_HOME", "ANDROID_SDK_ROOT"}
    env = {key: value for key, value in os.environ.items() if key.upper() in allowed}
    return subprocess.run(args, check=True, timeout=10, text=True, env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          stdin=subprocess.DEVNULL).stdout.strip()


def transport_for(serial):
    require(not any(os.getenv(k) for k in ADB_OVERRIDES), "default local ADB only; clear overrides")
    lines = command("adb", "devices", "-l").splitlines()
    require(len(lines) == 2 and lines[0] == "List of devices attached", "connect only the approved lease")
    parts = lines[1].split()
    require(len(parts) > 2 and parts[:2] == [serial, "device"]
            and not any(x.startswith("usb:") for x in parts[2:]), "approved remote device not uniquely online")
    ids = [x.removeprefix("transport_id:") for x in parts[2:] if x.startswith("transport_id:")]
    require(len(ids) == 1 and re.fullmatch(r"[1-9][0-9]{0,9}", ids[0]), "explicit ADB transport id required")
    return ids[0]


@dataclass(frozen=True)
class Target:
    serial: str
    transport: str
    expiry: dt.datetime
    now: Callable[[], dt.datetime]

    def adb(self, *args):
        require(self.now() < self.expiry, "lease expired")
        return command("adb", "-t", self.transport, *args)

    def verify_binding(self):
        require(self.now() < self.expiry and transport_for(self.serial) == self.transport,
                "lease transport changed")
        require(self.adb("get-serialno") == self.serial, "lease device serial changed")


def verify_installed(target, digest):
    target.verify_binding()
    for prop in ("ro.kernel.qemu", "ro.boot.qemu"):
        require(target.adb("shell", "getprop", prop) in ("", "0"), "expected non-emulator lease")
    require(target.adb("shell", "getprop", "sys.boot_completed") == "1", "device not ready")
    sdk = target.adb("shell", "getprop", "ro.build.version.sdk")
    require(re.fullmatch(r"[0-9]{2}", sdk) and int(sdk) >= 24, "unsupported device SDK")
    require(target.adb("shell", "am", "get-current-user") == "0", "expected primary test user")
    path = target.adb("shell", "pm", "path", PACKAGE)
    # Only the exact origin-derived staging package in a single APK; no split,
    # production package or path traversal. PM output itself is untrusted.
    match = re.fullmatch(r"package:(/data/app/(?:[A-Za-z0-9_=~+-]+/)*"
                         + re.escape(PACKAGE) + r"-[A-Za-z0-9_=~+-]+/base\.apk)", path)
    require(match, "expected one installed loopback staging APK")
    require(target.adb("shell", "sha256sum", match[1]).split() == [digest, match[1]],
            "installed staging APK SHA-256 mismatch")
    require(not target.adb("reverse", "--list"), "start with no reverse mappings")


class ClientHello(socketserver.BaseRequestHandler):
    def handle(self):
        # Inspect only the TLS record header + handshake type. Never respond,
        # decrypt, persist or read user payload, or pretend TLS was established.
        self.request.settimeout(1)
        prefix = b""
        try:
            while len(prefix) < 6:
                chunk = self.request.recv(6 - len(prefix))
                if not chunk:
                    break
                prefix += chunk
        except OSError:
            pass
        self.server.valid = (len(prefix) == 6 and prefix[0] == 22 and prefix[1] == 3
                             and prefix[2] <= 4 and 4 <= int.from_bytes(prefix[3:5], "big") <= 16384
                             and prefix[5] == 1)


def mapping_owned(listing, local):
    fields = listing.split()
    # The producer's first column is transport metadata, not the selector.
    # An independent exact target binding was verified before this query.
    return len(listing.splitlines()) == 1 and len(fields) == 3 and fields[1:] == [REMOTE, local]


def cleanup(target, local):
    try:
        target.verify_binding()
        listing = target.adb("reverse", "--list")
        if not listing:
            return
        require(mapping_owned(listing, local), "uncertain reverse mapping ownership")
        target.adb("reverse", "--remove", REMOTE)
        require(not target.adb("reverse", "--list"), "reverse mapping not clean")
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        raise RuntimeError("reverse cleanup unverified; inspect only the approved lease or return it") from exc


def probe_reverse(target, digest, seconds):
    # No production or existing listener is reused: ephemeral host loopback only.
    with socketserver.TCPServer(("127.0.0.1", 0), ClientHello) as server:
        server.valid = False
        server.timeout = seconds
        local = "tcp:" + str(server.server_address[1])
        verify_installed(target, digest)
        require((target.expiry - target.now()).total_seconds() > seconds + PROBE_MARGIN,
                "insufficient lease time for probe and cleanup")
        try:
            target.adb("reverse", "--no-rebind", REMOTE, local)
            target.verify_binding()
            require(mapping_owned(target.adb("reverse", "--list"), local), "reverse mapping unverified")
            require((target.expiry - target.now()).total_seconds() > seconds + CLEANUP_MARGIN,
                    "insufficient lease time after reverse mapping")
            print("Tap the isolated staging connection once; TLS rejection is expected.", flush=True)
            server.handle_request()
            require(server.valid, "no valid TLS ClientHello observed within probe window")
        finally:
            cleanup(target, local)
    return "PASS: loopback TLS ClientHello reached fixture; TLS trust/UI untested"


def run(serial, digest, apk, lease, confirm, probe_seconds=None, now=utcnow):
    require(probe_seconds is None or (type(probe_seconds) is int and 5 <= probe_seconds <= 60),
            "probe timeout must be 5–60 seconds")
    expiry = load_lease(lease, serial, confirm, now, 0 if probe_seconds is None else probe_seconds + PROBE_MARGIN)
    verify_local_apk(apk, digest)
    target = Target(serial, transport_for(serial), expiry, now)
    verify_installed(target, digest)
    if probe_seconds is None:
        return "READY: operator-attested staging lease; reverse untested"
    return probe_reverse(target, digest, probe_seconds)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--apk", required=True, type=Path)
    parser.add_argument("--lease-attestation", required=True, type=Path)
    parser.add_argument("--confirm-lease", required=True, help="non-secret local lease reference, not a credential")
    parser.add_argument("--probe-seconds", type=int, help="opt into one isolated TLS-rejection route probe")
    args = parser.parse_args()
    try:
        print(run(args.serial, args.sha256, args.apk, args.lease_attestation, args.confirm_lease, args.probe_seconds))
    except (OSError, subprocess.SubprocessError):
        sys.exit("BLOCKED/FAIL host or approved transport operation unavailable")
    except RuntimeError as exc:
        sys.exit("BLOCKED/FAIL " + str(exc))
