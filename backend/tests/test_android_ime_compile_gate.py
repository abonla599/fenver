"""0.51 hosted compile-gate contract and shell guards, never device/APK evidence.

Shell tests use local synthetic command stubs, dummy APK bytes and a dummy
public certificate. Only the actual GitHub-hosted step can prove full compile.
"""
from __future__ import annotations

import copy
import hashlib
import os
from pathlib import Path
import re
import subprocess

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github/workflows/build-native-apk.yml"
NAME = "Compile and inspect isolated IME benchmark APKs (0.51 only)"
REF = "refs/heads/dev/v051-ime-benchmark-20261228"
GUARD = ("github.repository == 'abonla599/fenver' && github.event_name == 'push' && "
         "github.ref == 'refs/heads/dev/v051-ime-benchmark-20261228'")
SHA = "a" * 40
CERT = hashlib.sha256(b"dummy public test certificate\n").hexdigest()


def doc():
    return yaml.safe_load(WORKFLOW.read_text())


def check_gate(parsed):
    triggers = parsed.get("on", parsed.get(True))
    assert "android-native/**" in triggers["push"]["paths"]
    assert ".github/workflows/build-native-apk.yml" in triggers["push"]["paths"]
    steps = parsed["jobs"]["apk"]["steps"]
    matches = [step for step in steps if step.get("name") == NAME]
    assert len(matches) == 1
    step = matches[0]
    assert steps[-1] is step and step.get("if") == GUARD
    assert step.get("shell") == "bash" and step.get("timeout-minutes") == 20
    actions = [s for s in steps if "uses" in s]
    assert sum(s["uses"].startswith("actions/checkout@") for s in actions) == 1
    assert sum(s["uses"].startswith("actions/setup-java@") for s in actions) == 1
    assert sum(s["uses"].startswith("gradle/actions/setup-gradle@") for s in actions) == 1
    assert any(s.get("with", {}).get("java-version") == "17" for s in actions)
    assert any(s.get("with", {}).get("gradle-version") == "8.7" for s in actions)
    assert all(re.fullmatch(r"[^@]+@[0-9a-f]{40}", s["uses"]) for s in actions)
    run = step["run"]
    assert "set -euo pipefail" in run and "git rev-parse HEAD" in run
    assert "-PimeBenchmark=true :ime-target:assembleImeBenchmark :ime-benchmark:assembleImeBenchmark" in run
    assert 'test "$target_cert" = "$driver_cert"' in run and 'test "$target_cert" = "$test_cert"' in run
    assert 'sha256sum "${target[0]}" "${driver[0]}"' in run
    assert "ANDROID_USER_HOME" in run and "keytool -exportcert" in run
    assert not re.search(r"\badb\b|\bemulator\b|\bconnectedImeBenchmark|assembleRelease|"
                         r"upload-artifact|git push|gh release|secrets\.|apksigner sign", run)
    assert not step.get("continue-on-error")
    for p in (ROOT / "android-native/ime-benchmark/build.gradle",
              ROOT / "android-native/ime-benchmark/target/build.gradle"):
        source = p.read_text()
        assert "signingConfig signingConfigs.debug" in source
        assert "signingConfigs.release" not in source
    return step


def test_exact_compile_workflow_contract():
    check_gate(doc())


@pytest.mark.parametrize("mutation", [
    lambda d, s: s.pop("if"),
    lambda d, s: s.update({"if": "github.ref_type == 'branch'"}),
    lambda d, s: s.update(run=s["run"].replace(":ime-benchmark:assembleImeBenchmark", "")),
    lambda d, s: s.update(run=s["run"].replace('test "$target_cert" = "$test_cert"', "true")),
    lambda d, s: s.update(run=s["run"] + "\nadb devices\n"),
    lambda d, s: s.update({"continue-on-error": True}),
])
def test_workflow_mutations_fail_contract(mutation):
    parsed = copy.deepcopy(doc())
    step = next(s for s in parsed["jobs"]["apk"]["steps"] if s.get("name") == NAME)
    mutation(parsed, step)
    with pytest.raises(AssertionError):
        check_gate(parsed)


def command(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/bash\nset -euo pipefail\n" + text)
    path.chmod(0o700)


@pytest.fixture
def shell_fixture(tmp_path):
    sdk = tmp_path / "sdk"
    tools = sdk / "build-tools/34.0.0"
    bindir = tmp_path / "bin"
    runner = tmp_path / "runner"
    runner.mkdir()
    platform = sdk / "platforms/android-34/android.jar"
    platform.parent.mkdir(parents=True)
    platform.write_bytes(b"synthetic platform marker")
    command(bindir / "git", 'test "$*" = "rev-parse HEAD"; echo "$MOCK_HEAD"')
    command(bindir / "gradle", '''
printf '%s\\n' "$*" > "$MOCK_CALLED"
test "$*" = '-p android-native --no-daemon --stacktrace -PimeBenchmark=true :ime-target:assembleImeBenchmark :ime-benchmark:assembleImeBenchmark'
test ! -e "$ANDROID_USER_HOME/debug.keystore"
test "${MOCK_MODE:-ok}" != gradle-fail
mkdir -p android-native/ime-benchmark/{target/,}build/outputs/apk/imeBenchmark
echo 'dummy target APK' > android-native/ime-benchmark/target/build/outputs/apk/imeBenchmark/target.apk
if [[ "${MOCK_MODE:-ok}" != missing-driver ]]; then
  echo 'dummy driver APK' > android-native/ime-benchmark/build/outputs/apk/imeBenchmark/driver.apk
fi
if [[ "${MOCK_MODE:-ok}" == extra-target ]]; then
  echo 'extra dummy APK' > android-native/ime-benchmark/target/build/outputs/apk/imeBenchmark/extra.apk
fi
echo 'dummy ephemeral keystore' > "$ANDROID_USER_HOME/debug.keystore"
''')
    command(tools / "aapt", '''
test "$1" = dump
path="$3"
if [[ "$path" == */target/* ]]; then
  package=xyz.fenever.assistant.native.staging.p8afeba6a2bcfaf73dd9c388a.imebench
  [[ "${MOCK_MODE:-ok}" != wrong-package ]] || package=not.target
  permission=android.permission.INTERNET
  mode=target-internet
else
  package=xyz.fenever.assistant.imebench
  permission=android.permission.QUERY_ALL_PACKAGES
  mode=driver-query
fi
if [[ "$2" == badging ]]; then
  printf "package: name='%s'\\n" "$package"
elif [[ "$2" == permissions ]]; then
  if [[ "${MOCK_MODE:-ok}" == "$mode" ]]; then
    printf "uses-permission: name='%s'\\n" "$permission"
  fi
else
  exit 2
fi
''')
    command(tools / "apksigner", '''
test "$1 $2 $3" = 'verify --verbose --print-certs'
test -s "$4"
cert="$MOCK_CERT"
if [[ "${MOCK_MODE:-ok}" == wrong-cert ]]; then
  cert="$(printf '%064d' 0)"
fi
printf 'Signer #1 certificate SHA-256 digest: %s\\n' "$cert"
if [[ "${MOCK_MODE:-ok}" == multiple-signers ]]; then
  printf 'Signer #2 certificate SHA-256 digest: %s\\n' "$cert"
fi
''')
    command(bindir / "keytool", '''
test "$1 $2" = '-exportcert -keystore'
test "$3" = "$ANDROID_USER_HOME/debug.keystore"
test -s "$3"
printf 'dummy public test certificate\\n'
''')
    command(sdk / "cmdline-tools/latest/bin/sdkmanager", '''
# Synthetic SDK prerequisite install probe only.
test "$*" = '--install platforms;android-34 build-tools;34.0.0'
printf 'synthetic SDK request\\n' > "$MOCK_SDK_CALLED"
mkdir -p "$ANDROID_HOME/platforms/android-34"
echo 'dummy platform' > "$ANDROID_HOME/platforms/android-34/android.jar"
''')
    env = {"PATH": str(bindir) + ":/usr/bin:/bin", "HOME": str(tmp_path),
           "RUNNER_ENVIRONMENT": "github-hosted", "GITHUB_REPOSITORY": "abonla599/fenver",
           "GITHUB_EVENT_NAME": "push", "GITHUB_REF": REF, "GITHUB_SHA": SHA,
           "MOCK_HEAD": SHA, "ANDROID_HOME": str(sdk), "RUNNER_TEMP": str(runner),
           "MOCK_CERT": CERT, "MOCK_CALLED": str(tmp_path / "gradle-called"),
           "MOCK_SDK_CALLED": str(tmp_path / "sdk-called")}
    return tmp_path, runner, env, check_gate(doc())["run"]


def execute(fixture, **overrides):
    path, runner, env, run = fixture
    result = subprocess.run(["bash", "-c", run], cwd=path, env={**env, **overrides},
                            capture_output=True, text=True, timeout=15)
    assert not list(runner.glob("fenver-ime-compile.*")), "test key directory not cleaned"
    return result


def test_shell_constructs_and_verifies_both_outputs(shell_fixture):
    result = execute(shell_fixture)
    assert result.returncode == 0, result.stderr
    path = shell_fixture[0]
    assert (path / "gradle-called").exists()
    assert not (path / "sdk-called").exists()
    assert "target.apk" in result.stdout and "driver.apk" in result.stdout
    assert CERT in result.stdout and "no device or performance measurement" in result.stdout


@pytest.mark.parametrize("override", [
    {"RUNNER_ENVIRONMENT": "self-hosted"},
    {"GITHUB_REPOSITORY": "other/fenver"},
    {"GITHUB_EVENT_NAME": "workflow_dispatch"},
    {"GITHUB_REF": "refs/heads/main"},
    {"GITHUB_REF": "refs/heads/dev/v052-hosted-ime-smoke-20261228"},
    {"GITHUB_REF": "refs/tags/v0.51.0"},
    {"GITHUB_SHA": "not-a-commit"},
    {"MOCK_HEAD": "b" * 40},
])
def test_scope_or_commit_skips_no_guard_and_never_builds(shell_fixture, override):
    result = execute(shell_fixture, **override)
    assert result.returncode != 0
    assert not (shell_fixture[0] / "gradle-called").exists()


@pytest.mark.parametrize("mode", [
    "gradle-fail", "missing-driver", "extra-target", "wrong-package",
    "target-internet", "driver-query", "wrong-cert", "multiple-signers",
])
def test_invalid_output_never_reports_success(shell_fixture, mode):
    result = execute(shell_fixture, MOCK_MODE=mode)
    assert result.returncode != 0
    assert "Isolated IME APK build verified" not in result.stdout


def test_only_missing_sdk_prerequisite_requests_install(shell_fixture):
    path, _, env, _ = shell_fixture
    Path(env["ANDROID_HOME"], "platforms/android-34/android.jar").unlink()
    result = execute(shell_fixture)
    assert result.returncode == 0, result.stderr
    assert (path / "sdk-called").exists()
