#!/usr/bin/env bash
set -euo pipefail
# Disposable API30 AOSP image only. The signed app is never altered or rebuilt.
: "${RUNNER_TEMP:?}" "${ANDROID_HOME:?}" "${EVIDENCE_DIR:?}"
work="$RUNNER_TEMP/fenver-emulator-private"
mkdir -p "$work" "$EVIDENCE_DIR"
chmod 700 "$work"
# Fresh ephemeral localhost root and leaf. Never publish these keys or add them to the host trust store.
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj '/CN=Fenver disposable emulator CA' \
  -addext 'basicConstraints=critical,CA:TRUE' -addext 'keyUsage=critical,keyCertSign,cRLSign' \
  -keyout "$work/ca.key" -out "$work/ca.pem" > /dev/null 2>&1
openssl req -newkey rsa:2048 -nodes -subj '/CN=10.0.2.2' -keyout "$work/server.key" -out "$work/server.csr" > /dev/null 2>&1
printf '%s\n' 'subjectAltName=IP:10.0.2.2' 'extendedKeyUsage=serverAuth' 'basicConstraints=CA:FALSE' > "$work/server.ext"
openssl x509 -req -in "$work/server.csr" -CA "$work/ca.pem" -CAkey "$work/ca.key" -CAcreateserial \
  -days 1 -extfile "$work/server.ext" -out "$work/server.pem" > /dev/null 2>&1
hash=$(openssl x509 -in "$work/ca.pem" -subject_hash_old -noout)
cp "$work/ca.pem" "$work/$hash.0"

# Root is required only on the synthetic emulator (never a private physical phone).
adb root
adb wait-for-device
[[ $(adb shell id -u | tr -d '\r') == 0 ]]
adb disable-verity
adb reboot
adb wait-for-device
for i in $(seq 1 90); do [[ $(adb shell getprop sys.boot_completed | tr -d '\r') == 1 ]] && break; sleep 2; done
[[ $(adb shell getprop sys.boot_completed | tr -d '\r') == 1 ]]
adb root
adb wait-for-device
adb remount
adb push "$work/$hash.0" "/system/etc/security/cacerts/$hash.0"
adb shell chmod 644 "/system/etc/security/cacerts/$hash.0"
adb shell chown root:root "/system/etc/security/cacerts/$hash.0"
adb shell restorecon "/system/etc/security/cacerts/$hash.0"
adb reboot
adb wait-for-device
for i in $(seq 1 90); do [[ $(adb shell getprop sys.boot_completed | tr -d '\r') == 1 ]] && break; sleep 2; done
[[ $(adb shell getprop sys.boot_completed | tr -d '\r') == 1 ]]
adb root
adb wait-for-device
[[ $(adb shell id -u | tr -d '\r') == 0 ]]
adb shell test -f "/system/etc/security/cacerts/$hash.0"
adb shell input keyevent KEYCODE_WAKEUP
adb shell input keyevent 82
adb shell settings put global window_animation_scale 1
adb shell settings put global transition_animation_scale 1
adb shell settings put global animator_duration_scale 1
adb shell settings put secure show_ime_with_hard_keyboard 1

# Build a separate test-only recognition service; the app's own APK remains byte-identical.
SDK="$ANDROID_HOME/platforms/android-34/android.jar"
BT="$ANDROID_HOME/build-tools/34.0.0"
mkdir -p "$work/recognizer-classes" "$work/recognizer-dex"
fixture=tools/android-emulator-acceptance/recognizer
javac -source 8 -target 8 -cp "$SDK" -d "$work/recognizer-classes" "$fixture/FixtureRecognitionService.java"
"$BT/d8" --min-api 24 --lib "$SDK" --output "$work/recognizer-dex" \
  "$work/recognizer-classes/xyz/fenever/qa/recognizer/FixtureRecognitionService.class"
"$BT/aapt" package -f -M "$fixture/AndroidManifest.xml" -S "$fixture/res" -I "$SDK" \
  -F "$work/recognizer-unsigned.apk"
(cd "$work/recognizer-dex" && "$BT/aapt" add "$work/recognizer-unsigned.apk" classes.dex)
"$BT/zipalign" 4 "$work/recognizer-unsigned.apk" "$work/recognizer-aligned.apk"
export FIXTURE_KEY_PASSWORD=$(openssl rand -hex 16)
keytool -genkeypair -keystore "$work/recognizer-test.jks" -storepass "$FIXTURE_KEY_PASSWORD" -keypass "$FIXTURE_KEY_PASSWORD" \
   -alias synthetic -keyalg RSA -keysize 2048 -validity 1 -dname 'CN=Temporary emulator fixture' > /dev/null 2>&1
"$BT/apksigner" sign --ks "$work/recognizer-test.jks" --ks-pass env:FIXTURE_KEY_PASSWORD \
  --key-pass env:FIXTURE_KEY_PASSWORD --out "$work/recognizer.apk" "$work/recognizer-aligned.apk"
adb install "$work/recognizer.apk"
adb shell settings put secure voice_recognition_service xyz.fenever.qa.recognizer/.FixtureRecognitionService

# Local HTTPS only; no calls from the synthetic server to any outside host.
python tools/android-emulator-acceptance/fixture_server.py --cert "$work/server.pem" --key "$work/server.key" \
  --log "$EVIDENCE_DIR/fixture-requests.jsonl" > "$work/server.log" 2>&1 &
echo $! > "$work/server.pid"
for i in $(seq 1 30); do
  if curl --silent --noproxy '*' --cacert "$work/ca.pem" --resolve 10.0.2.2:8443:127.0.0.1 https://10.0.2.2:8443/v1/update/info > /dev/null; then exit 0; fi
  sleep 1
done
exit 1
