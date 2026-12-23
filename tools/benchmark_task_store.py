"""Measure current JSON task-store checkpoint cost with synthetic records only.

Run from any directory: python tools/benchmark_task_store.py
No application server, provider, production data or configuration is opened.
Temporary files (including all fixtures) are created under TemporaryDirectory.
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import statistics
import sys
import tempfile
import time


def timed(call):
    start = time.perf_counter_ns()
    result = call()
    return result, (time.perf_counter_ns() - start) / 1_000_000


def summary(samples):
    ordered = sorted(samples)
    return {
        "median_ms": round(statistics.median(ordered), 3),
        "p95_ms": round(ordered[math.ceil(len(ordered) * .95) - 1], 3),
        "max_ms": round(ordered[-1], 3),
    }


def benchmark(store, directory: Path, count: int, samples: int):
    path = directory / f"tasks-{count}.json"
    os.environ["TASKS_DB_PATH"] = str(path)
    fixtures = {}
    for i in range(count):
        task = store.Task(
            goal=f"合成目标 {i}",
            subtasks=["步骤一", "步骤二", "步骤三"],
            user_id=f"synthetic-user-{i % 10}",
            provider_id="synthetic-provider",
        )
        task.task_id = f"synthetic-task-{i}"
        task.set_status(store.TaskStatus.RUNNING, persist=False)
        if i:
            task.set_status(store.TaskStatus.COMPLETED, persist=False,
                            current_subtask=3, results=["甲" * 128, "乙" * 128, "丙" * 128],
                            final_answer="合成结果" * 64)
        fixtures[task.task_id] = task.to_dict()
    store.write_json_atomic(str(path), {"tasks": fixtures})
    restored, restore_ms = timed(store.restore)
    if restored != count:
        raise RuntimeError(f"Expected {count} records, restored {restored}")
    task = store.get_task("synthetic-task-0")
    # One untimed warm-up; the checkpoint uses the real public write path.
    store.checkpoint(task, results=["warmup"], current_subtask=1)
    write_times, read_times = [], []
    for i in range(samples):
        result = ["合成步骤" * 64 + str(i)]
        _, elapsed = timed(lambda: store.checkpoint(task, results=result, current_subtask=1))
        write_times.append(elapsed)
        owned, elapsed = timed(lambda: store.tasks_of("synthetic-user-0"))
        if len(owned) != (count + 9) // 10:
            raise RuntimeError("Owner-scoped task list returned an unexpected count")
        read_times.append(elapsed)
    file_size = path.stat().st_size
    if store.restore() != count:
        raise RuntimeError("Post-checkpoint restoration lost records")
    recovered = store.get_task(task.task_id)
    if recovered.current_subtask != 1 or recovered.results != result:
        raise RuntimeError("Post-checkpoint restoration lost the final step")
    return {
        "records": count,
        "synthetic_owners": min(10, count),
        "samples": samples,
        "bytes": file_size,
        "restore_ms": round(restore_ms, 3),
        "checkpoint": summary(write_times),
        "owner_scan": summary(read_times),
        "verified_restore_and_checkpoint": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--counts", nargs="+", type=int, default=[1000, 10000])
    parser.add_argument("--samples", type=int, default=20)
    args = parser.parse_args()
    if not 1 <= args.samples <= 100 or any(not 1 <= n <= 20000 for n in args.counts):
        parser.error("Choose counts 1–20000 and samples 1–100.")
    backend = Path(__file__).resolve().parents[1] / "backend"
    # Assign both paths before importing anything from the project; never use
    # inherited paths, even if this is invoked on a production checkout.
    with tempfile.TemporaryDirectory(prefix="fenver-benchmark-") as temp:
        directory = Path(temp).resolve()
        os.environ["DATA_ROOT"] = str(directory)
        os.environ["TASKS_DB_PATH"] = str(directory / "tasks.json")
        os.environ["SESSION_DB_PATH"] = str(directory / "sessions.json")
        sys.path.insert(0, str(backend))
        from app.agents import task_store
        rows = [benchmark(task_store, directory, count, args.samples) for count in args.counts]
    print(json.dumps({"scope": "synthetic single-process JSON store", "results": rows}, indent=2))


if __name__ == "__main__":
    main()
