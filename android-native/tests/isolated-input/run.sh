#!/usr/bin/env bash
# Linux, Java 17+, curl, sha256sum. Only Maven dependencies use the network.
set -euo pipefail
cd "$(dirname "$0")"
here=$PWD
root=$PWD/../../app/src
pkg=xyz/fenever/assistant/nativeapp
ui=$root/main/java/$pkg/ui
tests=$root/test/kotlin/$pkg
cache=${INPUT_FIXTURE_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/fenver-input}
mkdir -p "$cache"
cd "$cache"
classpath=""
while read -r digest path; do
    file=${path##*/}
    if ! echo "$digest  $file" | sha256sum --check --status 2>/dev/null; then
        curl -fsSL --retry 2 "https://repo.maven.apache.org/maven2/$path" -o "$file"
        echo "$digest  $file" | sha256sum --check --status
    fi
    classpath="${classpath:+$classpath:}$PWD/$file"
done < "$here/maven.lock"
work=$(mktemp -d)
cd "$work"
# Compile the production recorder and chat callbacks verbatim, replacing only platform services.
sed -n '/^data class VoiceCheckup(/,/^@Composable/{ /^@Composable/!p; }' "$ui/VoiceUi.kt" > recorder
sed -n '/^    fun uploadPicked(/,/^    val picker = key/{ /val picker = key/!p; }' "$ui/ChatUi.kt" > upload
sed -n '/^        onStart = start@{/,/^        onFinish = { cancelling ->/{ /onFinish = /!p; }' "$ui/ChatUi.kt" > start
sed -n '/^        onFinish = { cancelling ->/,/^        },/p' "$ui/ChatUi.kt" > finish
sed -n '/^    var selectedVoiceEngine by remember(ctx)/,/^    voice.engine = selectedVoiceEngine/p; /^    fun applyEngine(/,/^    }/p' "$ui/ChatUi.kt" > engine
sed -n '/^    DisposableEffect(voice, lifecycleOwner/,/^    }/p' "$ui/ChatUi.kt" > lifecycle
sed -e '/^\/\/ recorder/r recorder' -e '/^\/\/ upload/r upload' -e '/^\/\/ start/r start' \
    -e '/^\/\/ finish/r finish' -e '/^\/\/ engine/r engine' -e '/^\/\/ lifecycle/r lifecycle' \
    "$here/Fixture.kt.in" > Fixture.kt
java -cp "$classpath" org.jetbrains.kotlin.cli.jvm.K2JVMCompiler -nowarn -no-stdlib -no-reflect -classpath "$classpath" -d suite.jar \
    Fixture.kt "$here/Platform.kt" "$ui"/{VoiceAttemptGate,VoiceTextResult,VoiceComposerLease,ExternalInputSlot,AttachmentIntake,SessionNavigation,BoundedAttachmentRead,ConversationDraftBook,ComposerDraftState,../AccountDraftHandoff}.kt \
    "$tests"/{VoiceAttemptGateTest,VoiceComposerLeaseTest,AttachmentIntakeTest}.kt
java -cp "suite.jar:$classpath" org.junit.runner.JUnitCore xyz.fenever.assistant.nativeapp.{VoiceAttemptGateTest,ui.VoiceComposerLeaseTest,AttachmentIntakeTest,ui.InputTest}
