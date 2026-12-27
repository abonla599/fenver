"""Nonproduction launcher: no production state, credentials, ports or processes."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import shutil
import ssl
import subprocess
import sys
import time

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "deploy" / "run_nonproduction.py"
spec = importlib.util.spec_from_file_location("nonproduction_runner", SCRIPT)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

# Synthetic values only; avoid any accidental production credential dependency.
TEST_TOKEN = "staging-fixture-" + "a1b2c3d4e5f6g7h8"
DEV_TOKEN = "dev-fixture-" + "z9y8x7w6v5u4t3s2r1q0"
PROD_TOKEN = "production-fixture-" + "p9p8p7p6p5p4p3p2"


def test_distinct_marked_stages_fixed_ports_and_disabled_update(tmp_path):
    base = tmp_path / "nonproduction"
    one = runner.prepare_root(base, "staging")
    two = runner.prepare_root(base, "dev")
    assert one != two and one.parent == two.parent
    assert runner.endpoints(one, "staging") == ("127.0.0.1", 18000, {})
    assert runner.endpoints(two, "dev") == ("127.0.0.1", 18001, {})
    for stage, root in (("staging", one), ("dev", two)):
        assert json.loads((root / runner.MARKER).read_text())["stage"] == stage
        assert json.loads((root / "data/version.json").read_text()) == runner.MANIFEST
        assert runner.prepare_root(base, stage) == root
        assert not (root / "data/users.json").exists()
    with pytest.raises(runner.Refused):
        runner.prepare_root(base, "production")
    (one / "data/version.json").write_text('{"version":"0.42.0"}')
    with pytest.raises(runner.Refused, match="manifest"):
        runner.prepare_root(base, "staging")


@pytest.mark.parametrize("which", ["DATA_ROOT", "USERS_DB_PATH", "PROVIDERS_DB_PATH",
                                   "BACKEND_LOG_PATH", "UPLOAD_DIR"])
def test_known_production_override_overlap_refuses_before_mkdir(tmp_path, which):
    base = tmp_path / "production"
    override = base if which in ("DATA_ROOT", "UPLOAD_DIR") else base / "nested" / "record.json"
    with pytest.raises(runner.Refused, match="overlaps"):
        runner.prepare_root(base, "staging", {which: str(override)})
    assert not base.exists()


def test_preexisting_nonprod_root_is_not_adopted(tmp_path):
    root = tmp_path / "test" / "staging"
    root.mkdir(parents=True)
    protected = root / "users.json"
    protected.write_bytes(b"synthetic production canary")
    with pytest.raises(runner.Refused, match="unmarked"):
        runner.prepare_root(root.parent, "staging")
    assert protected.read_bytes() == b"synthetic production canary"
    assert not (root / runner.MARKER).exists()


def test_refuse_copied_env_and_linked_runtime_files(tmp_path):
    root = runner.prepare_root(tmp_path / "test", "staging")
    copied_env = root / ".env"
    copied_env.write_text("ACCESS_TOKEN=synthetic-do-not-read")
    with pytest.raises(runner.Refused, match=r"\.env"):
        runner.prepare_root(root.parent, "staging")
    copied_env.unlink()
    target = tmp_path / "synthetic-production.json"
    target.write_bytes(b"canary")
    hardlink = root / "data/users.json"
    try:
        os.link(target, hardlink)
    except OSError:
        pytest.skip("hard links unavailable on this fixture filesystem")
    with pytest.raises(runner.Refused, match="linked"):
        runner.prepare_root(root.parent, "staging")
    assert target.read_bytes() == b"canary"


def test_refuse_unmarked_symlink_stage(tmp_path):
    root = tmp_path / "test"
    root.mkdir()
    outside = tmp_path / "production"
    outside.mkdir()
    try:
        (root / "staging").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks unavailable")
    with pytest.raises(runner.Refused, match="link"):
        runner.prepare_root(root, "staging")
    assert list(outside.iterdir()) == []


def test_only_explicit_test_credentials_and_scrubbed_environment(tmp_path, monkeypatch):
    root = runner.prepare_root(tmp_path / "test", "staging")
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    with pytest.raises(runner.Refused):
        runner.stage_token("staging", root, {"ACCESS_TOKEN": PROD_TOKEN})
    with pytest.raises(runner.Refused, match="production"):
        runner.stage_token("staging", root, {"ACCESS_TOKEN": PROD_TOKEN,
                                            "FENVER_STAGING_ACCESS_TOKEN": PROD_TOKEN})
    with pytest.raises(runner.Refused, match="different"):
        runner.stage_token("staging", root, {"FENVER_STAGING_ACCESS_TOKEN": TEST_TOKEN,
                                            "FENVER_DEV_ACCESS_TOKEN": TEST_TOKEN})
    inherited = {
        "ACCESS_TOKEN": PROD_TOKEN, "FENVER_STAGING_ACCESS_TOKEN": TEST_TOKEN,
        "DATA_ROOT": "/prod", "USERS_DB_PATH": "/prod/users.json",
        "DEEPSEEK_API_KEY": "synthetic-production-key",
        "FENVER_RATE_LIMIT_LEDGER": "redis", "FENVER_RATE_LIMIT_REDIS_URL": "redis://prod",
        "HTTPS_PROXY": "https://prod", "API_KEY": "synthetic-other-key",
        "EMBEDDINGS_PROVIDER_ID": "production-model", "DOCKER_HOST": "tcp://prod",
        "HOST": "0.0.0.0", "PORT": "8000", "AUTH_MODE": "disabled",
        "AUTH_COOKIE_SECURE": "0", "FENVER_DEVICE_CONTEXT_ENABLED": "1", "PATH": "/bin",
    }
    token, digest = runner.stage_token("staging", root, inherited)
    assert digest == hashlib.sha256(TEST_TOKEN.encode()).hexdigest()
    clean = runner.clean_environment(inherited, "staging", root, "127.0.0.1", token, {}, False)
    assert clean["DATA_ROOT"] == str(root)
    assert clean["AUTH_MODE"] == "enforced" and clean["ACCESS_TOKEN"] == TEST_TOKEN
    assert clean["HOST"] == "127.0.0.1" and clean["PORT"] == "18000"
    assert clean["AUTH_COOKIE_SECURE"] == "0"
    assert clean["FENVER_DEVICE_CONTEXT_ENABLED"] == "0"
    assert clean["DOCKER_HOST"] == "disabled://fenver-nonproduction"
    assert str(root) in clean["HOME"] and str(root) in clean["RELEASE_MANIFEST_PATH"]
    assert all(x not in clean for x in ("USERS_DB_PATH", "DEEPSEEK_API_KEY",
               "FENVER_RATE_LIMIT_REDIS_URL", "HTTPS_PROXY", "API_KEY", "EMBEDDINGS_PROVIDER_ID",
               "FENVER_STAGING_ACCESS_TOKEN"))
    other = runner.prepare_root(root.parent, "dev")
    (other / runner.TOKEN_RECORD).write_text(digest)
    with pytest.raises(runner.Refused, match="different"):
        runner.stage_token("staging", root, inherited)


@pytest.mark.parametrize("host", ["0.0.0.0", "8.8.8.8", "::1", "example.com", "169.254.1.2"])
def test_lan_host_requires_rfc1918_and_test_tls(tmp_path, host):
    root = runner.prepare_root(tmp_path / "test", "staging")
    with pytest.raises(runner.Refused, match="private IPv4"):
        runner.endpoints(root, "staging", host)
    with pytest.raises(runner.Refused, match="HTTPS"):
        runner.endpoints(root, "staging", "192.168.1.4")
    with pytest.raises(runner.Refused):
        runner.endpoints(root, "staging", None, "../prod.pem", "../prod-key.pem")


def test_busy_port_never_stops_existing_listener():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as occupied:
        try:
            occupied.bind(("127.0.0.1", 0))
            occupied.listen(1)
        except OSError:
            pytest.skip("loopback socket unavailable")
        port = occupied.getsockname()[1]
        with pytest.raises(runner.Refused, match="unavailable"):
            runner._listen("127.0.0.1", port)
        # A separate caller still reaches the original listener.
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            accepted, _ = occupied.accept()
            accepted.close()


def test_parser_explicit_workspace_without_home(monkeypatch, tmp_path):
    def unavailable_home():
        raise RuntimeError("Could not determine home directory.")

    monkeypatch.setattr(Path, "home", unavailable_home)
    parsed = runner.parser().parse_args(["dev", "--workspace", str(tmp_path), "--prepare"])
    assert parsed.workspace == str(tmp_path)
    assert runner.parser().parse_args(["dev", "--prepare"]).workspace is None


def test_current_chat_preview_only_explicit_nonproduction_flag(tmp_path):
    root = runner.prepare_root(tmp_path / "isolated", "staging")
    flag = "FENVER_EXPERIMENTAL_CURRENT_CHAT_TEXT_STREAM"
    inherited = {flag: "1", "FENVER_EXPERIMENTAL_USER_EDIT_STREAM": "1",
                 "FENVER_EXPERIMENTAL_ANSWER_REPLACEMENT_STREAM": "1",
                 "FENVER_EXPERIMENTAL_REGENERATION_STREAM": "1",
                 "FENVER_DEVICE_CONTEXT_ENABLED": "1", "ACCESS_TOKEN": PROD_TOKEN}
    normal = runner.clean_environment(inherited, "staging", root, "127.0.0.1", TEST_TOKEN, {}, False)
    preview = runner.clean_environment(inherited, "staging", root, "127.0.0.1", TEST_TOKEN, {}, False,
                                       preview_current_chat=True)
    assert flag not in normal and preview == {**normal, flag: "1"}
    assert preview["AUTH_MODE"] == "enforced" and preview["ACCESS_TOKEN"] == TEST_TOKEN
    assert preview["FENVER_DEVICE_CONTEXT_ENABLED"] == "0"
    assert not runner.parser().parse_args(["staging"]).preview_current_chat
    assert runner.parser().parse_args(["staging", "--preview-current-chat"]).preview_current_chat
    with pytest.raises(SystemExit):
        runner.parser().parse_args(["production", "--preview-current-chat"])



@pytest.mark.parametrize("stage", ["dev", "staging"])
def test_history_revision_preview_only_explicit_nonproduction_flag(tmp_path, stage):
    root = runner.prepare_root(tmp_path / "isolated", stage)
    flag = "FENVER_HISTORY_REVISION_REQUIRED"
    inherited = {flag: "1", "FENVER_DEVICE_CONTEXT_ENABLED": "1", "ACCESS_TOKEN": PROD_TOKEN}
    normal = runner.clean_environment(inherited, stage, root, "127.0.0.1", TEST_TOKEN, {}, False)
    assert flag not in normal
    preview = runner.clean_environment(inherited, stage, root, "127.0.0.1", TEST_TOKEN, {}, False,
                                       preview_history_revision_required=True)
    assert preview == {**normal, flag: "1"}
    assert "FENVER_EXPERIMENTAL_CURRENT_CHAT_TEXT_STREAM" not in preview
    assert not runner.parser().parse_args([stage]).preview_history_revision_required
    assert runner.parser().parse_args([stage, "--preview-history-revision-required"]).preview_history_revision_required
    with pytest.raises(SystemExit):
        runner.parser().parse_args(["production", "--preview-history-revision-required"])


@pytest.mark.parametrize("strict", [False, True])
def test_clean_history_policy_drives_real_session_routes(tmp_path, monkeypatch, strict):
    """Exercise the sanitized policy at the real route/store boundary.

    This is an isolated in-process HTTP test, not a full launcher or APK run.
    """
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.core.authz import Principal, current_principal
    from app.session.session_router import HISTORY_POLICY_ENV, SessionRoutes
    from app.session.session_store import SessionStore

    root = runner.prepare_root(tmp_path / "test", "staging")
    clean = runner.clean_environment({HISTORY_POLICY_ENV: "1"}, "staging", root,
                                     "127.0.0.1", TEST_TOKEN, {}, False,
                                     preview_history_revision_required=strict)
    monkeypatch.delenv(HISTORY_POLICY_ENV, raising=False)
    if HISTORY_POLICY_ENV in clean:
        monkeypatch.setenv(HISTORY_POLICY_ENV, clean[HISTORY_POLICY_ENV])
    owner = "synthetic-owner"
    store = SessionStore(str(root / "data" / "sessions.json"))
    app = FastAPI()
    app.include_router(SessionRoutes(lambda: store).router)
    app.dependency_overrides[current_principal] = lambda: Principal(owner, "synthetic", "user")
    with TestClient(app) as client:
        sid = client.post("/v1/sessions").json()["session_id"]
        path = f"/v1/sessions/{sid}"
        snapshot = client.get(path)
        policy = "X-Fenver-History-Write-Policy"
        revision = "X-Fenver-History-Revision"
        assert snapshot.headers.get(policy) == ("revision-required" if strict else None)
        modern = client.put(path + "/messages", json={
            "messages": [{"role": "user", "content": "synthetic history canary"}],
            "base_revision": snapshot.headers[revision],
        })
        assert modern.status_code == 200
        fresh = client.get(path)
        disk = Path(store.path).read_bytes()
        old = client.put(path + "/messages", json={"messages": []})
        after = client.get(path)
        if strict:
            assert old.status_code == 409
            assert "请升级客户端" in old.json()["detail"]
            assert after.headers[revision] == fresh.headers[revision]
            assert after.json() == fresh.json() and Path(store.path).read_bytes() == disk
        else:
            assert old.status_code == 200
            assert after.json()["messages"] == []


def test_cli_prepare_isolated_and_no_token_start_refused(tmp_path):
    isolated = tmp_path / "new"
    env = {k: v for k, v in os.environ.items() if k.upper() in runner.OS_ENV}
    env["ACCESS_TOKEN"] = PROD_TOKEN
    command = [sys.executable, "-I", str(SCRIPT), "staging", "--workspace", str(isolated)]
    ready = subprocess.run(command + ["--prepare"], env=env, capture_output=True, text=True, timeout=10)
    assert ready.returncode == 0 and PROD_TOKEN not in (ready.stdout + ready.stderr)
    denied = subprocess.run(command, env=env, stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, timeout=10)
    assert denied.returncode == 2 and PROD_TOKEN not in (denied.stdout + denied.stderr)
    assert "Provide a separate" in denied.stderr
    assert not (isolated / "staging/data/users.json").exists()


@pytest.mark.parametrize("tls_enabled,preview,strict", [(False, False, False), (True, True, True)])
def test_real_manual_runner_health_and_auth_on_reserved_port(tmp_path, tls_enabled, preview, strict):
    import httpx
    probe = socket.socket()
    try:
        probe.bind(("127.0.0.1", runner.PORTS["staging"]))
    except OSError:
        pytest.skip("configured staging port unavailable on test worker")
    finally:
        probe.close()
    prod = tmp_path / "production-fixture"
    prod.mkdir()
    canary = prod / "users.json"
    canary.write_bytes(b"synthetic production canary")
    workspace = tmp_path / "isolated"
    verify = True
    tls_args = []
    if tls_enabled:
        openssl = shutil.which("openssl")
        if not openssl:
            pytest.skip("OpenSSL unavailable for disposable TLS fixture")
        root = runner.prepare_root(workspace, "staging")
        cert, key = root / "certs/test-cert.pem", root / "certs/test-key.pem"
        result = subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048",
            "-nodes", "-days", "1", "-subj", "/CN=127.0.0.1",
            "-addext", "subjectAltName=IP:127.0.0.1",
            "-keyout", str(key), "-out", str(cert)], capture_output=True, timeout=20)
        assert result.returncode == 0
        tls_args = ["--tls-cert", cert.name, "--tls-key", key.name]
        # The same valid pair allows explicit private-LAN config (not a public bind).
        assert runner.endpoints(root, "staging", "192.168.1.4", cert.name, key.name)[0] == "192.168.1.4"
        with pytest.raises(runner.Refused):
            runner.endpoints(root, "staging", None, str(cert), key.name)
        verify = ssl.create_default_context(cafile=str(cert))
    env = {**os.environ, "DATA_ROOT": str(prod), "USERS_DB_PATH": str(canary),
           "ACCESS_TOKEN": PROD_TOKEN, "FENVER_STAGING_ACCESS_TOKEN": TEST_TOKEN,
           "DEEPSEEK_API_KEY": "synthetic-do-not-use", "AUTH_MODE": "disabled",
           "FENVER_EXPERIMENTAL_CURRENT_CHAT_TEXT_STREAM": "1",
           "FENVER_EXPERIMENTAL_USER_EDIT_STREAM": "1",
           "FENVER_HISTORY_REVISION_REQUIRED": "1"}
    command = [sys.executable, "-I", str(SCRIPT), "staging", "--workspace", str(workspace), *tls_args]
    if preview:
        command.append("--preview-current-chat")
    if strict:
        command.append("--preview-history-revision-required")
    log = tmp_path / "launcher.log"
    with log.open("wb") as output:
        process = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL,
                                   stdout=output, stderr=output)
        try:
            origin = ("https" if tls_enabled else "http") + "://127.0.0.1:18000"
            with httpx.Client(timeout=1, trust_env=False, verify=verify) as client:
                end = time.monotonic() + 30
                while time.monotonic() < end and process.poll() is None:
                    try:
                        health = client.get(origin + "/health")
                        if health.status_code == 200:
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(.15)
                else:
                    pytest.fail("manual nonproduction runner never became ready")
                assert health.headers["X-Fenver-Environment"] == "staging"
                assert client.get(origin + "/v1/auth/me").status_code == 401
                assert client.get(origin + "/v1/auth/me", headers={
                    "Authorization": "Bearer " + PROD_TOKEN}).status_code in (401, 429)
                me = client.get(origin + "/v1/auth/me", headers={"Authorization": "Bearer " + TEST_TOKEN})
                assert me.status_code == 200
                assert me.headers["X-Fenver-Environment"] == "staging"
                assert me.json()["user_id"] == "default_user"
                headers = {"Authorization": "Bearer " + TEST_TOKEN,
                           "X-Fenver-Expected-Owner": me.json()["user_id"]}
                created = client.post(origin + "/v1/sessions", headers=headers)
                assert created.status_code == 200
                path = origin + "/v1/sessions/" + created.json()["session_id"]
                snapshot = client.get(path, headers=headers)
                assert snapshot.status_code == 200
                capability = "X-Fenver-Current-Chat-Text-Stream"
                assert snapshot.headers.get(capability) == ("current-chat-text-sse-v1" if preview else None)
                assert "X-Fenver-User-Edit-Stream" not in snapshot.headers  # inherited flag never escapes
                assert capability not in client.get(path).headers
                for version in ("current-chat-text-sse-v1", "current-chat-edit-text-sse-v1"):
                    eligibility = client.get(path + "/regeneration/" + version + "/eligibility",
                                             headers=headers, params={"base_revision": snapshot.headers["X-Fenver-History-Revision"]})
                    assert eligibility.status_code == (200 if preview else 404)
                    if preview:
                        assert eligibility.json() == {"version": version, "eligible": False,
                            "base_revision": snapshot.headers["X-Fenver-History-Revision"],
                            "context_policy": "current-transcript-no-tools-no-memory"}
                # Isolated strict-policy evidence: a new client's revision-bound
                # write works; an old unversioned replacement cannot erase it.
                policy = "X-Fenver-History-Write-Policy"
                revision = "X-Fenver-History-Revision"
                assert snapshot.headers.get(policy) == ("revision-required" if strict else None)
                assert policy not in client.get(path).headers
                rows = [{"role": "user", "content": "synthetic history canary"}]
                modern = client.put(path + "/messages", headers=headers,
                                    json={"messages": rows, "base_revision": snapshot.headers[revision]})
                assert modern.status_code == 200
                fresh = client.get(path, headers=headers)
                old = client.put(path + "/messages", headers=headers, json={"messages": []})
                assert old.status_code == (409 if strict else 200)
                after = client.get(path, headers=headers)
                if strict:
                    assert after.headers[revision] == fresh.headers[revision]
                    assert after.json() == fresh.json()
                else:
                    assert after.json()["messages"] == []
                # Runtime sentinel prevents repository production manifest fallback.
                assert client.get(origin + "/v1/update/info").status_code != 200
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)
    assert canary.read_bytes() == b"synthetic production canary"
    text = log.read_text(encoding="utf-8", errors="replace")
    assert TEST_TOKEN not in text and PROD_TOKEN not in text and "synthetic-do-not-use" not in text
