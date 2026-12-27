#!/usr/bin/env python3
"""Manually run an isolated Fenver development/staging server, never production."""

import argparse
import getpass
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import ssl
import sys

REPO = Path(__file__).resolve().parents[1]
PORTS = {"staging": 18000, "dev": 18001}
MARKER = ".fenver-nonproduction.json"
TOKEN_RECORD = ".test-token.sha256"
MANIFEST = {"environment": "nonproduction", "updates": "disabled"}
TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{32,128}\Z")
PRIVATE_NETWORKS = tuple(ipaddress.IPv4Network(x) for x in
                         ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
OS_ENV = {"PATH", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PATHEXT",
          "PROCESSOR_ARCHITECTURE", "PROCESSOR_IDENTIFIER", "NUMBER_OF_PROCESSORS",
          "LANG", "LC_ALL", "LC_CTYPE", "TERM", "TZ"}

class Refused(RuntimeError):
    """Only fixed, non-secret messages are raised at the boundary."""


def _linked(path):
    return path.is_symlink() or getattr(path, "is_junction", lambda: False)()


def _regular(path):
    return path.is_file() and not _linked(path) and path.stat().st_nlink == 1


def _read_small(path, maximum=4096):
    if not _regular(path):
        raise Refused("Unsafe nonproduction file.")
    with path.open("rb") as f:
        blob = f.read(maximum + 1)
    if len(blob) > maximum:
        raise Refused("Unexpected nonproduction file contents.")
    return blob


def _exclusive_file(path, data):
    # Create a previously absent private file; never overwrite user/production state.
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def _validate_tree(root):
    # Do not follow symlinks/junctions or linked live databases. No file is loaded here.
    def unreadable(_error):
        raise Refused("Cannot verify the nonproduction data tree.")
    for current, dirs, files in os.walk(root, followlinks=False, onerror=unreadable):
        for name in dirs:
            p = Path(current) / name
            if _linked(p) or not p.is_dir():
                raise Refused("Nonproduction root contains linked directories.")
        for name in files:
            p = Path(current) / name
            if name.lower() == ".env":
                raise Refused("Do not copy .env into the nonproduction root.")
            if not _regular(p):
                raise Refused("Nonproduction root contains linked or unsafe files.")


def _known_production_paths(inherited):
    # Read the code-owned inventory, not live files, and never print override values.
    # app.core.paths is a stdlib-only definition module; no store imports here.
    backend = str(REPO / "backend")
    if backend not in sys.path:
        sys.path.insert(0, backend)
    from app.core.paths import DATA_PATH_ENV_VARS
    names = {"DATA_ROOT", "BACKEND_LOG_PATH", *DATA_PATH_ENV_VARS.values()}
    for name in names:
        value = inherited.get(name, "").strip()
        if not value:
            continue
        path = Path(value).expanduser().resolve()
        yield path
        # These two sibling trees derive from their respective configured file.
        if name == "USERS_DB_PATH":
            yield path.parent / "avatars"
        elif name == "PROVIDERS_DB_PATH":
            yield path.parent / "provider_keys.json"
        elif name == "USER_FEEDBACK_FILE":
            yield path.parent / "user_feedback_images"


def prepare_root(workspace, stage, inherited=None):
    if stage not in PORTS:
        raise Refused("Only dev or staging is supported.")
    raw = Path(workspace).expanduser().absolute()
    base = raw.resolve()
    if raw != base or base == REPO or base in REPO.parents or REPO in base.parents:
        raise Refused("Select a dedicated nonproduction directory outside the source checkout.")
    for protected in _known_production_paths(inherited or {}):
        if base == protected or base in protected.parents or protected in base.parents:
            raise Refused("Nonproduction workspace overlaps an inherited data location.")
    # Ensure no existing component aliases a different on-disk tree.
    for p in (raw, *raw.parents):
        if _linked(p):
            raise Refused("Nonproduction workspace must not use links or junctions.")
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    root = base / stage
    if _linked(root):
        raise Refused("Nonproduction stage root must not be a link.")
    root.mkdir(exist_ok=True, mode=0o700)
    marker = root / MARKER
    expected = {"schema": 1, "stage": stage, "workspace": str(base)}
    if marker.exists():
        try:
            actual = json.loads(_read_small(marker))
        except (ValueError, UnicodeError):
            raise Refused("Invalid nonproduction directory marker.") from None
        if actual != expected:
            raise Refused("Nonproduction root already belongs to a different scope.")
    else:
        if any(root.iterdir()):
            raise Refused("Will not reuse a nonempty unmarked directory.")
        _exclusive_file(marker, json.dumps(expected).encode("utf-8"))
    _validate_tree(root)
    # This invalid *runtime* manifest intentionally prevents fallback to checked-in
    # production APK metadata; staging APKs are explicitly installed/tested.
    data = root / "data"
    data.mkdir(exist_ok=True, mode=0o700)
    manifest = data / "version.json"
    if manifest.exists():
        try:
            actual = json.loads(_read_small(manifest))
        except (ValueError, UnicodeError):
            raise Refused("Nonproduction update manifest has changed.") from None
        if actual != MANIFEST:
            raise Refused("Nonproduction update manifest must remain disabled.")
    else:
        _exclusive_file(manifest, json.dumps(MANIFEST).encode("utf-8"))
    for name in ("home", "tmp", "logs", "launcher", "certs"):
        (root / name).mkdir(exist_ok=True, mode=0o700)
    return root


def _can_prompt_for_token():
    if not sys.stdin.isatty():
        return False
    if os.name != "nt":
        return True
    # Windows NUL (including subprocess.DEVNULL) is a character device and can
    # claim to be a tty. getpass would wait on a console that stdin is not using.
    # Only an actual console input handle is eligible for an interactive prompt.
    import ctypes
    from ctypes import wintypes
    import msvcrt

    try:
        mode = wintypes.DWORD()
        get_console_mode = ctypes.windll.kernel32.GetConsoleMode
        get_console_mode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        get_console_mode.restype = wintypes.BOOL
        return bool(get_console_mode(msvcrt.get_osfhandle(sys.stdin.fileno()), ctypes.byref(mode)))
    except (OSError, ValueError):
        return False


def stage_token(stage, root, inherited):
    env_name = f"FENVER_{stage.upper()}_ACCESS_TOKEN"
    token = inherited.get(env_name, "")
    if not token and _can_prompt_for_token():
        token = getpass.getpass(f"{stage} test token (hidden): ")
    if not TOKEN_RE.fullmatch(token or ""):
        raise Refused("Provide a separate 32-128 character random test token.")
    if token == inherited.get("ACCESS_TOKEN"):
        raise Refused("Test token must not be the inherited production token.")
    other = "dev" if stage == "staging" else "staging"
    if token == inherited.get(f"FENVER_{other.upper()}_ACCESS_TOKEN"):
        raise Refused("Dev and staging require different test tokens.")
    digest = hashlib.sha256(token.encode("ascii")).hexdigest()
    _check_other_digest(stage, root, digest)
    return token, digest


def _check_other_digest(stage, root, digest):
    other = "dev" if stage == "staging" else "staging"
    sibling = root.parent / other / TOKEN_RECORD
    if sibling.exists():
        try:
            if _linked(sibling.parent):
                raise Refused("Unsafe sibling nonproduction marker.")
            saved = _read_small(sibling, 128).decode("ascii").strip()
        except UnicodeError:
            raise Refused("Invalid sibling nonproduction token marker.") from None
        if not re.fullmatch(r"[0-9a-f]{64}", saved):
            raise Refused("Invalid sibling nonproduction token marker.")
        if digest == saved:
            raise Refused("Dev and staging require different test tokens.")


def _record_test_digest(stage, root, digest, acquire, release):
    # Serialize sibling check-and-write across concurrently starting dev/staging.
    # This short-lived lock is under their dedicated workspace, not the production root.
    credential_dir = root.parent / ".credential-lock"
    if _linked(credential_dir):
        raise Refused("Unsafe nonproduction credential lock.")
    credential_dir.mkdir(exist_ok=True, mode=0o700)
    held = acquire(str(credential_dir), service="fenver-nonproduction-credential")
    try:
        _check_other_digest(stage, root, digest)
        # Keep only a hash, not a token; update by private atomic replacement.
        import tempfile
        fd, temp = tempfile.mkstemp(prefix=".token-", dir=root)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(digest.encode("ascii"))
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp, root / TOKEN_RECORD)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
    finally:
        release(held)


def clean_environment(inherited, stage, root, host, token, tls, real_memory, preview_current_chat=False,
                      preview_history_revision_required=False):
    # Allowlist OS essentials only: no inherited app paths, proxy, provider,
    # embedding, redis, Cloudflare, Docker, model cache or credential variables.
    result = {k: v for k, v in inherited.items() if k.upper() in OS_ENV}
    home, tmp = str(root / "home"), str(root / "tmp")
    result.update({
        "HOME": home, "USERPROFILE": home, "LOCALAPPDATA": home, "APPDATA": home,
        "TMP": tmp, "TEMP": tmp, "TMPDIR": tmp,
        "XDG_CACHE_HOME": home, "HF_HOME": home, "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1", "PYTHON_DOTENV_DISABLED": "1",
        "DATA_ROOT": str(root), "AUTH_MODE": "enforced", "ACCESS_TOKEN": token,
        "AUTH_COOKIE_SECURE": "1" if tls else "0", "ADMIN_REAUTH_REQUIRED": "1",
        "HOST": host, "PORT": str(PORTS[stage]), "REGISTRATION_OPEN": "0",
        "USE_FAKE_STORE": "false" if real_memory else "true",
        "RELEASE_MANIFEST_PATH": str(root / "data" / "version.json"),
        "APK_CACHE_DIR": str(root / "data" / "apk"),
        "BACKEND_LOG_PATH": str(root / "logs" / "backend.log"),
        "FENVER_DEVICE_CONTEXT_ENABLED": "0",
        # Do not probe or operate a production/shared Docker daemon. The
        # existing sandbox constructor treats unsupported Docker endpoint as unavailable.
        "DOCKER_HOST": "disabled://fenver-nonproduction",
    })
    # Release candidate acceptance is explicitly opt-in and isolated. Never
    # carry any experiment flag from the launching machine's environment.
    if preview_current_chat:
        result["FENVER_EXPERIMENTAL_CURRENT_CHAT_TEXT_STREAM"] = "1"
    # Rehearse the mixed-client history migration in a separate test root.
    # This is not production readiness evidence and never inherits the flag.
    if preview_history_revision_required:
        result["FENVER_HISTORY_REVISION_REQUIRED"] = "1"
    return result


def endpoints(root, stage, lan_host=None, tls_cert=None, tls_key=None):
    host = "127.0.0.1"
    if lan_host:
        try:
            ip = ipaddress.IPv4Address(lan_host)
        except ValueError:
            raise Refused("LAN binding requires an explicit private IPv4 address.") from None
        if not any(ip in network for network in PRIVATE_NETWORKS):
            raise Refused("LAN binding requires an explicit private IPv4 address.")
        host = str(ip)
    if bool(tls_cert) != bool(tls_key) or (lan_host and not tls_cert):
        raise Refused("LAN binding requires test HTTPS certificate and key together.")
    tls = {}
    if tls_cert:
        paths = []
        for value in (tls_cert, tls_key):
            candidate = Path(value)
            if candidate.is_absolute():
                raise Refused("Test TLS files must be relative to the stage certs directory.")
            path = (root / "certs" / candidate).resolve()
            if (root / "certs") not in path.parents or not _regular(path):
                raise Refused("Test TLS files must live inside the isolated certs directory.")
            paths.append(path)
        # Check readable/valid certificate before touching the app or port.
        try:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(str(paths[0]), str(paths[1]))
        except (ssl.SSLError, OSError):
            raise Refused("Invalid test TLS certificate/key.") from None
        tls = {"ssl_certfile": str(paths[0]), "ssl_keyfile": str(paths[1])}
    return host, PORTS[stage], tls


def _listen(host, port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if os.name == "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, port))
        sock.listen(socket.SOMAXCONN)
    except OSError:
        sock.close()
        raise Refused("Nonproduction port/address is unavailable; no service was stopped.") from None
    return sock


def run(args):
    # -I prevents injected PYTHONPATH/user-site code before the clean app imports.
    if not sys.flags.isolated:
        raise Refused("Use python -I deploy/run_nonproduction.py <stage>.")
    inherited = dict(os.environ)
    workspace = args.workspace
    if workspace is None:
        workspace = str(Path.home() / ".fenver-nonproduction")
    root = prepare_root(workspace, args.stage, inherited)
    if args.prepare:
        print(f"Prepared private {args.stage} root: {root}")
        return 0
    token, digest = stage_token(args.stage, root, inherited)
    host, port, tls = endpoints(root, args.stage, args.lan_host, args.tls_cert, args.tls_key)
    env = clean_environment(inherited, args.stage, root, host, token, tls, args.real_memory,
                            preview_current_chat=args.preview_current_chat,
                            preview_history_revision_required=args.preview_history_revision_required)
    os.environ.clear()
    os.environ.update(env)
    del inherited, env, token
    # The existing production lock implementation is reused, not replaced.
    # A separate launcher lock guards imports before app lifespan's data-root lock.
    sys.path.insert(0, str(REPO / "backend"))
    from app.core.data_root import acquire_data_root_lock, release_data_root_lock
    launcher = acquire_data_root_lock(str(root / "launcher"), service=f"fenver-{args.stage}-launcher")
    try:
        # Detect a surviving/independently-started app before import mutations.
        preflight = acquire_data_root_lock(str(root), service=f"fenver-{args.stage}-preflight")
        release_data_root_lock(preflight)
        with _listen(host, port) as sock:
            _record_test_digest(args.stage, root, digest,
                                acquire_data_root_lock, release_data_root_lock)
            # All app imports happen after isolated environment, scope and bound socket.
            import uvicorn
            from app.main import app

            @app.middleware("http")
            async def nonproduction_identity(request, call_next):
                response = await call_next(request)
                response.headers["X-Fenver-Environment"] = args.stage
                return response

            print(f"Fenver {args.stage}: {'https' if tls else 'http'}://{host}:{port}")
            print(f"Data root: {root} (manual isolated server; Ctrl-C to stop)")
            print("Memory: real store (offline local model cache)" if args.real_memory
                  else "Memory: synthetic in-memory test store; not persistence acceptance")
            server = uvicorn.Server(uvicorn.Config(app, host=host, port=port,
                workers=1, proxy_headers=False, access_log=False, **tls))
            server.run(sockets=[sock])
            return 0 if server.started else 1
    finally:
        release_data_root_lock(launcher)


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("stage", choices=tuple(PORTS))
    # Resolve the default only when no explicit workspace was supplied. In a
    # scrubbed Windows environment, Path.home() may not be available.
    result.add_argument("--workspace", help="Dedicated root (default: ~/.fenver-nonproduction).")
    result.add_argument("--prepare", action="store_true", help="Create isolated root without starting a server.")
    result.add_argument("--lan-host", help="Explicit RFC1918 private IPv4; requires test TLS.")
    result.add_argument("--tls-cert", help="Test certificate relative to stage/certs/")
    result.add_argument("--tls-key", help="Test private key relative to stage/certs/")
    result.add_argument("--real-memory", action="store_true", help="Use isolated persistent memory and offline local model cache.")
    result.add_argument("--preview-current-chat", action="store_true",
                        help="Opt in to current-transcript text-only editing/regeneration in this isolated test process.")
    result.add_argument("--preview-history-revision-required", action="store_true",
                        help="Rehearse strict history revisions only in this isolated test process; not a production release approval.")
    return result


if __name__ == "__main__":
    try:
        raise SystemExit(run(parser().parse_args()))
    except (Refused, OSError, RuntimeError) as exc:
        # Existing lock helper may include a path/PID only; never echo arbitrary
        # inherited/credential/decoder messages on a failed launch.
        print(str(exc) if isinstance(exc, Refused) else "Nonproduction startup failed safely; check isolated root, dependencies and port.", file=sys.stderr)
        raise SystemExit(2) from None
