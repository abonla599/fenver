"""Isolated upload index durability; no actual user files or production fixtures."""
import json
from pathlib import Path

import pytest

from app.core.uploads import UploadStore, UploadError


def test_failed_quarantine_never_starts_with_empty_catalogue(tmp_path, monkeypatch):
    from app.core import uploads
    original = tmp_path / "index.json"
    original.write_bytes(b'{"unfinished":')
    def fail(*args, **kwargs):
        raise OSError("synthetic backup failure")
    monkeypatch.setattr(uploads.os, "replace", fail)
    with pytest.raises(OSError):
        UploadStore(str(tmp_path))
    assert original.read_bytes() == b'{"unfinished":'
    assert list(tmp_path.iterdir()) == [original]


def test_repeat_quarantine_keeps_all_earlier_backups(tmp_path):
    original = tmp_path / "index.json"
    original.write_bytes(b'{"first":')
    UploadStore(str(tmp_path))
    first = tmp_path / "index.json.corrupt"
    assert first.read_bytes() == b'{"first":'
    original.write_bytes(b'{"second":')
    store = UploadStore(str(tmp_path))
    assert first.read_bytes() == b'{"first":'
    assert sorted(p.read_bytes() for p in tmp_path.glob("index.json.corrupt*")) == [
        b'{"first":', b'{"second":']
    assert store.save("new.txt", b"new", owner="a")["preview"] == "new"


def test_failed_save_rolls_back_index_and_new_file(tmp_path, monkeypatch):
    store = UploadStore(str(tmp_path))
    old = store.save("old.txt", b"old", owner="a")
    before = (tmp_path / "index.json").read_bytes()
    files = set(tmp_path.iterdir())
    def fail():
        raise OSError("synthetic index write failure")
    with monkeypatch.context() as m:
        m.setattr(store, "_flush", fail)
        with pytest.raises(OSError):
            store.save("new.txt", b"new", owner="a")
    assert set(tmp_path.iterdir()) == files
    assert (tmp_path / "index.json").read_bytes() == before
    assert set(store._index) == {old["id"]}
    assert store.read_text(old["id"], owner="a") == "old"
    fresh = store.save("next.txt", b"next", owner="a")
    assert set(json.loads((tmp_path / "index.json").read_text())) == {old["id"], fresh["id"]}


def test_failed_delete_index_write_preserves_file_and_record(tmp_path, monkeypatch):
    store = UploadStore(str(tmp_path))
    rec = store.save("old.txt", b"old", owner="a")
    before = (tmp_path / "index.json").read_bytes()
    record_path = Path(store.get(rec["id"], owner="a")["path"])
    def fail():
        raise OSError("synthetic index write failure")
    with monkeypatch.context() as m:
        m.setattr(store, "_flush", fail)
        with pytest.raises(OSError):
            store.delete(rec["id"], owner="a")
    assert (tmp_path / "index.json").read_bytes() == before
    assert record_path.read_bytes() == b"old"
    assert store.read_text(rec["id"], owner="a") == "old"
    assert not store.delete(rec["id"], owner="other")
    assert store.delete(rec["id"], owner="a")
    assert not record_path.exists()


def test_collision_never_overwrites_previous_blob(tmp_path, monkeypatch):
    from app.core import uploads
    store = UploadStore(str(tmp_path))
    old = store.save("old.txt", b"old", owner="a")
    before = (tmp_path / "index.json").read_bytes()
    class ExistingId:
        hex = old["id"] + "0" * 16
    monkeypatch.setattr(uploads.uuid, "uuid4", lambda: ExistingId())
    with pytest.raises((OSError, UploadError)):
        store.save("collision.txt", b"new", owner="a")
    assert store.read_text(old["id"], owner="a") == "old"
    assert (tmp_path / "index.json").read_bytes() == before


def test_unlink_failure_keeps_attachment_and_reports_failure(tmp_path, monkeypatch):
    from app.core import uploads
    store = UploadStore(str(tmp_path))
    rec = store.save("old.txt", b"old", owner="a")
    before = (tmp_path / "index.json").read_bytes()
    path = store.get(rec["id"], owner="a")["path"]
    remove = uploads.os.remove
    def fail(target, *args, **kwargs):
        if str(target) == path:
            raise PermissionError("synthetic unlink failure")
        return remove(target, *args, **kwargs)
    with monkeypatch.context() as m:
        m.setattr(uploads.os, "remove", fail)
        with pytest.raises(PermissionError):
            store.delete(rec["id"], owner="a")
    assert (tmp_path / "index.json").read_bytes() == before
    assert store.read_text(rec["id"], owner="a") == "old"
    assert store.delete(rec["id"], owner="a")


def test_blob_sync_failure_does_not_publish_or_leave_partial_file(tmp_path, monkeypatch):
    from app.core import uploads
    store = UploadStore(str(tmp_path))
    def fail(_fd):
        raise OSError("synthetic file sync failure")
    with monkeypatch.context() as m:
        m.setattr(uploads.os, "fsync", fail)
        with pytest.raises(OSError):
            store.save("note.txt", b"content", owner="a")
    assert store._index == {}
    assert list(tmp_path.iterdir()) == []
    assert store.save("note.txt", b"content", owner="a")["preview"] == "content"
