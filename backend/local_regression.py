"""Suggest local pytest commands from the repository root. Never execute tests."""

import argparse
import os
import re
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]

# Exact repository-relative paths only. No directory or substring matching.
GROUPS = {
    "schedule-page": (
        "backend/app/web/static/schedule-page.js",
        "backend/tests/test_schedule_ui_contract.py",
        "backend/tests/test_web_scheduled_card_reconcile.py",
        "backend/tests/test_web_scheduled_chat_cards.py",
    ),
    "memory-ranking": (
        "backend/app/memory/ranking.py",
        "backend/tests/test_memory_ranking.py",
        "backend/tests/test_memory_log_minimization.py",
    ),
    "memory-signals": (
        "backend/app/memory/signals.py",
        "backend/tests/test_memory_signals.py",
    ),
    "task-router": (
        "backend/app/task_router.py",
        "backend/tests/test_task_router.py",
    ),
    "answer-replacement": (
        "backend/app/session/answer_replacement.py",
        "backend/app/session/answer_replacement_http.py",
        "backend/tests/test_answer_replacement.py",
        "backend/tests/test_answer_replacement_capability.py",
        "backend/tests/test_answer_replacement_http.py",
    ),
}
FULL = "python -m pytest backend/tests/ -q --tb=short --durations=25 --durations-min=0.5"


def git(*args):
    # Partial clones must also fail locally if an object is missing.
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="",
               GIT_NO_REPLACE_OBJECTS="1", GIT_OPTIONAL_LOCKS="0")
    return subprocess.check_output(["git", *args], cwd=ROOT, env=env)


def changed_paths(base):
    if git("rev-parse", "--show-prefix") != b"\n":
        raise ValueError("Script outside repository root")
    # Preserve both sides of renames and whitespace in filenames.
    data = git("status", "--porcelain=v1", "-z", "--no-renames",
               "--untracked-files=all", "--ignore-submodules=none")
    paths = {os.fsdecode(entry[3:]) for entry in data.split(b"\0") if entry}
    if base is not None:
        if (not re.fullmatch(r"[0-9a-fA-F]{40}", base)
                or git("cat-file", "-t", base).strip() != b"commit"):
            raise ValueError("Expected a full local commit SHA")
        diff = git("diff", "--name-only", "-z", "--no-renames", "--no-ext-diff",
                   "--ignore-submodules=none", base, "HEAD", "--")
        paths.update(os.fsdecode(p) for p in diff.split(b"\0") if p)
    return paths


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--base", help="include committed changes since a local 40-digit commit SHA")
    source.add_argument("--module", help="manual choice: " + ", ".join(GROUPS))
    source.add_argument("--paths", nargs="+", help="manual repository-relative paths")
    args = parser.parse_args(argv)
    print("Advice only. No tests run. Full QA, CI and release gates still apply.")
    print(f"Run commands from repository root: {ROOT}")
    try:
        if args.module is not None:
            print("Manual module only. Working tree unchecked.")
            names = {args.module} if args.module in GROUPS else set()
        else:
            if args.paths is None:
                print("Git working tree vs HEAD.")
                if args.base is not None:
                    print(f"Including committed diff {args.base!r} to HEAD.")
                paths = changed_paths(args.base)
                if not paths:
                    print("No local changes detected in selected scope. No targeted suggestion.")
                    return 0
            else:
                print("Manual paths only. Working tree unchecked.")
                paths = args.paths
            names = {name for name, files in GROUPS.items() if set(paths) <= set(files)}
        if len(names) != 1:
            raise ValueError("Unknown module/path or cross-module changes")
        name = names.pop()
        tests = [p for p in GROUPS[name] if p.startswith("backend/tests/")]
        if not tests or not all((ROOT / p).is_file() for p in tests):
            raise ValueError("Missing mapped tests")
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        print(f"{error}. Recommend full QA including backend suite:")
        print(FULL)
        return 2
    print(f"Partial local feedback only ({name}):")
    print("python -m pytest", *tests, "-q --tb=short")
    return 0


if __name__ == "__main__":
    sys.exit(main())
