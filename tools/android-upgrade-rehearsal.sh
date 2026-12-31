#!/usr/bin/env bash
# Rehearsal only. Never invoke with a real user or production credentials.
set -euo pipefail
OLD=$1 NEW=$2
export ANDROID_AVD_HOME="$HOME/avd"
mkdir -p "$HOME" "$ANDROID_AVD_HOME"
ADB="$ANDROID_HOME/platform-tools/adb"
EMU="$ANDROID_HOME/emulator/emulator"
"$ANDROID_HOME/cmdline-tools/latest/bin/avdmanager" create avd --name upgrade_048 --package 'system-images;android-34;default;x86_64' --device pixel_2 <<<no
"$ADB" start-server
"$EMU" -avd upgrade_048 -port 5554 -no-window -no-audio -no-metrics -no-snapshot -no-boot-anim -gpu swiftshader_indirect -memory 3072 >"$HOME/emulator.log" 2>&1 &
EP=$!
cleanup(){ kill "$EP" 2>/dev/null || true; wait "$EP" 2>/dev/null || true; "$ADB" kill-server >/dev/null 2>&1 || true; }
trap cleanup EXIT
adb(){ "$ADB" -s emulator-5554 "$@"; }
for i in $(seq 1 100); do
  kill -0 "$EP" || { tail -40 "$HOME/emulator.log"; exit 1; }
  if [[ "$(timeout 10 "$ADB" -s emulator-5554 shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true)" == 1 ]]; then break; fi
  sleep 3
done
test "$(adb shell getprop sys.boot_completed | tr -d '\r')" = 1
test "$(adb shell getprop ro.build.version.sdk | tr -d '\r')" = 34
# The host process is in a loopback-only namespace; validate that isolation.
test -z "$(ip -4 route show default)"
test -z "$(ip -6 route show default)"
test "$(ip -br link | awk '{print $1}' | wc -l)" -eq 1
test "$(ip -br link | awk '{print $1}')" = lo
for i in $(seq 1 40); do
  if adb shell service check package | grep -q ': found' && adb shell pm path android | grep -q '^package:'; then break; fi
  sleep 3
done
adb shell pm path android | grep -q '^package:'
PKG=xyz.fenever.assistant.native
# Deliberately no app launch, login, user data, server, or production network.
adb install --no-streaming "$OLD" | tee "$HOME/install88.txt"
grep -qx Success "$HOME/install88.txt"
adb shell dumpsys package "$PKG" > "$HOME/old.txt"
grep -q 'versionCode=88 ' "$HOME/old.txt"
grep -q 'versionName=0.47.0' "$HOME/old.txt"
adb install --no-streaming -r "$NEW" | tee "$HOME/install89.txt"
grep -qx Success "$HOME/install89.txt"
adb shell dumpsys package "$PKG" > "$HOME/new.txt"
grep -q 'versionCode=89 ' "$HOME/new.txt"
grep -q 'versionName=0.48.0' "$HOME/new.txt"
python3 - <<'PY'
import os,re
from pathlib import Path
p=Path(os.environ['HOME'])
old,new=(p.joinpath(n).read_text() for n in ('old.txt','new.txt'))
for label in ('userId','dataDir','firstInstallTime'):
 a,b=(re.search(r'^\s*'+label+r'=(.+)$',v,re.M).group(1).strip() for v in (old,new))
 assert a and a==b,(label,a,b)
 print(label, 'preserved:', a)
print('SYNTHETIC_SIGNER_UPGRADE_PASS: exact source 88 -> 89 on API34; not the official APK or device acceptance')
PY
