"""The maintenance benchmark is runnable without touching inherited data paths."""
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "benchmark_task_store.py"


def test_benchmark_uses_only_its_own_synthetic_files(tmp_path):
    inherited = tmp_path / "inherited"
    inherited.mkdir()
    task_file = inherited / "tasks.json"
    session_file = inherited / "sessions.json"
    for path in (task_file, session_file):
        path.write_text("must remain unchanged", encoding="utf-8")
    env = dict(os.environ, DATA_ROOT=str(inherited), TASKS_DB_PATH=str(task_file),
               SESSION_DB_PATH=str(session_file))
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--counts", "13", "21", "--samples", "2"],
        env=env, cwd=tmp_path, capture_output=True, text=True, check=True, timeout=30,
    )
    report = json.loads(result.stdout)
    assert [r["records"] for r in report["results"]] == [13, 21]
    for row in report["results"]:
        assert row["verified_restore_and_checkpoint"] is True
        assert row["bytes"] > 0
        assert row["samples"] == 2
        assert row["checkpoint"]["median_ms"] >= 0
    assert task_file.read_text(encoding="utf-8") == "must remain unchanged"
    assert session_file.read_text(encoding="utf-8") == "must remain unchanged"
    assert set(inherited.iterdir()) == {task_file, session_file}
