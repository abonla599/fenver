#!/usr/bin/env python3
"""One deterministic localhost-only test process tree, with no external provider.

The backend checkout must match the explicit expected Git tree and be clean.
The app source compiled by run_kotlin.py must be byte-identical to that checkout.
The fixture and JVM must be launched in the same network namespace. We only
publish the sanitized counters, never readiness bearer/response/raw logs.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NATIVE = "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/"
CORE = "android-native/app/src/main/java/xyz/fenever/assistant/core/"
COMPILED_SOURCE = [NATIVE + n for n in ("Api.kt", "RenewalCoordinator.kt", "DeviceContextConsent.kt",
    "DeviceContextApi.kt", "TaskWriteTransport.kt", "PrivateDeviceQuestionApi.kt", "DeviceContextPrivateFlow.kt")] + [
    CORE + n for n in ("DeviceContextPayload.java", "MiniJson.java")]


def main():
    if not __debug__:
        raise SystemExit("optimized Python disables test assertions")
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend-repo", type=Path, required=True)
    parser.add_argument("--tree", required=True)
    parser.add_argument("--kotlin-deps", type=Path, required=True)
    parser.add_argument("--result", type=Path, help="optional new file for sanitized evidence")
    args = parser.parse_args()
    repo = args.backend_repo.resolve()
    if not re.fullmatch(r"[0-9a-f]{40}", args.tree):
        raise SystemExit("expected an exact Git tree")
    got = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD^{tree}"], text=True).strip()
    if got != args.tree or subprocess.check_output(["git", "-C", str(repo), "status", "--porcelain", "--untracked-files=no"]):
        raise SystemExit("backend checkout must be clean and exact")
    commit = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    for source in COMPILED_SOURCE:
        if (ROOT / source).read_bytes() != subprocess.check_output(["git", "-C", str(repo), "show", "HEAD:" + source]):
            raise SystemExit(f"Android source differs from the bound backend source tree: {source}")
    with tempfile.TemporaryDirectory(prefix="fenver-bound-loopback-") as tmp:
        work = Path(tmp)
        ready, counters, log = work / "ready.json", work / "evidence.json", work / "server.log"
        env = dict(os.environ, CI="true")
        with log.open("w") as stream:
            server = subprocess.Popen([sys.executable, "-u", str(HERE / "fixture_server.py"), "--repo", str(repo),
                "--tree", args.tree, "--ready", str(ready), "--evidence", str(counters)],
                cwd=work, env=env, stdout=stream, stderr=subprocess.STDOUT)
            try:
                until = time.monotonic() + 60
                while not ready.is_file() or ready.stat().st_size == 0:
                    if server.poll() is not None or time.monotonic() >= until:
                        raise RuntimeError("synthetic ASGI fixture failed to start")
                    time.sleep(.2)
                # A file can be created just before the JSON write is finished.
                for _ in range(50):
                    try:
                        fixture = json.loads(ready.read_text())
                        break
                    except json.JSONDecodeError:
                        time.sleep(.1)
                else:
                    raise RuntimeError("synthetic fixture readiness invalid")
                assert fixture["source_tree"] == args.tree and fixture["source_commit"] == commit
                assert re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}", fixture["base_url"])
                subprocess.run([sys.executable, str(HERE / "run_kotlin.py"), "--ready", str(ready),
                    "--kotlin-deps", str(args.kotlin_deps.resolve())], check=True, timeout=260)
                req = urllib.request.Request(fixture["base_url"] + "/v1/__fixture/stop", data=b"{}", method="POST",
                    headers={"Authorization": "Bearer " + fixture["token"], "Content-Type": "application/json"})
                with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=5) as response:
                    assert response.status == 200
                assert server.wait(timeout=15) == 0
                evidence = json.loads(counters.read_text())
                assert evidence["source_tree"] == args.tree and evidence["source_commit"] == commit
                for key in ("private_provider_payload_safe", "private_provider_route_safe", "session_unchanged",
                            "disk_canary_absent", "egress_guard_installed", "synthetic_only"):
                    assert evidence[key] is True, f"fixture evidence failed: {key}"
                for key, want in dict(model_calls=1, model_builds=1, usage_calls=1, history_count=0,
                                     tool_attempts=0, nonloopback_block_count=1).items():
                    assert evidence[key] == want, f"fixture counter failed: {key}"
                content = log.read_text(errors="replace")
                assert all(marker not in content for marker in ("SyntheticScreenCanaryQZ", "SensitiveScreenSecretQZ", "TypedSyntheticSecretQZ"))
                assert fixture["token"] not in content and fixture["other_token"] not in content
                evidence.update(kotlin_flow_pass=True, server_log_canary_absent=True,
                                binding_preflights=1, context_uploads=1, private_requests=1,
                                adversarial_ref_reuse_http=404, android_runtime_used=False)
                print(json.dumps(evidence, sort_keys=True, indent=2))
                if args.result is not None:
                    with args.result.open("x", encoding="utf-8") as out:
                        json.dump(evidence, out, sort_keys=True, indent=2)
                        out.write("\n")
            finally:
                if server.poll() is None:
                    server.terminate()
                    try:
                        server.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        server.kill()
                        server.wait(timeout=5)


if __name__ == "__main__":
    main()
