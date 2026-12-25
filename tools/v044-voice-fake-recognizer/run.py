#!/usr/bin/env python3
"""Compile the actual VoiceRecorder class against deterministic host fakes.

This checks callback/gesture ordering, not Android permissions, microphone or
OEM recognizer quality. No Android sound, authentication or device is used.
Pass a directory with Kotlin 1.9.24 compiler/runtime and JUnit4 jars.
"""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
UI = ROOT / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
TEST = ROOT / "android-native/app/src/test/kotlin/xyz/fenever/assistant/nativeapp/VoiceAttemptGateTest.kt"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jars", required=True, type=Path)
    args = parser.parse_args()
    jars = sorted(args.jars.resolve().glob("*.jar"))
    required = {"kotlin-compiler-embeddable-1.9.24.jar", "kotlin-stdlib-1.9.24.jar",
                "junit-4.13.2.jar", "hamcrest-core-1.3.jar"}
    if not required <= {j.name for j in jars}:
        parser.error("missing pinned Kotlin/JUnit jars")
    cp = os.pathsep.join(str(j) for j in jars)
    voice = (UI / "VoiceUi.kt").read_text()
    a = voice.index("data class VoiceCheckup(")
    b = voice.index("@Composable\nfun rememberVoiceRecorder()", a)
    imports = """package xyz.fenever.assistant.nativeapp.ui
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.os.SystemClock
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import androidx.compose.runtime.Stable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue

"""
    with tempfile.TemporaryDirectory(prefix="fenver-voice-regression-") as tmp:
        generated = Path(tmp) / "ActualVoiceRecorder.kt"
        generated.write_text(imports + voice[a:b])
        output = Path(tmp) / "classes"
        files = [generated, UI / "VoiceAttemptGate.kt", UI / "VoiceTextResult.kt",
                 TEST, *sorted(HERE.glob("*.kt"))]
        subprocess.run(["java", "-cp", cp, "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler",
                        "-no-stdlib", "-no-reflect", "-jvm-target", "17", "-classpath", cp,
                        "-d", str(output), *map(str, files)], check=True)
        subprocess.run(["java", "-cp", str(output) + os.pathsep + cp,
                        "org.junit.runner.JUnitCore",
                        "xyz.fenever.assistant.nativeapp.VoiceAttemptGateTest",
                        "xyz.fenever.assistant.nativeapp.ui.VoiceRecorderFakeTest"], check=True)


if __name__ == "__main__":
    main()
