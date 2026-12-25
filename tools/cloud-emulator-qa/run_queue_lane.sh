#!/usr/bin/env bash
# Requires the already-booted designated disposable emulator and locked backend deps.
set -euo pipefail
[[ "$GITHUB_ACTIONS" == true && "$RUNNER_OS" == Linux && "$ANDROID_SERIAL" == emulator-5554 ]]
[[ "$(adb shell getprop ro.kernel.qemu | tr -d '\r')" == 1 ]]
# Guest egress is closed before app execution, and reinstalled after reboots.
# App and synthetic server can communicate only on the one host-loopback alias.
seal_guest_network() {
  adb root
  timeout 60 adb wait-for-device
  adb shell id | grep -q 'uid=0(root)'
  adb shell 'set -e
    iptables -N FENVER_CI_EGRESS 2>/dev/null || true
    iptables -F FENVER_CI_EGRESS
    iptables -A FENVER_CI_EGRESS -o lo -j RETURN
    iptables -A FENVER_CI_EGRESS -d 10.0.2.2 -p tcp --dport 18000 -j RETURN
    iptables -A FENVER_CI_EGRESS -j REJECT
    iptables -C OUTPUT -j FENVER_CI_EGRESS || iptables -I OUTPUT 1 -j FENVER_CI_EGRESS
    iptables -C OUTPUT -j FENVER_CI_EGRESS
    iptables -C FENVER_CI_EGRESS -j REJECT
    ip6tables -N FENVER_CI_EGRESS 2>/dev/null || true
    ip6tables -F FENVER_CI_EGRESS
    ip6tables -A FENVER_CI_EGRESS -o lo -j RETURN
    ip6tables -A FENVER_CI_EGRESS -j REJECT
    ip6tables -C OUTPUT -j FENVER_CI_EGRESS || ip6tables -I OUTPUT 1 -j FENVER_CI_EGRESS
    ip6tables -C OUTPUT -j FENVER_CI_EGRESS
    ip6tables -C FENVER_CI_EGRESS -j REJECT'
}
if [[ "${1:-}" == --seal-only ]]; then
  seal_guest_network
  exit 0
fi
: "${QA_ARTIFACTS:?}" "${RUNNER_TEMP:?}"
work=$(mktemp -d "$RUNNER_TEMP/fenver-queue-tls.XXXXXX")
chmod 700 "$work"
fixture_pid=
cleanup() {
  if [[ -n "$fixture_pid" ]]; then
    kill "$fixture_pid" >/dev/null 2>&1 || true
    wait "$fixture_pid" || true
  fi
  rm -rf -- "$work"
}
trap cleanup EXIT
umask 077

# Ephemeral private CA and leaf, only valid inside this disposable test.
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -sha256 \
  -subj '/CN=Fenver isolated emulator CA' \
  -addext 'basicConstraints=critical,CA:TRUE,pathlen:0' \
  -addext 'keyUsage=critical,keyCertSign,cRLSign' \
  -keyout "$work/ca.key" -out "$work/ca.pem" >/dev/null 2>&1
openssl req -newkey rsa:2048 -nodes -sha256 -subj '/CN=10.0.2.2' \
  -keyout "$work/leaf.key" -out "$work/leaf.csr" >/dev/null 2>&1
cat > "$work/leaf.ext" <<EOF
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=IP:10.0.2.2,IP:127.0.0.1
EOF
openssl x509 -req -in "$work/leaf.csr" -CA "$work/ca.pem" -CAkey "$work/ca.key" \
  -CAcreateserial -days 1 -sha256 -extfile "$work/leaf.ext" -out "$work/leaf.pem" >/dev/null 2>&1
openssl verify -CAfile "$work/ca.pem" "$work/leaf.pem"

wait_boot() {
  timeout 150 adb wait-for-device
  timeout 240 bash -c 'until [[ $(adb shell getprop sys.boot_completed 2>/dev/null | tr -d "\r") == 1 ]]; do sleep 3; done'
  adb shell input keyevent KEYCODE_WAKEUP
  adb shell wm dismiss-keyguard || true
}
# Trust the CA only inside the rootable disposable AOSP emulator system store.
# Never modify the checked-out application/network security or any real device.
adb root
timeout 60 adb wait-for-device
adb shell id | grep -q 'uid=0(root)'
adb disable-verity
adb reboot
wait_boot
adb root
timeout 60 adb wait-for-device
adb shell id | grep -q 'uid=0(root)'
adb remount
hash=$(openssl x509 -subject_hash_old -in "$work/ca.pem" -noout)
[[ "$hash" =~ ^[a-f0-9]{8}$ ]]
target="/system/etc/security/cacerts/$hash.0"
if adb shell test -e "$target"; then
  echo "Unexpected system trust filename collision" >&2
  exit 1
fi
adb push "$work/ca.pem" "$target"
adb shell chmod 0644 "$target"
adb shell chown 0:0 "$target"
adb reboot
wait_boot
expected_hash=$(sha256sum "$work/ca.pem" | awk '{print $1}')
actual_hash=$(adb shell sha256sum "$target" | tr -d '\r' | awk '{print $1}')
[[ "$expected_hash" == "$actual_hash" ]]
seal_guest_network

# Port must still be free; fixture binds only host loopback, reached as 10.0.2.2
# from the emulator. Host accesses 127.0.0.1 with normal certificate validation.
if ss -ltn | grep -Eq '[:.]18000[[:space:]]'; then
  echo "Unexpected backend on fixture port" >&2
  exit 1
fi
python tools/cloud-emulator-qa/queue_fixture.py --repo "$PWD" --work "$work" \
  --cert "$work/leaf.pem" --key "$work/leaf.key" > "$work/fixture.log" 2>&1 &
fixture_pid=$!
# No auth token/password/key or raw fixture logs leave the private work directory.
for _ in $(seq 1 90); do
  kill -0 "$fixture_pid" || { echo "Fixture startup failed" >&2; exit 1; }
  if [[ -s "$work/ready.json" ]] && curl -fsS --max-time 3 --cacert "$work/ca.pem" https://127.0.0.1:18000/health >/dev/null; then
    break
  fi
  sleep 1
done
[[ -s "$work/ready.json" ]]
python tools/cloud-emulator-qa/queue_smoke.py --ready "$work/ready.json" --ca "$work/ca.pem" --evidence "$QA_ARTIFACTS"
