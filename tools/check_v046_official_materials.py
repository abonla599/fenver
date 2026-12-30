"""Read-only authoritative code86 evidence refresh; never a publication controller.

Run from an independently reviewed tool checkout, with an independent clean
final metadata checkout and a previously verified signed candidate archive.
No production deployment or rollback/upgrade evidence is accepted via flags.
The existing v0.46.0 tag refusal stays enabled until a separate reviewed lane
can validate those facts and the protected environment. A zero exit from this
script means official materials matched at observation time, not release approval.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

import preflight_v046_promotion as gate
from promote_v044_candidate import download_bounded, require, unique_object


# Use only fixed official destinations, method GET and bounded metadata;
# artifact bytes are fetched independently from the official Actions endpoint.
# No generic path or caller-controlled network destination is exposed.
FINAL_PATH = "git/ref/heads/" + gate.FINAL_BRANCH
API_PATH = re.compile(r"actions/(?:runs/[1-9][0-9]{0,18}(?:/attempts/[1-9][0-9]{0,18}/jobs\?per_page=100)?|artifacts/[1-9][0-9]{0,18})")


def api(path):
    require(path in {gate.lane.BRANCH_PATH, FINAL_PATH, gate.lane.TAG_MATCH_PATH}
            or API_PATH.fullmatch(path) is not None
            or re.fullmatch(r"releases\?per_page=50&page=(?:[1-9]|[1-9][0-9]|100)", path) is not None,
            "unexpected official read path")
    args = ["gh", "api", "--hostname", "github.com", "--method", "GET",
            f"repos/{gate.old.REPO}/{path}"]
    # Bound reads regardless of response contents and never print CLI stderr.
    with tempfile.TemporaryDirectory(prefix="fenver-v046-metadata-") as folder:
        out = Path(folder) / "response"
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
            try:
                with out.open("xb") as dst:
                    total = 0
                    # communicate() would read an unbounded response. A
                    # separate trusted existing subprocess helper is needed for
                    # streaming-with-timeout; use the same bounded pipe design.
                    import threading
                    errors = []
                    def copy():
                        nonlocal total
                        try:
                            while chunk := proc.stdout.read(32768):
                                total += len(chunk)
                                require(total <= 2 * 1024 * 1024, "oversized official metadata")
                                dst.write(chunk)
                        except Exception as exc:
                            errors.append(exc)
                            proc.kill()
                    worker = threading.Thread(target=copy, daemon=True)
                    worker.start()
                    try:
                        status = proc.wait(timeout=60)
                    finally:
                        if proc.poll() is None:
                            proc.kill()
                            proc.wait()
                        worker.join(timeout=5)
                    require(not worker.is_alive() and not errors and status == 0 and total > 0,
                            "official metadata read failed")
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        return json.loads(out.read_bytes(), object_pairs_hook=unique_object)


def select(selection, keys):
    require(isinstance(selection, dict) and set(selection) == set(keys), "incomplete selected CI")
    for value in selection.values():
        require(isinstance(value, list) and len(value) == 2, "run ID and attempt required")
        for number in value:
            gate.positive_id(number)
    require(len({value[0] for value in selection.values()}) == len(keys), "duplicate CI selections")


def observe_run(run_id, attempt):
    gate.positive_id(run_id); gate.positive_id(attempt)
    path = f"actions/runs/{run_id}"
    row = api(path)
    require(isinstance(row, dict) and gate.positive_id(row.get("id")) == run_id
            and gate.positive_id(row.get("run_attempt")) == attempt, "official run or attempt differs")
    require(gate.old.verify_repo_record(row) == gate.lane.OFFICIAL_REPO_ID, "wrong official repository")
    jobs = api(f"{path}/attempts/{attempt}/jobs?per_page=100")
    require(api(path) == row, "run changed during observation")
    return {"run": row, "jobs": jobs}


def current_ref(source):
    for path, name, expected in ((gate.lane.BRANCH_PATH, gate.lane.BRANCH, gate.CANDIDATE),
                                 (FINAL_PATH, gate.FINAL_BRANCH, source)):
        branch = api(path)
        require(isinstance(branch, dict) and branch.get("ref") == "refs/heads/" + name
                and isinstance(branch.get("object"), dict) and branch["object"].get("sha") == expected["commit"]
                and branch["object"].get("type") == "commit", "official candidate or final branch moved")
    tags = api(gate.lane.TAG_MATCH_PATH)
    require(isinstance(tags, list) and all(isinstance(row, dict) and isinstance(row.get("ref"), str)
            and row["ref"].startswith("refs/tags/" + gate.TAG) for row in tags)
            and not any(row["ref"] == "refs/tags/" + gate.TAG for row in tags), "official tag exists or invalid lookup")


def no_existing_release():
    # Drafts or prereleases can exist without a matching tag ref. Reject any
    # matching release instead of silently replacing existing publication state.
    for page in range(1, 101):
        rows = api(f"releases?per_page=50&page={page}")
        require(isinstance(rows, list) and len(rows) <= 50, "invalid release list")
        for row in rows:
            require(isinstance(row, dict) and isinstance(row.get("tag_name"), str), "invalid release row")
            require(row["tag_name"].casefold() != gate.TAG.casefold(), "existing release or draft")
        if len(rows) < 50:
            return
    raise ValueError("incomplete official release list")


def observation(selection, pin):
    candidate = [observe_run(*selection["candidate_ci"][path]) for path in sorted(gate.CANDIDATE_CI)]
    final = [observe_run(*selection["final_ci"][path]) for path in sorted(gate.FINAL_CI)]
    verify = observe_run(selection["verify_run"], 1)
    sign = observe_run(pin["run_id"], 1)
    artifact = api(f"actions/artifacts/{pin['artifact_id']}")
    # Validate intended path vs actual path, not merely set equality.
    for key, records in (("candidate_ci", candidate), ("final_ci", final)):
        for record in records:
            row = record["run"]
            require(selection[key].get(row["path"]) == [row["id"], row["run_attempt"]],
                    "selected CI path differs from authoritative record")
    return candidate, final, verify, sign, artifact


def check_archive(path, pin):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_size == pin["archive_size"], "prior archive size/type differs")
    with path.open("rb") as file:
        require(hashlib.file_digest(file, "sha256").hexdigest() == pin["archive_sha256"], "prior archive hash differs")


def check(root, selection, prior_archive, *, integrated=False):
    require(isinstance(selection, dict) and set(selection) == {"source", "candidate_ci", "final_ci", "verify_run"},
            "unexpected independent selection fields")
    select(selection["candidate_ci"], gate.CANDIDATE_CI)
    select(selection["final_ci"], gate.FINAL_CI)
    gate.positive_id(selection["verify_run"])
    source = selection["source"]
    pin, manifest = gate.check_final_source(root, source, integrated=integrated)
    # Verify the previously captured archive locally before reading remote
    # copies. This re-runs signature checks, not a self-asserted receipt flag.
    check_archive(prior_archive, pin)
    current_ref(source)
    no_existing_release()
    with tempfile.TemporaryDirectory(prefix="fenver-v046-authoritative-") as folder:
        place = Path(folder)
        gate.verify_archive(prior_archive, place / gate.APK, pin, manifest)
        initial = observation(selection, pin)
        cid = gate.verify_ci_snapshot(gate.CANDIDATE, initial[0], gate.CANDIDATE_CI)
        fid = gate.verify_ci_snapshot(source, initial[1], gate.FINAL_CI)
        sid = gate.verify_signing_snapshot(pin, *initial[2:])
        require(cid.isdisjoint(fid) and sid.isdisjoint(cid | fid), "reused run")
        archive = place / "official.zip"
        download_bounded(["gh", "api", "--hostname", "github.com", "--method", "GET",
                          "-H", "Accept: application/octet-stream",
                          f"repos/{gate.old.REPO}/actions/artifacts/{pin['artifact_id']}/zip"],
                          archive, pin["archive_size"], root=root)
        gate.check_materials(root, source, *initial, archive, integrated=integrated)
        require(initial == observation(selection, pin), "official observations changed during check")
        current_ref(source)
        no_existing_release()
        check_archive(prior_archive, pin)
        gate.old.verify_checkout(root, source)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--prior-archive", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        check(args.root, gate.old.external_json(args.selection), args.prior_archive)
    except Exception as exc:
        print("V046-OFFICIAL-MATERIALS=REFUSED: " + type(exc).__name__, file=sys.stderr)
        return 1
    print("V046-OFFICIAL-MATERIALS=CHECKED_ONLY; publication gate remains CLOSED; "
          "production, rollback and upgrade acceptance not established")
    return 0


if __name__ == "__main__":
    sys.exit(main())
