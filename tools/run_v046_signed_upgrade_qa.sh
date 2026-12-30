#!/usr/bin/env bash
# Called in a fresh loopback-only namespace by the read-only hosted QA job.
set -euo pipefail
test "${CI:-}" = true
test "$(ip -o link show | wc -l)" -eq 1
ip -o link show lo | grep -q 'UP'
ipv4=$(ip route show default)
ipv6=$(ip -6 route show default)
test -z "$ipv4"
test -z "$ipv6"
mkdir -p "$HOME"
test "$(adb devices | sed '/^$/d')" = "List of devices attached"
serial=emulator-5554
emulator -avd fenver_code86_upgrade_api34 -port 5554 -no-window -no-audio \
  -no-boot-anim -no-snapshot -wipe-data -accel on -gpu swiftshader_indirect \
  > "$HOME/emulator.log" 2>&1 &
pid=$!
cleanup() {
  rc=$?
  trap - EXIT
  timeout 10 adb -s "$serial" emu kill >/dev/null 2>&1 || true
  kill "$pid" 2>/dev/null || true
  timeout 10 adb kill-server >/dev/null 2>&1 || true
  exit "$rc"
}
trap cleanup EXIT
timeout 150 adb -s "$serial" wait-for-device
deadline=$((SECONDS + 180))
until test "$(timeout 8 adb -s "$serial" shell getprop sys.boot_completed | tr -d '\r')" = 1; do
  test "$SECONDS" -lt "$deadline"
  sleep 2
done
python3 "$(dirname "$0")/v046_signed_upgrade_qa.py" exercise "$1"
