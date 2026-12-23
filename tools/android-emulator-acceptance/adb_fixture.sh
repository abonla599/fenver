#!/usr/bin/env bash
# Bounded adb helpers for the disposable hosted emulator, not a live device.
# Sourced only by the synthetic fixture and host-only regression.
fixture_checkpoint() {
    FIXTURE_STAGE=$1
    printf 'FIXTURE %s\n' "$FIXTURE_STAGE" | tee -a "$EVIDENCE_DIR/fixture-steps.log"
}

fixture_select_emulator() {
    local devices
    devices=$(timeout --kill-after=5s 15s adb devices -l) || return 1
    local -a targets
    mapfile -t targets < <(printf '%s\n' "$devices" | awk 'NR>1 && NF {print $1 " " $2}')
    [[ ${#targets[@]} -eq 1 ]] || return 1
    [[ ${targets[0]} =~ ^(emulator-[0-9]+)\ device$ ]] || return 1
    FIXTURE_SERIAL=${BASH_REMATCH[1]}
    export ANDROID_SERIAL="$FIXTURE_SERIAL"
    [[ -z ${GITHUB_ENV:-} ]] || printf 'ANDROID_SERIAL=%s\n' "$FIXTURE_SERIAL" >> "$GITHUB_ENV"
}

fixture_adb() {
    local limit=$1
    shift
    : "${FIXTURE_SERIAL:?disposable emulator not selected}"
    timeout --kill-after=5s "$limit" adb -s "$FIXTURE_SERIAL" "$@"
}

fixture_boot_id() {
    local id
    id=$(fixture_adb 10s shell cat /proc/sys/kernel/random/boot_id | tr -d '\r') || return 1
    [[ $id =~ ^[0-9a-fA-F-]{36}$ ]] || return 1
    printf '%s\n' "$id"
}

fixture_wait_for_new_boot() {
    local prior=$1 budget=${2:-240} boot status deadline devices target state
    [[ $prior =~ ^[0-9a-fA-F-]{36}$ ]] || return 1
    [[ $budget =~ ^[0-9]+$ ]] && (( budget > 0 && budget <= 240 )) || return 1
    deadline=$((SECONDS + budget))
    # adb can briefly report the old device as connected even after reboot.
    # Reconnect only the already-proven sole disposable emulator if offline.
    # A changed boot ID remains essential; boot_completed alone can be stale.
    while (( SECONDS < deadline )); do
        devices=$(timeout --kill-after=5s 10s adb devices -l) || return 1
        local -a targets
        mapfile -t targets < <(printf '%s\n' "$devices" | awk 'NR>1 && NF {print $1 " " $2}')
        if (( ${#targets[@]} == 0 )); then sleep 1; continue; fi
        [[ ${#targets[@]} -eq 1 ]] || return 1
        read -r target state <<< "${targets[0]}"
        [[ $target == "$FIXTURE_SERIAL" ]] || return 1
        case "$state" in
            offline)
                fixture_adb 10s reconnect offline || true
                sleep 2
                continue ;;
            device) ;;
            *) return 1 ;;
        esac
        boot=$(fixture_boot_id 2>/dev/null) || boot=""
        status=$(fixture_adb 10s shell getprop sys.boot_completed 2>/dev/null | tr -d '\r') || status=""
        if [[ -n $boot && $boot != "$prior" && $status == 1 ]]; then
            return 0
        fi
        sleep 1
    done
    echo "FIXTURE failed: changed boot ID and boot_completed not observed" >&2
    return 1
}

fixture_root() {
    fixture_adb 30s root || return 1
    fixture_adb 90s wait-for-device || return 1
    local deadline=$((SECONDS + 30))
    while (( SECONDS < deadline )); do
        local uid
        uid=$(fixture_adb 10s shell id -u 2>/dev/null | tr -d '\r') || uid=""
        [[ $uid != 0 ]] || return 0
        sleep 1
    done
    echo "FIXTURE failed: root UID not observed" >&2
    return 1
}

fixture_reboot() {
    local old_id
    old_id=$(fixture_boot_id) || return 1
    fixture_adb 30s reboot || return 1
    fixture_wait_for_new_boot "$old_id"
}

fixture_remount_system() {
    # Official emulator -writable-system flow: root, then remount. No need
    # to force a reboot unless the platform explicitly asks for one.
    local output rc=0
    output=$(fixture_adb 120s remount 2>&1) || rc=$?
    printf '%s\n' "$output"
    [[ $rc -ne 124 && $rc -ne 137 ]] || return 1
    if printf '%s\n' "$output" | grep -Eiq '(must|please|need to|now)[[:space:]]+reboot|reboot[[:space:]]+(is[[:space:]]+)?(required|needed|necessary)|reboot.*(take effect|to enable|for settings)'; then
        fixture_checkpoint "platform explicitly requires remount reboot"
        fixture_reboot || return 1
        fixture_root || return 1
        output=$(fixture_adb 120s remount 2>&1) || return 1
        printf '%s\n' "$output"
        if printf '%s\n' "$output" | grep -Eiq '(must|please|need to|now)[[:space:]]+reboot|reboot[[:space:]]+(is[[:space:]]+)?(required|needed|necessary)|reboot.*(take effect|to enable|for settings)'; then
            echo "FIXTURE failed: remount still requests reboot" >&2
            return 1
        fi
    elif [[ $rc -ne 0 ]]; then
        echo "FIXTURE failed: remount refused without explicit reboot requirement" >&2
        return 1
    else
        fixture_checkpoint "direct writable-system remount returned success; verify actual CA write"
    fi
}

fixture_peer_ca_context() {
    local destination=$1 listing name peer_context
    listing=$(fixture_adb 20s shell ls /system/etc/security/cacerts | tr -d '\r') || return 1
    while IFS= read -r name; do
        if [[ $name =~ ^[0-9a-f]{8}[.][0-9]+$ && /system/etc/security/cacerts/$name != "$destination" ]]; then
            peer_context=$(fixture_adb 20s shell ls -Zd "/system/etc/security/cacerts/$name" | tr -d '\r' | awk '{print $1}') || return 1
            [[ $peer_context =~ ^u:object_r:[A-Za-z0-9_]+:s0$ ]] || return 1
            printf '%s\n' "$peer_context"
            return 0
        fi
    done <<< "$listing"
    return 1
}

fixture_verify_ca() {
    local remote=$1 expected_sha=$2 expected_context=$3 actual mode context
    fixture_adb 20s shell test -f "$remote" || return 1
    actual=$(fixture_adb 20s exec-out cat "$remote" | sha256sum | awk '{print $1}') || return 1
    mode=$(fixture_adb 20s shell stat -c '%a:%u:%g' "$remote" | tr -d '\r') || return 1
    context=$(fixture_adb 20s shell ls -Zd "$remote" | tr -d '\r' | awk '{print $1}') || return 1
    [[ $expected_sha =~ ^[0-9a-f]{64}$ && $actual == "$expected_sha" &&
       $mode == 644:0:0 && $context == "$expected_context" &&
       $expected_context =~ ^u:object_r:[A-Za-z0-9_]+:s0$ ]] || return 1
    fixture_checkpoint "exact synthetic CA verified SHA256 owner=root:root mode=644 context matches system peer"
}

fixture_failure_diagnostics() {
    local code=$1
    [[ $code -ne 0 ]] || return 0
    {
        printf 'FIXTURE FAILED stage=%s exit=%s\n' "${FIXTURE_STAGE:-unknown}" "$code"
        timeout --kill-after=5s 10s adb devices -l || true
        if [[ -n ${FIXTURE_SERIAL:-} ]]; then
            fixture_adb 10s shell getprop sys.boot_completed || true
            fixture_adb 10s shell id -u || true
        fi
    } | tee -a "$EVIDENCE_DIR/fixture-steps.log" >&2
}
