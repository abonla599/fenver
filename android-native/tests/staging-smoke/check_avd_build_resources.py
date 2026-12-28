"""Read-only, conservative resource screen for a full source-built AOSP AVD.

This checks visible Linux resources before downloading or building anything.
The Android documentation describes a current full AOSP reference (not an
exact source size or minimum for the pinned Android 14 tag). A positive result
is NOT evidence that an image was built, booted, or trusted by the app.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys

REFERENCE_DISK_BYTES = 400 * 10**9
REFERENCE_RAM_BYTES = 64 * 10**9
REFERENCE_URL = "https://source.android.com/docs/setup/start/requirements"


def available_ram(meminfo: str) -> int:
    rows = re.findall(r"^MemAvailable:\s+([0-9]+)\s+kB\s*$", meminfo, re.MULTILINE)
    if len(rows) != 1:
        raise ValueError("MemAvailable not reported")
    return int(rows[0]) * 1024


def resource_screen(disk: int, available_ram_bytes: int, kvm_accessible: bool) -> dict:
    if type(disk) is not int or disk < 0 or type(available_ram_bytes) is not int or available_ram_bytes < 0:
        raise ValueError("invalid measured capacity")
    if type(kvm_accessible) is not bool:
        raise ValueError("invalid KVM availability")
    blockers = []
    if disk < REFERENCE_DISK_BYTES:
        blockers.append("FULL_AOSP_REFERENCE_DISK_NOT_MET")
    if available_ram_bytes < REFERENCE_RAM_BYTES:
        blockers.append("FULL_AOSP_REFERENCE_RAM_NOT_MET")
    if not kvm_accessible:
        blockers.append("KVM_NOT_ACCESSIBLE_FOR_AVD_BOOT")
    return {
        "status": "BLOCKED_RESOURCE_SCREEN" if blockers else "RESOURCE_SCREEN_ONLY_NOT_BUILT_OR_BOOTED",
        "scope": "synthetic_disposable_aosp_full_source_reference",
        "reference_url": REFERENCE_URL,
        "free_disk_bytes": disk,
        "visible_available_ram_bytes": available_ram_bytes,
        "kvm_accessible": kvm_accessible,
        "reference_disk_bytes": REFERENCE_DISK_BYTES,
        "reference_ram_bytes": REFERENCE_RAM_BYTES,
        "blockers": blockers,
        "image_built": False,
        "image_booted": False,
        "app_tls_verified": False,
        "physical_device_verified": False,
    }


def check(workspace: Path) -> dict:
    if not workspace.is_dir():
        raise ValueError("existing intended source/output filesystem required")
    memory = available_ram(Path("/proc/meminfo").read_text(encoding="ascii"))
    kvm = Path("/dev/kvm")
    try:
        kvm_accessible = stat.S_ISCHR(kvm.stat().st_mode) and os.access(kvm, os.R_OK | os.W_OK)
    except FileNotFoundError:
        kvm_accessible = False
    return resource_screen(shutil.disk_usage(workspace).free, memory, kvm_accessible)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--workspace", type=Path, required=True,
                        help="Existing filesystem intended to hold source and build output")
    args = parser.parse_args(argv)
    try:
        result = check(args.workspace)
    except (OSError, ValueError):
        print("BLOCKED_RESOURCE_SCREEN_UNAVAILABLE", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 2 if result["blockers"] else 0


if __name__ == "__main__":
    sys.exit(main())
