#!/usr/bin/env python3
"""Compile and run the actual pure Kotlin flow against a running synthetic ASGI fixture.

Prerequisites: real JDK compiler module (or javac), repository-pinned Kotlin 1.9.24,
stdlib, coroutines 1.8.1, serialization 1.6.3, OkHttp 4.12.0/Okio 3.6.0 jars.
No download occurs; point --kotlin-deps at a directory of trusted Maven artifacts.
Test-only explicit command, not a skipped normal CI unit test. A valid fixture
ready JSON is required, and only 127.0.0.1 is permitted. The exact production
MessageScope is extracted from Api.kt with a *fail-on-access* Android Prefs
stub because Android storage isn't executed here; test scope predicate is synthetic.
The actual wire/consent/transport/flow classes are compiled unchanged.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NATIVE = ROOT / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
CORE = NATIVE.parent / "core"
REQUIRED = [
    "kotlin-compiler-embeddable-1.9.24.jar", "kotlin-stdlib-1.9.24.jar",
    "kotlin-script-runtime-1.9.24.jar", "kotlin-reflect-1.6.10.jar",
    "kotlin-daemon-embeddable-1.9.24.jar", "trove4j-1.0.20200330.jar",
    "annotations-13.0.jar", "kotlinx-coroutines-core-jvm-1.8.1.jar",
    "kotlinx-serialization-core-jvm-1.6.3.jar", "kotlinx-serialization-json-jvm-1.6.3.jar",
    "okhttp-4.12.0.jar", "okio-jvm-3.6.0.jar",
]


def main():
    if not __debug__:
        raise SystemExit("optimized Python disables test assertions")
    parser = argparse.ArgumentParser()
    parser.add_argument("--ready", required=True, type=Path)
    parser.add_argument("--kotlin-deps", required=True, type=Path)
    args = parser.parse_args()
    ready = args.ready.resolve()
    data = json.loads(ready.read_text())
    if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}", data["base_url"]):
        raise SystemExit("only disposable IPv4 loopback fixture is permitted")
    for jar in REQUIRED:
        if not (args.kotlin_deps / jar).is_file():
            raise SystemExit(f"missing pinned dependency {jar}")
    java = shutil.which("java")
    if not java:
        raise SystemExit("Java runtime required")
    javac = shutil.which("javac")
    compile_java = [javac] if javac else [java, "-m", "jdk.compiler/com.sun.tools.javac.Main"]
    cp = os.pathsep.join(str((args.kotlin_deps / jar).resolve()) for jar in REQUIRED)
    with tempfile.TemporaryDirectory(prefix="v043-actual-kotlin-") as tmp:
        classes = Path(tmp) / "kotlin-classes"
        classes.mkdir()
        java_classes = Path(tmp) / "java-classes"
        java_classes.mkdir()
        subprocess.run([*compile_java, "-source", "17", "-target", "17", "-d", str(java_classes),
                        str(CORE / "DeviceContextPayload.java"), str(CORE / "MiniJson.java")], check=True, timeout=60)
        src = (NATIVE / "Api.kt").read_text()
        exact = src.split("internal class MessageScope(", 1)[1].split("@Serializable data class StoredMessage", 1)[0]
        stub = Path(tmp) / "ExactMessageScope.kt"
        stub.write_text("package xyz.fenever.assistant.nativeapp\n\ninternal class MessageScope(" + exact + "\n"
                        'internal object Prefs {\n fun requestIdentity(): RenewalIdentity = error("unexpected Android preference access")\n'
                        ' fun renewalCurrent(scope: RenewalScope): Boolean = error("unexpected Android preference access")\n}\n')
        names = ["RenewalCoordinator.kt", "DeviceContextConsent.kt", "DeviceContextApi.kt", "TaskWriteTransport.kt",
                 "PrivateDeviceQuestionApi.kt", "DeviceContextPrivateFlow.kt"]
        all_cp = cp + os.pathsep + str(java_classes)
        subprocess.run([java, "-cp", cp, "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler", "-no-stdlib", "-no-reflect",
                        "-jvm-target", "17", "-classpath", all_cp, "-d", str(classes), str(stub),
                        *[str(NATIVE / n) for n in names], str(Path(__file__).with_name("LoopbackFlow.kt"))], check=True, timeout=180)
        subprocess.run([java, "-cp", str(classes) + os.pathsep + all_cp, "xyz.fenever.assistant.nativeapp.LoopbackFlowKt", str(ready)], check=True, timeout=90)


if __name__ == "__main__":
    main()
