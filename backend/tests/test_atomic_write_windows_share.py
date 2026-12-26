"""Windows sharing violations must not turn short-lived readers into lost writes."""
import json
import os
import threading
import time

import pytest
from app.core.atomic_write import write_json_atomic


@pytest.mark.skipif(os.name != "nt", reason="Windows file-sharing semantics")
def test_transient_reader_release_allows_atomic_replacement(tmp_path):
    path = tmp_path / "synthetic.json"
    write_json_atomic(str(path), {"seq": 0})
    held = threading.Event()
    release = threading.Event()

    def reader():
        with path.open("rb") as stream:
            assert json.load(stream) == {"seq": 0}
            held.set()
            release.wait(2)

    thread = threading.Thread(target=reader)
    thread.start()
    try:
        assert held.wait(1)
        timer = threading.Timer(0.14, release.set)
        timer.start()
        try:
            write_json_atomic(str(path), {"seq": 1})
        finally:
            release.set()
            timer.join(2)
    finally:
        release.set()
        thread.join(2)
    assert not thread.is_alive()
    assert json.loads(path.read_bytes()) == {"seq": 1}
    assert not list(tmp_path.glob(".w-*.tmp"))


@pytest.mark.skipif(os.name != "nt", reason="Windows file-sharing semantics")
def test_persistent_reader_fails_closed_without_partial_temp(tmp_path):
    path = tmp_path / "synthetic.json"
    write_json_atomic(str(path), {"seq": 0})
    started = time.monotonic()
    with path.open("rb"):
        with pytest.raises(PermissionError):
            write_json_atomic(str(path), {"seq": 2})
    assert time.monotonic() - started < 2.0
    assert json.loads(path.read_bytes()) == {"seq": 0}
    assert not list(tmp_path.glob(".w-*.tmp"))


def test_no_lock_keeps_normal_exact_write(tmp_path):
    path = tmp_path / "synthetic.json"
    write_json_atomic(str(path), {"seq": 3})
    assert json.loads(path.read_bytes()) == {"seq": 3}
