"""Read-only 0.45 development candidate verification; never signs or publishes.

This deliberately verifies the *draft* state. The published 0.44 manifest is
still the only download authority. The historical 0.44 signing path must not
be reused for 0.45. A new immutable promotion path and validated deployment,
upgrade and rollback evidence are separate prerequisites.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys

import gen_changelog
import release_marker
from promote_v044_candidate import read_json, require
from verify_release_apk import (
    _gradle_release_identity, require_public_guide_versions, verify_signature,
)

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.45.0"
CODE = 85
PREVIOUS = "0.44.0"
PREVIOUS_CODE = 84
PUBLISHED_HEAD = "da2a779c6bdf853a0f1acf8b5ea3ed48fb13d10f"
SEED_PATH = Path("backend/app/web/site/version.json")
PIN_PATH = Path("tools/v045-code85-candidate-artifact.json")


def published_seed(root):
    """Resolve the known official commit, never an arbitrary/current tag name."""
    subprocess.run(["git", "merge-base", "--is-ancestor", PUBLISHED_HEAD, "HEAD"],
                   cwd=root, check=True, capture_output=True, timeout=30)
    return subprocess.check_output(
        ["git", "show", f"{PUBLISHED_HEAD}:{SEED_PATH.as_posix()}"],
        cwd=root, timeout=30,
    )


def check_draft(root, env):
    root = Path(root)
    ref, base = env.get("GITHUB_REF", ""), env.get("GITHUB_BASE_REF", "")
    require(ref != "refs/heads/main" and base != "main"
            and not ref.startswith(("refs/tags/", "refs/heads/release-prep/")),
            "draft preparation is development-only")
    check_draft_materials(root)


def check_draft_materials(root):
    """Shared content checks; callers still enforce their own exact context."""
    root = Path(root)
    require(_gradle_release_identity(root) == (VERSION, CODE),
            "incorrect 0.45 candidate declaration")
    note = root / f"docs/releases/v{VERSION}.md"
    require(release_marker.note_is_draft(note.read_text(encoding="utf-8"))
            and release_marker.note_scope_value(str(root), VERSION) == ("installer", None),
            "explicit paired installer draft required")
    public = gen_changelog.require_public_installable(root, PREVIOUS)
    require(public == PREVIOUS, "public head differs")
    public_versions = {row["version"] for row in gen_changelog.build(str(root))["releases"]}
    all_versions = {row["version"] for row in
                    gen_changelog.load_releases(root / "docs/releases", include_drafts=True)}
    require(all_versions - public_versions == {VERSION}, "unexpected draft notes")
    require((root / SEED_PATH).read_bytes() == published_seed(root),
            "public seed differs from verified prior release")
    manifest = read_json(root / SEED_PATH)
    require(manifest.get("version") == PREVIOUS
            and manifest.get("apk_name") == f"fenver-{PREVIOUS}.apk",
            "public seed has wrong release identity")
    verify_signature(manifest)
    require(require_public_guide_versions(root, PREVIOUS) == PREVIOUS_CODE,
            "formal guide installer code differs")
    code, _ = release_marker.evaluate(str(root), "v" + VERSION)
    require(code == 0, "candidate staging marker invalid")
    require(not (root / PIN_PATH).exists(), "unexpected candidate pin in draft state")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--check-draft", required=True, action="store_true")
    parser.parse_args(argv)
    try:
        check_draft(ROOT, os.environ)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        print(f"V045-DEVELOPMENT=REFUSED: {exc}", file=sys.stderr)
        return 1
    print("V045-DEVELOPMENT=PASS (draft only; no signing, deployment or release authority)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
