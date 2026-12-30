"""Bounded, best-effort persistence for the completed-task outbox scan cursor.

This is scheduling metadata only. It neither claims a task nor changes its
durable result, session, receipt, owner, approval or execution state.
Older builds ignore this separate file; missing or corrupt metadata safely
falls back to the existing cyclic scan. Caller holds the existing task lock
and exclusive application data-root ownership.
"""
import json
import os
import re
from pathlib import Path

from app.core.atomic_write import write_json_atomic


def _valid(value):
    # Task IDs are generated UUIDs today. Allow bounded legacy ASCII IDs,
    # only as a sort position -- never as a path or authority.
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9._-]{1,128}", value) is not None


class DeliveryCursor:
    def __init__(self, task_store_path):
        if not task_store_path:
            raise ValueError("explicit task store path required")
        self._file = Path(os.path.abspath(task_store_path) + ".publication-cursor.json")
        self.persisted = None
        self._reported_failure = False

    def load(self):
        self.persisted = None
        try:
            if self._file.is_symlink() or not self._file.is_file():
                return None
            with self._file.open("rb") as src:
                raw = src.read(513)
            if len(raw) > 512:
                return None
            value = json.loads(raw)
            if (isinstance(value,dict) and set(value) == {"version","after"}
                    and type(value["version"]) is int and value["version"] == 1
                    and _valid(value["after"])):
                self.persisted = value["after"]
        except (OSError, ValueError, RecursionError):
            # Nothing in this file is a receipt. Do not delete/rename corrupt
            # metadata or prevent normal task and conversation recovery.
            pass
        return self.persisted

    def advance(self, after):
        if not _valid(after):
            return False
        if after == self.persisted:
            return True
        try:
            write_json_atomic(str(self._file), {"version":1,"after":after})
        except OSError:
            # The in-memory scan continues despite a separate scheduling
            # metadata write failure; no task/result can be lost by this.
            if not self._reported_failure:
                print("[TaskPool] 结果扫描位置暂未保存，当前进程仍会轮转")
                self._reported_failure = True
            return False
        self.persisted = after
        self._reported_failure = False
        return True
