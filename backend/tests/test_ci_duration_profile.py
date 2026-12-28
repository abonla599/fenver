"""The backend CI reports real test durations without a second/filtered run."""

import re
import shlex
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_backend_ci_reports_slowest_phases_from_the_unfiltered_run():
    workflow = yaml.safe_load(
        (REPO_ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
    )
    steps = workflow["jobs"]["test"]["steps"]
    # Parse executable lines rather than prose or filename mentions.
    commands = []
    for step in steps:
        for line in step.get("run", "").splitlines():
            if re.match(r"^\s*python\s+-m\s+pytest(?:\s|$)", line):
                commands.append(shlex.split(line))

    # Profile the existing full suite with built-in pytest reporting. No
    # additional invocation, selection/filter, or changed output/exit path.
    assert commands == [[
        "python", "-m", "pytest", "backend/tests/", "-q", "--tb=short",
        "--durations=25", "--durations-min=0.5",
        "2>&1", "|", "tee", "$RUNNER_TEMP/pytest.log",
    ]]
