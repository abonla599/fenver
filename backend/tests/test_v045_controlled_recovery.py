"""Strict one-off recovery workflow boundary; no release/network actions."""
import ast
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[2]

def test_recovery_branch_requires_exact_dispatch_and_review():
    doc = yaml.safe_load((ROOT / ".github/workflows/release-apk.yml").read_text(encoding="utf8"))
    jobs = doc["jobs"]
    branch = "refs/heads/release-recovery/v0450-code85"
    assert branch in jobs["scope"]["if"]
    for name in ("code85_recovery_check", "code85_recovery_publish"):
        job = jobs[name]
        assert job["if"] == (
            "github.event_name == 'workflow_dispatch' && github.repository == 'abonla599/fenver' && "
            "github.ref == '" + branch + "' && inputs.expected_commit == github.sha && "
            "vars.V045_RECOVERY_COMMIT == github.sha")
        assert job["steps"][0]["with"]["persist-credentials"] is False
        assert job["steps"][0]["with"]["ref"] == "${{ github.sha }}"
    assert jobs["code85_recovery_check"]["permissions"] == {"contents":"read","actions":"read"}
    publish = jobs["code85_recovery_publish"]
    assert publish["needs"] == "code85_recovery_check"
    assert publish["environment"] == "fenver-v045-recovery"
    assert publish["concurrency"] == {"group":"fenver-code85-publication","cancel-in-progress":False}
    assert publish["permissions"] == {"contents":"write","actions":"read"}
    assert "refs/tags/v0.45.0" in jobs["code85_check"]["if"]

def test_recovery_preserves_original_tag_and_checks_exact_archive_transport():
    source = (ROOT / "tools/recover_v045_artifact_publication.py").read_text(encoding="utf8")
    ast.parse(source)
    for token in ("52278459891", "161672498080", "HTTP 415",
                  "Accept: application/vnd.github+json", "GITHUB_RUN_ATTEMPT",
                  "V045_RECOVERY_COMMIT", "V045_ACCEPTED_COMMIT",
                  "verify_candidate_source", "verify_ci_records", "verify_metadata",
                  "verify_archive", "sdk_verify", "verify_release_apk", "matching_releases",
                  "required", "code85_recovery_check"):
        if token != "required":
            assert token in source
    assert "refs/tags/" in source
    assert "git push" not in source and "tag --force" not in source
