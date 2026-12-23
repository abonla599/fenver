#!/usr/bin/env bash
set -euo pipefail
: "${ANDROID_HOME:?}" "${RUNNER_TEMP:?}" "${EVIDENCE_DIR:?}"
mkdir -p "$EVIDENCE_DIR"
export ANDROID_AVD_HOME="$RUNNER_TEMP/fenver-avd-home"
mkdir -p "$ANDROID_AVD_HOME"
# Tests use disposable rootable AOSP (not Google Play) so only this device trusts the fixture CA.
image='system-images;android-30;default;x86_64'
"$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager" "$image" 'platforms;android-34' 'build-tools;34.0.0' emulator platform-tools
# sdkmanager installs adb under platform-tools but does NOT update this shell's
# PATH. The hosted runner can have no adb in its inherited PATH at all.
test -x "$ANDROID_HOME/platform-tools/adb"
export PATH="$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$PATH"
[[ $(command -v adb) == "$ANDROID_HOME/platform-tools/adb" ]]
# Subsequent workflow steps (fixture, Python exercise and diagnostics) also use adb.
printf '%s\n' "$ANDROID_HOME/platform-tools" "$ANDROID_HOME/emulator" >> "${GITHUB_PATH:?}"
adb version
printf 'no\n' | "$ANDROID_HOME/cmdline-tools/latest/bin/avdmanager" create avd --name fenver-fixture --package "$image" --device pixel_3a --force
# avdmanager creates both the registration .ini and config.ini; reject missing registration.
test -f "$ANDROID_AVD_HOME/fenver-fixture.ini"
[[ -c /dev/kvm ]]
sudo chmod 666 /dev/kvm
nohup "$ANDROID_HOME/emulator/emulator" -avd fenver-fixture -no-window -no-snapshot -no-boot-anim \
    -gpu swiftshader_indirect -noaudio -camera-back none -camera-front none -writable-system \
    -memory 3072 -cores 2 > "$EVIDENCE_DIR/emulator.log" 2>&1 < /dev/null &
adb wait-for-device
for i in $(seq 1 180); do [[ $(adb shell getprop sys.boot_completed | tr -d '\r') == 1 ]] && break; sleep 2; done
[[ $(adb shell getprop sys.boot_completed | tr -d '\r') == 1 ]]
adb shell wm size 1080x2160
adb shell wm density 440
adb shell settings put system font_scale 1.0
