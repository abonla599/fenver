"""Read-only candidate and promotion material checks; no signing or network."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import preflight_v045_promotion as gate
import preflight_v045_candidate as draft
import promote_v044_candidate as historical
import gen_changelog


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def put(root, name, content):
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content if isinstance(content, bytes) else content.encode())
    return target


def commit(root):
    git(root, "add", ".")
    git(root, "commit", "-m", "fixture")
    return identity(root)


def identity(root):
    return dict(commit=git(root, "rev-parse", "HEAD"), tree=git(root, "rev-parse", "HEAD^{tree}"),
                android_tree=git(root, "rev-parse", "HEAD:android-native"))


def render_changelog(root):
    put(root, gate.CHANGELOG, gen_changelog.render(gen_changelog.build(str(root))))


@pytest.fixture
def candidate(tmp_path, monkeypatch):
    # Use the verified official code84 seed, not a generated signature.
    previous = draft.published_seed(ROOT)
    root = tmp_path / "candidate"
    root.mkdir()
    git(root, "init")
    git(root, "config", "user.name", "Fixture")
    git(root, "config", "user.email", "fixture@example.invalid")
    put(root, gate.GRADLE, 'versionName "0.45.0"\nversionCode 85\n')
    put(root, "backend/app/web/static/app.js", "/* release-marker-v0.45.0 */\n")
    put(root, gate.NATIVE_GUIDE, "0.44.0 正式版安装包\n- 正式 0.44.0：`versionName` 为 `0.44.0`、`versionCode` 为 84。\n")
    put(root, gate.USER_GUIDE, "本手册面向 **0.44.0 正式版**\n`fenver-0.44.0.apk`\n")
    put(root, gate.README, "**0.44.0**\n- [0.44 更新说明](docs/releases/v0.44.0.md)\n")
    put(root, "docs/releases/v0.44.0.md", "# v0.44.0\n<!-- scope: installer -->\n## 修复了什么\n- fixture\n")
    put(root, gate.NOTE, "# v0.45.0\n<!-- scope: installer -->\n<!-- publication: draft -->\n候选草稿\n## 优化了什么\n- fixture\n")
    put(root, gate.SEED, previous)
    render_changelog(root)
    source = commit(root)
    monkeypatch.setattr(draft, "PUBLISHED_HEAD", source["commit"])
    return root, source


def context(ref, source, event="workflow_dispatch"):
    return {"GITHUB_REPOSITORY": gate.REPO, "GITHUB_EVENT_NAME": event,
            "GITHUB_REF": ref, "GITHUB_SHA": source["commit"]}


def ci_records(source, start=10):
    return [
        dict(id=index, run_attempt=1, head_sha=source["commit"], head_branch=gate.BRANCH,
             path=path, name=name, workflow_id=gate.CI_WORKFLOW_IDS[path],
             event="push", status="completed", conclusion="success",
             repository={"id": 3, "full_name": gate.REPO},
             head_repository={"id": 3, "full_name": gate.REPO})
        for index, (path,name) in enumerate(gate.REQUIRED_CI.items(), start)
    ]


def test_exact_branch_signing_preflight_is_read_only(candidate):
    root, source = candidate
    gate.check_signing_materials(root, context("refs/heads/" + gate.BRANCH, source), source, ci_records(source))
    assert identity(root) == source
    assert git(root, "status", "--porcelain") == ""
    assert not (root / gate.PIN).exists()


@pytest.mark.parametrize("key,value", [
    ("GITHUB_REPOSITORY", "other/fenver"), ("GITHUB_EVENT_NAME", "push"),
    ("GITHUB_REF", "refs/heads/main"), ("GITHUB_REF", "refs/tags/v0.45.0"),
    ("GITHUB_REF", "refs/heads/release-prep/v0440-final-code84-candidate"),
    ("GITHUB_SHA", "f"*40), ("GITHUB_BASE_REF", "main"),
])
def test_wrong_branch_repository_event_or_head_rejected(candidate, key, value):
    root, source = candidate
    env = context("refs/heads/" + gate.BRANCH, source)
    env[key] = value
    with pytest.raises(ValueError):
        gate.check_signing_materials(root, env, source, ci_records(source))


@pytest.mark.parametrize("field", ["commit", "tree", "android_tree"])
def test_source_anchor_must_be_exact(candidate, field):
    root, source = candidate
    wrong = dict(source, **{field: "f"*40})
    with pytest.raises(ValueError):
        gate.check_signing_materials(root, context("refs/heads/" + gate.BRANCH, source), wrong, ci_records(source))


def test_dirty_checkout_and_wrong_code_rejected(candidate):
    root, source = candidate
    put(root, gate.GRADLE, 'versionName "0.45.0"\nversionCode 84\n')
    with pytest.raises(ValueError, match="clean"):
        gate.check_signing_materials(root, context("refs/heads/" + gate.BRANCH, source), source, ci_records(source))
    modified = commit(root)
    with pytest.raises(ValueError, match="declaration"):
        gate.check_signing_materials(root, context("refs/heads/" + gate.BRANCH, modified), modified, ci_records(modified))


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "wrong-head", "wrong-branch",
                                      "wrong-workflow", "wrong-name", "wrong-workflow-id", "wrong-repo", "failed", "queued", "bool-id"])
def test_ci_evidence_is_complete_and_bound(candidate, mutation):
    root, source = candidate
    rows = ci_records(source)
    if mutation == "missing": rows.pop()
    elif mutation == "duplicate": rows.append(dict(rows[0]))
    elif mutation == "wrong-head": rows[0]["head_sha"] = "a"*40
    elif mutation == "wrong-branch": rows[0]["head_branch"] = "main"
    elif mutation == "wrong-workflow": rows[0]["path"] = ".github/workflows/other.yml"
    elif mutation == "wrong-name": rows[0]["name"] = "Other"
    elif mutation == "wrong-workflow-id": rows[0]["workflow_id"] = 999
    elif mutation == "wrong-repo": rows[0]["head_repository"] = {"id": 4, "full_name": gate.REPO}
    elif mutation == "failed": rows[0]["conclusion"] = "failure"
    elif mutation == "queued": rows[0]["status"] = "queued"
    elif mutation == "bool-id": rows[0]["id"] = True
    with pytest.raises(ValueError):
        gate.check_signing_materials(root, context("refs/heads/" + gate.BRANCH, source), source, rows)


def test_only_explicit_web_android_manual_ci_is_accepted(candidate):
    root, source = candidate
    rows = ci_records(source)
    for row in rows:
        if row["path"] in gate.MANUALLY_DISPATCHABLE_CI:
            row["event"] = "workflow_dispatch"
    gate.check_signing_materials(root, context("refs/heads/" + gate.BRANCH, source), source, rows)
    rows[0]["event"] = "workflow_dispatch"  # backend has no dispatch trigger
    with pytest.raises(ValueError):
        gate.check_signing_materials(root, context("refs/heads/" + gate.BRANCH, source), source, rows)


def test_draft_entry_still_refuses_release_prep_context(candidate):
    root, source = candidate
    with pytest.raises(ValueError, match="development-only"):
        draft.check_draft(root, context("refs/heads/" + gate.BRANCH, source))


def records(source, tmp_path, extra=False):
    payload = b"synthetic APK content, NOT AN APK"
    sha = hashlib.sha256(payload).hexdigest()
    archive = tmp_path / "fixture.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(gate.APK, payload)
        bundle.writestr(gate.APK + ".sha256", f"{sha}  {gate.APK}\n")
        if extra:
            bundle.writestr("../unsafe", b"unsafe")
    pin = dict(run_id=1, run_attempt=1, head_sha=source["commit"], built_tree=source["tree"],
               android_tree=source["android_tree"], artifact_id=2,
               archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
               archive_size=archive.stat().st_size, apk_sha256=sha, apk_size=len(payload))
    run = dict(id=1, run_attempt=1, head_sha=source["commit"], head_branch=gate.BRANCH,
               workflow_id=historical.WORKFLOW_ID, path=historical.WORKFLOW, event="workflow_dispatch",
               status="completed", conclusion="success", repository={"id": 3, "full_name": gate.REPO},
               head_repository={"id": 3, "full_name": gate.REPO})
    artifact = dict(id=2, name=gate.ARTIFACT, expired=False,
                    digest="sha256:"+pin["archive_sha256"], size_in_bytes=archive.stat().st_size,
                    workflow_run=dict(id=1, head_sha=source["commit"], head_branch=gate.BRANCH,
                                      repository_id=3, head_repository_id=3))
    seed = dict(version="0.45.0", apk_name=gate.APK, size=len(payload), sha256=sha)
    return pin, run, artifact, seed, archive


@pytest.fixture
def final(candidate, tmp_path, monkeypatch):
    root, source = candidate
    pin, run, artifact, seed, archive = records(source, tmp_path)
    put(root, gate.PIN, json.dumps(pin))
    put(root, gate.SEED, json.dumps(seed))
    put(root, gate.NOTE, "# v0.45.0\n<!-- scope: installer -->\n## 优化了什么\n- fixture\n")
    put(root, gate.README, "**0.45.0**\n- [0.45 更新说明](docs/releases/v0.45.0.md)\n")
    put(root, gate.NATIVE_GUIDE, "0.45.0 正式版安装包\n- 正式 0.45.0：`versionName` 为 `0.45.0`、`versionCode` 为 85。\n")
    put(root, gate.USER_GUIDE, "本手册面向 **0.45.0 正式版**\n`fenver-0.45.0.apk`\n")
    render_changelog(root)
    approved = commit(root)
    git(root, "tag", "v0.45.0")
    # Synthetic signature/SDK only. The real official code84 seed was
    # independently verified in test_exact_branch_signing_preflight.
    monkeypatch.setattr(gate, "verify_signature", lambda _: None)
    def verify_apk(tag, apk, manifest):
        assert tag == gate.TAG and apk.name == gate.APK and manifest == seed
        assert hashlib.sha256(apk.read_bytes()).hexdigest() == pin["apk_sha256"]
    monkeypatch.setattr(gate, "verify_release_apk", verify_apk)
    monkeypatch.setattr(gate, "sdk_verify", lambda apk: assert_file(apk))
    return root, source, approved, pin, run, artifact, seed, archive


def assert_file(apk):
    assert apk.is_file() and apk.name == gate.APK


def promote(final):
    root, source, approved, _, run, artifact, _, archive = final
    gate.check_promotion_materials(root, context("refs/tags/"+gate.TAG, approved, "push"),
                                   approved, ci_records(source), ci_records(approved, 20), run, artifact, archive)


def test_exact_promotion_materials_and_guide_only_android_change(final):
    root, source, approved, pin, *_ = final
    assert source["android_tree"] != approved["android_tree"]  # guide only
    promote(final)
    assert git(root, "status", "--porcelain") == ""
    assert identity(root) == approved


@pytest.mark.parametrize("part,key,value", [
    ("run", "event", "push"), ("run", "head_branch", historical.BRANCH),
    ("run", "head_sha", "a"*40), ("run", "run_attempt", 2), ("run", "workflow_id", 1),
    ("run", "conclusion", "failure"), ("artifact", "name", historical.ARTIFACT),
    ("artifact", "digest", "sha256:"+"f"*64), ("artifact", "size_in_bytes", 9),
    ("artifact", "expired", True), ("artifact", "id", True),
])
def test_metadata_mutations_rejected(final, part, key, value):
    root, source, approved, pin, run, artifact, seed, archive = final
    (run if part == "run" else artifact)[key] = value
    with pytest.raises(ValueError):
        promote(final)


@pytest.mark.parametrize("changed_path", ["backend/app/changed.py", "android-native/app/changed.kt",
                                          "docs/unreviewed.md"])
def test_final_source_cannot_change_android_or_backend_code(final, changed_path):
    root, source, approved, pin, run, artifact, seed, archive = final
    put(root, changed_path, "# changed\n")
    changed = commit(root)
    # The specific final tag still points to the previously approved commit.
    with pytest.raises(ValueError):
        gate.check_promotion_materials(root, context("refs/tags/"+gate.TAG, changed, "push"),
                                       changed, ci_records(source), ci_records(changed, 20), run, artifact, archive)
    # Independently test the allowlist rather than relying only on exact tag.
    with pytest.raises(ValueError, match="metadata-only"):
        gate.verify_candidate_source(root, pin)


def test_promotion_rejects_archive_changed_or_extra_members(final, tmp_path):
    root, source, approved, pin, run, artifact, seed, archive = final
    archive.write_bytes(archive.read_bytes() + b"x")
    with pytest.raises(ValueError):
        promote(final)
    bad_pin, _, _, bad_seed, bad_archive = records(source, tmp_path, extra=True)
    with pytest.raises(ValueError, match="archive entries"):
        gate.verify_archive(bad_archive, tmp_path / gate.APK, bad_pin, bad_seed)


def test_real_seed_is_not_code85_and_fake_signature_fails(candidate, tmp_path):
    root, source = candidate
    pin, _, _, seed, archive = records(source, tmp_path)
    old = json.loads((root / gate.SEED).read_text())
    with pytest.raises(ValueError, match="seed identity"):
        gate.require_seed_binding(pin, old)
    with pytest.raises(ValueError, match="signature"):
        gate.require_seed_binding(pin, seed)


def test_badging_wrong_identity_debug_or_signature():
    valid = "package: name='xyz.fenever.assistant.native' versionCode='85' versionName='0.45.0'"
    certs = ("Verified using v2 scheme (APK Signature Scheme v2): true\n"
             "Number of signers: 1\nSigner #1 certificate SHA-256 digest: " + historical.CERT)
    gate.verify_badging(valid, certs)
    for bad in (valid.replace("85","84"), valid.replace("0.45.0","0.44.0"),
                valid.replace("assistant.native","assistant.native.staging"), valid+"\napplication-debuggable",
                valid+" versionCode='85'"):
        with pytest.raises(ValueError):
            gate.verify_badging(bad, certs)
    for bad in (certs.replace("true","false"), certs.replace(historical.CERT,"0"*64),
                certs+"\nNumber of signers: 2"):
        with pytest.raises(ValueError):
            gate.verify_badging(valid, bad)


def test_promotion_requires_distinct_final_ci_records_and_exact_tag(final):
    root, source, approved, pin, run, artifact, seed, archive = final
    with pytest.raises(ValueError, match="distinct official runs"):
        gate.check_promotion_materials(root, context("refs/tags/"+gate.TAG, approved, "push"),
                                       approved, ci_records(source), ci_records(approved),
                                       run, artifact, archive)
    with pytest.raises(ValueError, match="incorrect 0.45"):
        gate.check_promotion_materials(root, context("refs/tags/v0.44.0", approved, "push"),
                                       approved, ci_records(source), ci_records(approved, 20),
                                       run, artifact, archive)


@pytest.mark.parametrize("argv", [
    ["--pre-sign"], ["--pre-tag"], ["--publish"], ["signing-materials", "--allow-unreachable"],
    ["promotion-materials", "--no-versionname-check"], ["signing-materials", "--s", "fake"],
])
def test_no_publish_or_waiver_entry_point(argv):
    with pytest.raises(SystemExit) as failure:
        gate.main(argv)
    assert failure.value.code != 0


def test_duplicate_json_evidence_rejected(tmp_path):
    path = put(tmp_path, "duplicate.json", '{"commit": "a", "commit": "b"}')
    with pytest.raises(ValueError, match="duplicate JSON key"):
        gate.external_json(path)


def test_candidate_rejects_tracked_seed_symlink_even_when_bytes_match(candidate, tmp_path):
    root, source = candidate
    path = root / gate.SEED
    other = tmp_path / "synthetic-public-seed.json"
    other.write_bytes(path.read_bytes())
    path.unlink()
    path.symlink_to(other)
    changed = commit(root)
    with pytest.raises(ValueError, match="tracked regular blob"):
        gate.check_signing_materials(root, context("refs/heads/" + gate.BRANCH, changed),
                                     changed, ci_records(changed))


def test_candidate_rejects_ignored_extra_note_without_reading(candidate, monkeypatch):
    root, source = candidate
    put(root, ".gitignore", "docs/releases/v0.46.0.md\n")
    changed = commit(root)
    put(root, "docs/releases/v0.46.0.md", "synthetic ignored note")
    assert git(root, "status", "--porcelain") == ""
    monkeypatch.setattr(draft, "check_draft_materials", lambda *_: pytest.fail("read uncommitted note"))
    with pytest.raises(ValueError, match="release notes do not match committed"):
        gate.check_signing_materials(root, context("refs/heads/" + gate.BRANCH, changed),
                                     changed, ci_records(changed))


def test_final_public_guide_symlink_rejected_before_reading(final, tmp_path):
    root, source, approved, pin, run, artifact, seed, archive = final
    path = root / gate.USER_GUIDE
    outside = tmp_path / "synthetic-guide.md"
    outside.write_bytes(path.read_bytes())
    path.unlink()
    path.symlink_to(outside)
    commit(root)
    with pytest.raises(ValueError, match="tracked regular blob"):
        gate.verify_public_inputs(root)
