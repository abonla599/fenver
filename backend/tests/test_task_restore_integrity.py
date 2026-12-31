"""Synthetic task-store recovery checks; never use a live data root."""
import json

import pytest

from app.agents import task_store as ts


@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / 'tasks.json'
    monkeypatch.setenv('TASKS_DB_PATH', str(path))
    ts.restore(str(path))
    yield path
    ts.restore(str(tmp_path / 'empty.json'))


@pytest.mark.parametrize('malformed', [[], ['old'], None, 12, {'tasks': []}, {'tasks': 'old'}])
def test_invalid_snapshot_is_not_a_successful_empty_restore(store, malformed):
    original = json.dumps(malformed)
    store.write_text(original, encoding='utf-8')
    assert ts.restore(str(store)) == 0
    assert ts.edit_dependency_restore_uncertain
    assert store.with_suffix('.json.corrupt').read_text(encoding='utf-8') == original


def test_partial_restore_never_discards_unreadable_task_on_later_write(store):
    good = ts.Task('good', user_id='u-1').to_dict()
    bad = {'goal': 'older task', 'status': 'unknown_future_status', 'user_id': 'u-2'}
    store.write_text(json.dumps({'tasks': {'good': good, 'old': bad}}), encoding='utf-8')
    assert ts.restore(str(store)) == 1
    assert ts.get_task('old') is None
    assert ts.edit_dependency_restore_uncertain
    assert ts.get_task('good').interrupted_by_restart
    task = ts.Task('new task', user_id='u-1')
    ts.task_store[task.task_id] = task
    assert json.loads(store.read_text(encoding='utf-8'))['tasks']['old'] == bad
    assert ts.restore(str(store)) == 2
    assert ts.edit_dependency_restore_uncertain
    assert ts.get_task('old') is None


def test_second_corrupt_snapshot_does_not_overwrite_first_backup(store):
    store.write_text('first incomplete', encoding='utf-8')
    assert ts.restore(str(store)) == 0
    store.write_text('second incomplete', encoding='utf-8')
    assert ts.restore(str(store)) == 0
    copies = list(store.parent.glob('tasks.json.corrupt*'))
    assert {p.read_text(encoding='utf-8') for p in copies} == {'first incomplete', 'second incomplete'}


def test_failed_backup_prevents_overwriting_original_snapshot(store, monkeypatch):
    original = 'incomplete snapshot'
    store.write_text(original, encoding='utf-8')

    def unavailable(*args):
        raise OSError('synthetic disk unavailable')

    with monkeypatch.context() as patch:
        patch.setattr(ts.os, 'replace', unavailable)
        assert ts.restore(str(store)) == 0
    new_task = ts.Task('new', user_id='u-1')
    with pytest.raises(OSError):
        ts.task_store[new_task.task_id] = new_task
    assert ts.get_task(new_task.task_id) is None
    assert store.read_text(encoding='utf-8') == original


def test_skipped_legacy_row_keeps_original_fields(store):
    bad = {'goal': 'legacy', 'status': 'unknown_future_status'}
    store.write_text(json.dumps({'tasks': {'old': bad}}), encoding='utf-8')
    assert ts.restore(str(store)) == 0
    new_task = ts.Task('new', user_id='u-1')
    ts.task_store[new_task.task_id] = new_task
    assert json.loads(store.read_text(encoding='utf-8'))['tasks']['old'] == bad
