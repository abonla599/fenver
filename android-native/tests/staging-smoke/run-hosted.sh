#!/usr/bin/env bash
# Dedicated disposable, no-network Linux AVD. Never run on a user device.
set -euo pipefail
test "${CI:-}" = true
# A clean private network namespace has only an enabled loopback interface.
links=$(ip -o link show | wc -l)
test "$links" -eq 1
ip -o link show lo | grep -q 'UP'
# A failed route query must not look like an empty routing table.
ipv4=$(ip route show default)
ipv6=$(ip -6 route show default)
test -z "$ipv4"
test -z "$ipv6"
mkdir -p "$HOME"
cd "$(dirname "$0")/../.."
apk=app/build/outputs/apk/staging/app-staging.apk
digest=$(sha256sum "$apk" | cut -d ' ' -f1)
serial=emulator-5554
adb start-server
test "$(adb devices | sed '/^$/d')" = "List of devices attached"
emulator -avd fenver_ci_api34 -port 5554 -no-window -no-audio -no-boot-anim \
  -no-snapshot -wipe-data -accel on -gpu swiftshader_indirect \
  > "$HOME/emulator.log" 2>&1 &
emulator_pid=$!
cleanup() {
  rc=$?
  trap - EXIT
  if test "$rc" -ne 0; then
    tail -80 "$HOME/emulator.log" || true
    timeout 10 adb -s "$serial" logcat -d -t 200 -s AndroidRuntime || true
  fi
  timeout 10 adb -s "$serial" emu kill || true
  kill "$emulator_pid" 2>/dev/null || true
  timeout 10 adb kill-server || true
  exit "$rc"
}
trap cleanup EXIT
timeout 150 adb -s "$serial" wait-for-device
deadline=$((SECONDS + 180))
until test "$(timeout 8 adb -s "$serial" shell getprop sys.boot_completed | tr -d '\r')" = 1; do
  test "$SECONDS" -lt "$deadline"
  sleep 2
done
test "$(adb -s "$serial" shell getprop ro.kernel.qemu | tr -d '\r')" = 1
test "$(adb -s "$serial" shell getprop ro.build.version.sdk | tr -d '\r')" = 34
adb -s "$serial" shell wm dismiss-keyguard
adb -s "$serial" shell settings put global window_animation_scale 0
adb -s "$serial" shell settings put global transition_animation_scale 0
adb -s "$serial" shell settings put global animator_duration_scale 0
adb -s "$serial" shell getprop ro.product.model
adb -s "$serial" shell getprop ro.build.version.release
apk_info=$(adb -s "$serial" install "$apk")
printf '%s\n' "$apk_info" | tail -1 | grep -qx Success
python3 tests/staging-smoke/run.py --serial "$serial" --sha256 "$digest"
