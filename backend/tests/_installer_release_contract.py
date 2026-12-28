"""Shared read-only installed-version contract for historical Android UI tests.

The UI contracts keep their original feature release-note assertions. This
check follows the actual current installer declaration rather than pinning a
different release number every time Gradle advances. It is not authorization
to publish, sign, or skip an independent release gate.
"""

import json
from pathlib import Path
import re
import sys

TOOLS = Path(__file__).resolve().parents[2] / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import gen_changelog
import release_marker
from verify_release_apk import (
    _gradle_release_identity,
    require_public_guide_versions,
    require_public_release_docs,
    verify_signature,
)

# Immutable continuity floor: the already accepted 0.45.0 / code85 installer.
# This is a lower bound, not the current release identity or a value to bump.
_PUBLISHED_FLOOR = (0, 45, 0)
_CODE_FLOOR = 85


def assert_declared_installer_release(root):
    root = Path(root)
    declared, code = _gradle_release_identity(root)
    published = json.loads((root / "backend/app/web/site/version.json").read_text(encoding="utf-8"))
    public_version = published.get("version")
    public_code = require_public_guide_versions(root, public_version)
    public_key = release_marker.version_key(public_version)
    declared_key = release_marker.version_key(declared)
    assert (
        (public_key == _PUBLISHED_FLOOR and public_code == _CODE_FLOOR)
        or (public_key > _PUBLISHED_FLOOR and public_code > _CODE_FLOOR)
    ), "published installer continuity floor"
    assert declared_key >= public_key, "declared installer version regresses below published baseline"
    assert published.get("apk_name") == f"fenver-{public_version}.apk", "published APK identity mismatch"
    assert type(published.get("size")) is int and published["size"] > 0, "invalid published APK byte size"
    assert re.fullmatch(r"[0-9a-f]{64}", str(published.get("sha256", ""))), "invalid published APK SHA256"
    verify_signature(published)
    release_marker.released_note_versions(str(root))  # reject duplicate/noncanonical note names
    gen_changelog.require_public_installable(root, public_version)

    # Check the file belonging to the *declared* installer, not only the
    # historical UI feature note or whatever release note happens to be newest.
    note = Path(release_marker.release_note_path(str(root), declared))
    assert note.is_file(), f"missing declared installer release note: v{declared}"
    text = note.read_text(encoding="utf-8")
    headings = re.findall(r"(?m)^#[ \t]+([^\n]+)$", text)
    assert len(headings) == 1 and re.match(r"^v" + re.escape(declared) + r"(?:[ \t：:]|$)", headings[0]), (
        f"declared installer release note title does not match v{declared}"
    )
    draft = release_marker.note_is_draft(text)
    scope, reason = release_marker.note_scope_value(str(root), declared, require_publishable=not draft)
    # The existing parser defaults an unmarked *published* note to installer.
    # Drafts never receive that default: they require an explicit installer scope.
    valid_scope = (scope == release_marker.SCOPE_INSTALLABLE if draft else
                   scope in (None, release_marker.SCOPE_INSTALLABLE, release_marker.SCOPE_ANDROID_ONLY))
    assert reason is None and valid_scope, "declared installer note requires valid installer scope"
    parsed = gen_changelog.parse_release(text, declared)
    assert parsed["sections"], "declared installer release note has no substantive sections"

    appjs = (root / release_marker.APP_JS_RELPATH).read_text(encoding="utf-8")
    marker = release_marker.marker_for(declared)
    assert (sum(version == declared for _, version in release_marker.marker_lines(appjs)) == 1
            and release_marker.count_marker_lines(appjs, marker) == 1), (
        "declared installer must retain exactly one release marker"
    )
    all_notes = gen_changelog.load_releases(str(root / "docs/releases"), include_drafts=True)
    public_notes = gen_changelog.build(str(root))["releases"]
    drafts = {row["version"] for row in all_notes} - {row["version"] for row in public_notes}
    if declared_key == public_key:
        assert not draft and not drafts, "published installer must have a public note and no pending draft"
        require_public_release_docs(root, declared)  # exact versionCode/name and guide agreement
    else:
        assert code > public_code, "candidate versionCode must advance beyond published installer"
        assert draft and drafts == {declared}, "new declared installer must be the sole unpublished draft"
        rc, lines = release_marker.evaluate(str(root), "v" + declared)
        assert rc == 0, "\n".join(lines)
