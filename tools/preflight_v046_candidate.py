"""Read-only development check for the unpublished 0.46.0/code86 draft.

No network, signing or publication authority. Use a clean, committed dev tree.
The printed source identity is observational, never independent approval.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys

import preflight_v045_promotion as previous
from promote_v044_candidate import require
from verify_release_apk import require_public_guide_versions

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = "530072a8c42f98dcc5828bf38a5140eff2825c5d"
BASE = "37c4d3f9478e6286b4c3d9fde1e0f98c3a0a7442"
BASE_TREE = "b74c4cb7e27f58b3be1dc6670dd6d932d70c755d"
VERSION = "0.46.0"
CODE = 86
TAG = "v" + VERSION
NOTE = f"docs/releases/{TAG}.md"
PIN = "tools/v046-code86-candidate-artifact.json"


def check_draft(root, env):
    ref = env.get("GITHUB_REF") or previous.git(root, "symbolic-ref", "HEAD")
    require(ref.startswith("refs/heads/dev/") and not env.get("GITHUB_BASE_REF")
            and env.get("GITHUB_EVENT_NAME", "push") == "push", "development branch only")
    source = dict(commit=previous.git(root, "rev-parse", "HEAD"),
                  tree=previous.git(root, "rev-parse", "HEAD^{tree}"),
                  android_tree=previous.git(root, "rev-parse", "HEAD:android-native"))
    require(env.get("GITHUB_SHA", source["commit"]) == source["commit"], "wrong checkout")
    return check_materials(root, source)


def check_materials(root, source):
    """Shared read-only source/material verification; no signing authorization.

    The dev entry point and dedicated exact-branch dispatch gate independently
    enforce their own context before accepting these material checks.
    """
    root = Path(root)
    previous.verify_checkout(root, source)
    previous.git(root, "merge-base", "--is-ancestor", PUBLISHED, BASE)
    previous.git(root, "merge-base", "--is-ancestor", BASE, "HEAD")
    require(previous.git(root, "rev-parse", BASE + "^{tree}") == BASE_TREE, "wrong dev baseline")
    previous.verify_public_inputs(root)
    previous.verify_tracked_regular(root, NOTE)
    previous.verify_tracked_regular(root, previous.PIN)
    for name in (previous.SEED, previous.PIN, previous.NOTE, previous.CHANGELOG,
                 previous.README, previous.NATIVE_GUIDE, previous.USER_GUIDE):
        require((root / name).read_bytes() == previous.git_bytes(root, "show", PUBLISHED + ":" + name),
                "published 0.45 material changed: " + name)
    previous.require_seed_binding(previous.read_json(root / previous.PIN), previous.read_json(root / previous.SEED))
    require(require_public_guide_versions(root, previous.VERSION) == previous.CODE, "wrong public guides")
    require(not os.path.lexists(root / PIN), "unexpected code86 artifact pin")
    require(previous._gradle_release_identity(root) == (VERSION, CODE), "wrong Android version")
    require(previous.release_marker.note_is_draft((root / NOTE).read_text(encoding="utf-8"))
            and previous.release_marker.note_scope_value(str(root), TAG) == ("installer", None),
            "expected paired installer draft")
    previous.gen_changelog.require_public_installable(root, previous.VERSION)
    notes = previous.gen_changelog.load_releases(root / "docs/releases", include_drafts=True)
    public = previous.gen_changelog.build(str(root))["releases"]
    require({r["version"] for r in notes} - {r["version"] for r in public} == {VERSION},
            "unexpected draft set")
    require(previous.release_marker.evaluate(str(root), TAG)[0] == 0, "wrong release marker")
    previous.verify_checkout(root, source)
    return source


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--check-draft", required=True, action="store_true")
    parser.parse_args(argv)
    try:
        source = check_draft(ROOT, os.environ)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError,
            previous.release_marker.MarkerSourceError) as exc:
        print(f"V046-DRAFT=REFUSED: {exc}", file=sys.stderr)
        return 1
    print("V046-DRAFT=PASS (local materials only)", source)
    return 0


if __name__ == "__main__":
    sys.exit(main())
