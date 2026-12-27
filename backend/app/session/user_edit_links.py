"""Conservative dependency fence for single-pair edit.

Task followup admission and plan confirmation both acquire their authoritative
lock before reading SessionStore. Hold those same locks, in a fixed order,
around edit preview/claim/settlement. Never perform a model call under them.
Uncertain/linked sessions are ineligible rather than dropping references.
"""
from contextlib import contextmanager
import json
import os
from .regeneration import RegenerationConflict


@contextmanager
def user_edit_dependency_guard(owner, sid):
    try:
        from app.agents import task_store
        from app.core import scheduled_actions
        service = scheduled_actions.service()
    except (ImportError, OSError, ValueError):
        raise RegenerationConflict from None
    with task_store._lock, service.lock:
        if task_store.edit_dependency_restore_uncertain:
            raise RegenerationConflict
        # Refuse ambiguous persisted task inventory as well as its live
        # projection. A corrupt backup remains an explicit restriction.
        path = task_store._default_path()
        try:
            if os.path.exists(path + ".corrupt"):
                raise RegenerationConflict
            if os.stat(path).st_size > 8 * 1024 * 1024:
                raise RegenerationConflict
            with open(path, encoding="utf-8") as stream:
                saved = json.load(stream)
            tasks = saved.get("tasks")
            if (not isinstance(tasks, dict) or set(tasks) != set(task_store.task_store)
                    or any(not isinstance(row, dict) for row in tasks.values())):
                raise RegenerationConflict
            for key, row in tasks.items():
                live = task_store.task_store[key]
                if (row.get("user_id") != live.user_id
                        or row.get("steering_session_id") != live.steering_session_id
                        or bool(row.get("steering_invalid")) != live.steering_invalid
                        or row.get("followups", []) != live.followups):
                    raise RegenerationConflict
        except FileNotFoundError:
            if task_store.task_store:
                raise RegenerationConflict from None
        except (OSError, ValueError, AttributeError):
            raise RegenerationConflict from None
        for task in task_store.tasks_of(owner):
            if task.steering_invalid or task.steering_session_id == sid:
                raise RegenerationConflict
        for table in ("proposals", "automations"):
            rows = service.data.get(table)
            if not isinstance(rows, dict) or any(not isinstance(row, dict) for row in rows.values()):
                raise RegenerationConflict
            if any(row.get("owner") == owner and row.get("session_id") == sid for row in rows.values()):
                raise RegenerationConflict
        yield
