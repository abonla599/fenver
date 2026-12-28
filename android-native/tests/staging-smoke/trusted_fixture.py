"""One-turn loopback TLS fixture for a disposable, pre-trusted AOSP emulator.

No app trust changes, private backend, real model, production URLs or persisted
account data. The host TLS tests exercise this fixture, not the Android UI.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import ssl
import stat
import subprocess
import sys
import tempfile
import threading
import time
import uuid

import run as rejection

AUTHORITY = "127.0.0.1:18443"
MODEL = "fenver-hosted-fixture"
PROMPT = "Hosted QA text only"
REPLY = "Hosted synthetic reply verified"
SESSION = "hosted-isolated-session"
OWNER = "hosted-isolated-owner"
TIMESTAMP = "2026-01-01T00:00:00Z"
BUNDLE_FILES = {"ca.pem", "server.pem", "server.key"}
command = rejection.command
require = rejection.require


def openssl(*args: str, cwd: Path) -> str:
    # Do not trust an inherited OpenSSL config or log generated keys.
    return subprocess.run(
        ["openssl", *args], cwd=cwd, env={"PATH": os.defpath},
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, check=True, timeout=30,
    ).stdout.strip()


def prepare(directory: Path) -> None:
    """Make a unique one-day root/leaf; keep only public root and leaf key."""
    directory.mkdir(mode=0o700, parents=False, exist_ok=False)
    # The directory itself is the confidentiality boundary; no preexisting path.
    # Do not use openssl defaults depending on the machine's config.
    config = directory / "fixture.cnf"
    config.write_text(
        "[req]\ndistinguished_name=dn\nprompt=no\n[dn]\nCN=Fenver disposable fixture\n"
        "[ca]\nbasicConstraints=critical,CA:true,pathlen:0\n"
        "keyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n"
        "[leaf]\nbasicConstraints=critical,CA:false\n"
        "keyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\n"
        "subjectAltName=IP:127.0.0.1\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\n",
        encoding="ascii",
    )
    try:
        openssl("req", "-new", "-newkey", "rsa:2048", "-nodes", "-x509",
                "-days", "1", "-sha256", "-config", "fixture.cnf", "-extensions", "ca",
                "-subj", "/CN=Fenver disposable CA " + secrets.token_hex(8),
                "-keyout", "ca.key", "-out", "ca.pem", cwd=directory)
        openssl("req", "-new", "-newkey", "rsa:2048", "-nodes",
                "-config", "fixture.cnf", "-subj", "/CN=127.0.0.1",
                "-keyout", "server.key", "-out", "server.csr", cwd=directory)
        openssl("x509", "-req", "-in", "server.csr", "-CA", "ca.pem", "-CAkey", "ca.key",
                "-set_serial", "0x" + secrets.token_hex(16), "-days", "1", "-sha256",
                "-extfile", "fixture.cnf", "-extensions", "leaf", "-out", "server.pem", cwd=directory)
        (directory / "server.key").chmod(0o600)
    finally:
        # The private CA key is never used at runtime or copied to Android.
        for name in ("ca.key", "server.csr", "fixture.cnf"):
            (directory / name).unlink(missing_ok=True)
    check_bundle(directory)


def check_bundle(directory: Path) -> ssl.SSLContext:
    flags = directory.lstat()
    require(stat.S_ISDIR(flags.st_mode) and flags.st_uid == os.getuid() and
            stat.S_IMODE(flags.st_mode) == 0o700, "private fresh certificate directory required")
    require({p.name for p in directory.iterdir()} == BUNDLE_FILES, "unexpected certificate bundle files")
    for name in BUNDLE_FILES:
        info = (directory / name).lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and
                0 <= time.time() - info.st_mtime < 86400, "non-fresh or non-local bundle")
        if name == "server.key":
            require(stat.S_IMODE(info.st_mode) == 0o600, "private leaf key mode required")
    openssl("verify", "-CAfile", "ca.pem", "-no-CApath", "-no-CAstore",
            "-purpose", "sslserver", "-verify_ip", "127.0.0.1",
            "server.pem", cwd=directory)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(str(directory / "server.pem"), str(directory / "server.key"))
    return context


class Scenario:
    """In-memory state; callers only pass fixed synthetic text and generated credentials."""
    def __init__(self):
        self.username = "hostedqa" + secrets.token_hex(5)
        self.password = secrets.token_hex(20)
        self.token = secrets.token_hex(32)
        self.user_ref, self.answer_ref, self.message_id, self.run_id = (str(uuid.uuid4()) for _ in range(4))
        self.counts = Counter()
        self.lock = threading.Lock()

    def complete(self) -> bool:
        with self.lock:
            return (self.counts["health"] >= 1 and self.counts["login"] == 1 and
                    self.counts["models"] >= 1 and self.counts["create"] == 1 and
                    self.counts["stream"] == 1 and self.counts["canonical"] >= 1 and
                    self.counts["denied"] == 0)

    def deny(self, status: int):
        self.counts["denied"] += 1
        return status, {"detail": "fixture refused request"}, {}

    def summary(self):
        return dict(session_id=SESSION, title=PROMPT, model=MODEL, created_at=TIMESTAMP)

    def rows(self):
        if not self.counts["stream"]:
            return []
        return [
            dict(role="user", content=PROMPT, message_ref=self.user_ref, created_at=TIMESTAMP),
            dict(role="assistant", content=REPLY, message_ref=self.answer_ref,
                 message_id=self.message_id, model=MODEL, created_at=TIMESTAMP),
        ]

    def request(self, method, path, authorization, payload, cursor=None):
        with self.lock:
            if method == "GET" and path == "/health":
                # Only a credential-free probe can open the gate. An ordinary
                # authenticated health refresh after login may be accepted too.
                if authorization is None:
                    self.counts["health"] += 1
                    return 200, {"status": "ok"}, {}
                if self.counts["login"] == 1 and hmac.compare_digest(authorization, "Bearer " + self.token):
                    return 200, {"status": "ok"}, {}
                return self.deny(401)
            if method == "POST" and path == "/v1/auth/login":
                if not self.counts["health"] or authorization is not None:
                    return self.deny(403)
                if self.counts["login"]:
                    return self.deny(409)
                if payload != {"username": self.username, "password": self.password}:
                    return self.deny(401)
                self.counts["login"] += 1
                return 200, {"token": self.token, "user_id": OWNER, "username": self.username, "role": "user"}, {}
            if not self.counts["login"] or not hmac.compare_digest(authorization or "", "Bearer " + self.token):
                return self.deny(401)
            if method == "GET":
                if path == "/v1/auth/me":
                    return 200, dict(user_id=OWNER, username=self.username, role="user"), {}
                if path == "/v1/auth/avatar":
                    return 200, dict(preset_id="sprout", custom=False, revision="p-sprout", editable=True), {}
                if path == "/v1/models":
                    self.counts["models"] += 1
                    return 200, {"models": [{"id": MODEL, "name": "Hosted fixture", "model": MODEL,
                                            "usable": True, "default": True, "shared": True,
                                            "max_context_k": 8}], "default": MODEL}, {}
                if path == "/v1/tasks":
                    return 200, {"tasks": []}, {}
                if path == "/v1/sessions":
                    return 200, {"sessions": [self.summary()] if self.counts["create"] else []}, {}
                if path == "/v1/sessions/" + SESSION and self.counts["create"]:
                    rows = self.rows()
                    if rows:
                        self.counts["canonical"] += 1
                    digest = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
                    return 200, {**self.summary(), "messages": rows}, {
                        "X-Fenver-History-Revision": digest,
                        "X-Fenver-History-Write-Policy": "revision-required",
                    }
                return self.deny(404)
            if method == "POST" and path.startswith("/v1/sessions"):
                if path not in ("/v1/sessions?model=" + MODEL, "/v1/sessions") or payload is not None:
                    return self.deny(400)
                if self.counts["create"]:
                    return self.deny(409)
                self.counts["create"] += 1
                return 200, {**self.summary(), "messages": []}, {}
            if method == "POST" and path == "/v1/chat/stream":
                # Deliberately one exact ordinary turn, no attachments, tools, or replay.
                expected = {"session_id": SESSION, "provider": MODEL, "model": MODEL,
                            "messages": [{"role": "user", "content": PROMPT}], "attachments": []}
                if not self.counts["create"] or payload != expected or cursor is not None:
                    return self.deny(400)
                if self.counts["stream"]:
                    return self.deny(409)
                self.counts["stream"] += 1
                pivot = len(REPLY) // 2
                frames = [
                    dict(type="start", model=MODEL, message_id=self.message_id, user_message_ref=self.user_ref),
                    dict(type="content", text=REPLY[:pivot]),
                    dict(type="content", text=REPLY[pivot:]),
                    dict(type="done", full_text=REPLY, message_id=self.message_id,
                         model=MODEL, status="completed", resumable=True),
                ]
                raw = b"".join(
                    f"id: {self.run_id}:{i}\ndata: ".encode() +
                    json.dumps(dict(frame, run_id=self.run_id), ensure_ascii=True).encode() + b"\n\n"
                    for i, frame in enumerate(frames, 1)
                )
                return 200, raw, {"Content-Type": "text/event-stream"}
            return self.deny(404)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass  # Never log headers, body or externally controlled path.

    def dispatch(self):
        self.connection.settimeout(6)
        try:
            hosts = self.headers.get_all("Host", [])
            auths = self.headers.get_all("Authorization", [])
            lengths = self.headers.get_all("Content-Length", [])
            cursors = self.headers.get_all("Last-Event-ID", [])
            if hosts != [AUTHORITY] or len(auths) > 1 or len(lengths) > 1 or len(cursors) > 1 or self.headers.get("Transfer-Encoding"):
                raise ValueError("invalid headers")
            n = int(lengths[0]) if lengths else 0
            if not 0 <= n <= 4096 or (self.command == "GET" and n != 0):
                raise ValueError("invalid payload size")
            payload = json.loads(self.rfile.read(n)) if n else None
            result = self.server.scenario.request(self.command, self.path, auths[0] if auths else None,
                                                  payload, cursors[0] if cursors else None)
        except (ValueError, UnicodeError, TimeoutError):
            with self.server.scenario.lock:
                result = self.server.scenario.deny(400)
        status, body, extra = result
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=True, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("X-Fenver-Environment", "staging")
        self.send_header("Content-Type", extra.pop("Content-Type", "application/json"))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        for k, v in extra.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = dispatch


class TLSServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, context: ssl.SSLContext):
        self.context = context
        self.scenario = Scenario()
        super().__init__(("127.0.0.1", 0), Handler)

    def get_request(self):
        raw, address = super().get_request()
        raw.settimeout(5)
        try:
            return self.context.wrap_socket(raw, server_side=True), address
        except BaseException:
            raw.close()
            raise

    def handle_error(self, _request, _address):
        with self.scenario.lock:
            self.scenario.deny(400)


@contextmanager
def running_fixture(directory: Path):
    with TLSServer(check_bundle(directory)) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join()


def assert_isolation() -> None:
    require(os.getenv("CI") == "true", "disposable CI environment required")
    links = command("ip", "-o", "link", "show").splitlines()
    require(len(links) == 1 and re.match(r"^\d+: lo: <", links[0]), "loopback-only namespace required")
    lo = command("ip", "-o", "link", "show", "lo")
    require(re.search(r"<(?:[^>]*,)?UP(?:,|>)", lo), "loopback must be up")
    require(not command("ip", "route", "show", "default"), "unexpected IPv4 default route")
    require(not command("ip", "-6", "route", "show", "default"), "unexpected IPv6 default route")


def certificate_filename(directory: Path) -> str:
    # Android uses the legacy OpenSSL subject-name hash for the system CA path.
    subject_hash = openssl("x509", "-in", "ca.pem", "-subject_hash_old", "-noout", cwd=directory)
    require(re.fullmatch(r"[0-9a-f]{8}", subject_hash), "unexpected certificate filename")
    return subject_hash + ".0"


def preflight(serial: str, digest: str, directory: Path) -> None:
    """No mutation at all until the trusted, isolated emulator matches precisely."""
    assert_isolation()
    check_bundle(directory)
    require(re.fullmatch(r"emulator-[0-9]+", serial), "local emulator required")
    require(re.fullmatch(r"[0-9a-f]{64}", digest), "expected trusted staging SHA-256")
    require(not any(os.getenv(k) for k in ("ADB_SERVER_SOCKET", "ANDROID_ADB_SERVER_ADDRESS",
                                          "ANDROID_ADB_SERVER_PORT")), "use default local adb")
    require(command("adb", "devices").splitlines() ==
            ["List of devices attached", serial + "\tdevice"], "one disposable emulator required")

    def adb(*args):
        return command("adb", "-s", serial, *args)

    require(adb("emu", "avd", "name").splitlines() == ["fenver_ci_api34", "OK"],
            "dedicated hosted API34 AVD required")
    require(adb("shell", "getprop", "ro.kernel.qemu") == "1", "emulator check failed")
    require(adb("shell", "getprop", "ro.build.version.sdk") == "34", "API34 emulator required")
    require(adb("shell", "am", "get-current-user") == "0", "expected primary user")
    path = adb("shell", "pm", "path", rejection.PACKAGE)
    match = re.fullmatch(r"package:(/data/app/[A-Za-z0-9_./=~+-]+/base\.apk)", path)
    require(match, "expected a single installed staging APK")
    require(adb("shell", "sha256sum", match[1]).split() == [digest, match[1]], "installed APK mismatch")
    require(not adb("reverse", "--list"), "start with no reverse mappings")
    require(command("maestro", "--version") == rejection.VERSION, "unexpected Maestro version")
    # Mere presence isn't proof of Android's app-process trust, but absence is
    # sufficient to block this scenario. No root, remount, policy change or
    # user-cert trust override is performed by this script.
    cert = "/apex/com.android.conscrypt/cacerts/" + certificate_filename(directory)
    expected = hashlib.sha256((directory / "ca.pem").read_bytes()).hexdigest()
    require(adb("shell", "sha256sum", cert).split() == [expected, cert],
            "exact ephemeral CA absent from Android 14 system trust store")


def render_flow(scenario: Scenario) -> str:
    # Generated only in the private temporary runner directory. ASCII synthetic
    # text/password ensures no YAML escapes, IME dependency or user-derived data.
    quote = lambda value: json.dumps(value, ensure_ascii=False)
    return f"""appId: {rejection.PACKAGE}
---
- launchApp:
    clearState: false
    permissions:
      all: deny
- extendedWaitUntil:
    visible: "Fenver 独立测试版"
    timeout: 15000
- assertVisible: 'https://127\\.0\\.0\\.1:18443'
- tapOn: "连接测试环境"
- extendedWaitUntil:
    visible: "请输入用户名"
    timeout: 15000
- assertVisible: "请输入密码"
- assertNotVisible: "无法验证测试环境，请检查私有网络、证书及测试服务状态。"
- tapOn: "请输入用户名"
- inputText: {quote(scenario.username)}
- tapOn: "请输入密码"
- inputText: {quote(scenario.password)}
- hideKeyboard
- tapOn:
    text: "^登录$"
    index: 1
- extendedWaitUntil:
    visible: "问问 Fenver"
    timeout: 25000
- extendedWaitUntil:
    visible: "Hosted fixture"
    timeout: 25000
- tapOn: "问问 Fenver"
- inputText: {quote(PROMPT)}
- tapOn: "发送消息"
- extendedWaitUntil:
    visible: {quote(REPLY)}
    timeout: 30000
- assertVisible: {quote(PROMPT)}
- assertNotVisible: "会话同步未确认，请重新打开会话查看。"
"""


def drive_maestro(serial: str, scenario: Scenario):
    with tempfile.TemporaryDirectory(prefix="fenver-hosted-trusted-") as dirname:
        root = Path(dirname)
        flow = root / "trusted.yaml"
        flow.write_text(render_flow(scenario), encoding="utf-8")
        flow.chmod(0o600)
        # Logs and screenshots containing synthetic credentials are deliberately
        # not published, and live under this disposable private HOME.
        home = root / "home"
        home.mkdir(mode=0o700)
        for name in (".local/state/maestro", ".cache", ".config"):
            (home / name).mkdir(mode=0o700, parents=True)
        # Java's user.home does not necessarily follow HOME. Direct both Java
        # and XDG state to the same disposable directory. Inherit no proxy,
        # JVM options, or credentials from the host environment.
        env = {key: os.environ[key] for key in ("PATH", "JAVA_HOME", "ANDROID_HOME", "ANDROID_SDK_ROOT", "CI")
               if key in os.environ}
        env.update(HOME=str(home), XDG_STATE_HOME=str(home / ".local/state"),
                   XDG_CACHE_HOME=str(home / ".cache"), XDG_CONFIG_HOME=str(home / ".config"),
                   JAVA_TOOL_OPTIONS=f"-Duser.home={home}",
                   MAESTRO_CLI_NO_ANALYTICS="true", MAESTRO_CLI_ANALYSIS_NOTIFICATION_DISABLED="true",
                   MAESTRO_DISABLE_UPDATE_CHECK="true")
        result = subprocess.run(["maestro", "--device", serial, "test", str(flow)],
                                env=env, cwd=root, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180,
                                check=False)
        require(result.returncode == 0, "trusted synthetic Maestro flow failed")


def run_acceptance(serial: str, digest: str, directory: Path):
    preflight(serial, digest, directory)

    def adb(*args):
        return command("adb", "-s", serial, *args)

    with running_fixture(directory) as server:
        local = "tcp:" + str(server.server_address[1])
        adb("reverse", "--no-rebind", rejection.REMOTE, local)
        try:
            drive_maestro(serial, server.scenario)
            # The in-memory server observes canonical GET after the final frame,
            # not just the UI seeing text. Bound the wait for this exact turn.
            deadline = time.monotonic() + 10
            while not server.scenario.complete() and time.monotonic() < deadline:
                time.sleep(0.2)
            require(server.scenario.complete(), "one-shot login/chat/readback not proven")
        finally:
            adb("reverse", "--remove", rejection.REMOTE)
        print("Fixture counters:", dict(server.scenario.counts), flush=True)
    print("PASS trusted staging emulator synthetic turn", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    create = sub.add_parser("prepare")
    create.add_argument("--bundle", type=Path, required=True)
    verify = sub.add_parser("run")
    verify.add_argument("--bundle", type=Path, required=True)
    verify.add_argument("--serial", required=True)
    verify.add_argument("--sha256", required=True)
    verify.add_argument("--attest-disposable-avd", required=True, choices=["fenver_ci_api34"])
    args = parser.parse_args()
    try:
        directory = args.bundle.absolute()
        if args.action == "prepare":
            prepare(directory)
            print("Public CA fingerprint (file SHA-256):", hashlib.sha256((directory / "ca.pem").read_bytes()).hexdigest())
            print("Required disposable system CA filename:", certificate_filename(directory))
        else:
            run_acceptance(args.serial, args.sha256, directory)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        # Don't publish process stdout/stderr: generated credentials may appear.
        sys.exit("BLOCKED/FAIL trusted staging: " + (str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__))
