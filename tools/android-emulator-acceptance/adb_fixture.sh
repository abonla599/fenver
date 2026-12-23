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
    local prior=$1 budget=${2:-180} boot status deadline
    [[ $prior =~ ^[0-9a-fA-F-]{36}$ ]] || return 1
    [[ $budget =~ ^[0-9]+$ ]] && (( budget > 0 && budget <= 180 )) || return 1
    deadline=$((SECONDS + budget))
    # adb can briefly report the old device as connected even after reboot.
    # A changed boot ID is essential; boot_completed alone can be stale.
    while (( SECONDS < deadline )); do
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
    fixture_adb 30s root
    fixture_adb 90s wait-for-device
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
    old_id=$(fixture_boot_id)
    fixture_adb 30s reboot
    fixture_adb 90s wait-for-device
    fixture_wait_for_new_boot "$old_id"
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
