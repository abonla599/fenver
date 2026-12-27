"""Strict paired release gate for the 0.44 installer and server."""
import argparse
import subprocess
import sys
from pathlib import Path

import pre_tag_gate as base
import promote_v044_candidate as candidate

ROOT = Path(__file__).resolve().parents[1]


def check_v044_candidate_materials(root, runtime):
    root = Path(root)
    try:
        pin, _seed = candidate.load_candidate_materials(root)
        candidate.verify_candidate_source(pin, root)
        if runtime:
            manifest, reason, path = base.load_announcement(str(root))
            if manifest is None:
                return False, "runtime manifest unavailable: " + reason
            expected = Path(base.runtime_manifest_path(str(root))).resolve()
            if expected == Path(base.seed_manifest_path(str(root))).resolve():
                return False, "runtime override points at packaged seed; deployment evidence required"
            if not path or Path(path).resolve() != expected:
                return False, "runtime manifest missing; seed fallback is not deployment evidence"
            if candidate.read_json(expected) != manifest:
                return False, "runtime manifest changed during verification"
            candidate.require_seed_binding(pin, manifest)
        return True, "verified code84 candidate binding"
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        return False, str(exc)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pre-build", action="store_true")
    mode.add_argument("--check-local", action="store_true")
    args = parser.parse_args(argv)
    root = str(ROOT)
    # Enforce the same installer identity and paired scope in both modes.
    try:
        declarations = (ROOT / "android-native/app/build.gradle").read_text(encoding="utf-8")
        candidate.validate_installer_tag(declarations, "refs/tags/" + candidate.TAG)
    except (OSError, ValueError) as exc:
        print("V044-PRETAG=REFUSED: invalid installer identity: " + str(exc), file=sys.stderr)
        return 1
    if base.note_scope_value(root, candidate.TAG, True) != ("installer", None):
        print("V044-PRETAG=REFUSED: paired installer release required", file=sys.stderr)
        return 1

    # Both the pre-build and final release must use a clean tree at the local tag.
    ok, token, detail = base.check_build_provenance(root, candidate.TAG)
    if not ok:
        print("V044-PRETAG=REFUSED: " + token + ": " + detail, file=sys.stderr)
        return 2 if token == "git-unreadable" else 1
    ok, detail = check_v044_candidate_materials(ROOT, runtime=args.check_local)
    if not ok:
        print("V044-PRETAG=REFUSED: candidate unverified: " + detail, file=sys.stderr)
        return 1

    # Delegate the unchanged canonical gate; no URL, timeout, or waiver is
    # accepted from this entry point. This includes quarantine and prior-tree
    # checks in the final mode, plus live/local health and exact APK material.
    flag = "--pre-build" if args.pre_build else "--check-local"
    verdict = base.main(["--expect", candidate.TAG, flag])
    if verdict != 0:
        return verdict
    print("V044-PRETAG=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
