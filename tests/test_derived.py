"""What is kept from a file (intake/derived.py): computed once, read back the same, and read again when the file
changes."""
import threading
import time

import pytest

from projectmodel.intake import derived


@pytest.fixture(autouse=True)
def _fresh_process():
    """Each test starts as a new process would: nothing held in memory (the tests share file contents)."""
    derived.clear_memory()
    yield
    derived.clear_memory()


def test_computed_once_and_read_back_from_disk(tmp_path, monkeypatch):
    monkeypatch.setenv("PM_DERIVED_DIR", str(tmp_path / "kept"))
    f = tmp_path / "a.pdf"
    f.write_bytes(b"one")
    calls = []

    def compute():
        calls.append(1)
        return {"n": 2, "rows": [("a", 1.5), ("b", 2.25)]}

    first = derived.cached("t", f, (0,), compute)
    assert first == {"n": 2, "rows": [["a", 1.5], ["b", 2.25]]}  # as JSON gives it back, the first time too
    assert derived.cached("t", f, (0,), compute) == first and len(calls) == 1
    derived.clear_memory()  # a restart: the copy on disk answers
    assert derived.cached("t", f, (0,), compute) == first and len(calls) == 1
    assert list((tmp_path / "kept" / "t").glob("*.json.gz"))


def test_new_content_page_or_version_is_computed_again(tmp_path, monkeypatch):
    monkeypatch.setenv("PM_DERIVED_DIR", str(tmp_path / "kept"))
    f = tmp_path / "a.pdf"
    f.write_bytes(b"one")
    n = []
    compute = lambda: n.append(1) or [len(n)]  # noqa: E731
    assert derived.cached("t", f, (0,), compute) == [1]
    assert derived.cached("t", f, (1,), compute) == [2]
    assert derived.cached("t", f, (0,), compute, version=2) == [3]
    f.write_bytes(b"two!")
    assert derived.cached("t", f, (0,), compute) == [4]
    f.write_bytes(b"one")  # the same bytes again, under any name: the first copy answers
    g = tmp_path / "b.pdf"
    g.write_bytes(b"one")
    assert derived.cached("t", g, (0,), compute) == [1]


def test_two_requests_at_once_compute_once(tmp_path, monkeypatch):
    monkeypatch.setenv("PM_DERIVED_DIR", str(tmp_path / "kept"))
    f = tmp_path / "a.pdf"
    f.write_bytes(b"one")
    n, out = [], []

    def compute():
        n.append(1)
        time.sleep(0.2)
        return [7]

    ts = [threading.Thread(target=lambda: out.append(derived.cached("slow", f, (), compute))) for _ in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert out == [[7]] * 4 and len(n) == 1


def test_a_cut_off_copy_or_a_missing_file_falls_back_to_reading(tmp_path, monkeypatch):
    monkeypatch.setenv("PM_DERIVED_DIR", str(tmp_path / "kept"))
    f = tmp_path / "a.pdf"
    f.write_bytes(b"one")
    assert derived.cached("t", f, (), lambda: [1]) == [1]
    for p in (tmp_path / "kept" / "t").glob("*.json.gz"):
        p.write_bytes(b"not gzip")
    derived.clear_memory()
    assert derived.cached("t", f, (), lambda: [2]) == [2]
    assert derived.cached("t", tmp_path / "gone.pdf", (), lambda: [3]) == [3]


def test_the_bucket_answers_after_a_deploy(tmp_path, monkeypatch):
    """Cloud Run's disk is empty after a deploy: the copy comes back from the bucket, and nothing is read again."""
    from projectmodel.db import blobs

    class Bucket(blobs.LocalBlobs):
        bucket = "a-bucket"

    store = Bucket(tmp_path / "bucket")
    monkeypatch.setattr(blobs, "get_blobs", lambda: store)
    monkeypatch.setenv("PM_DERIVED_DIR", str(tmp_path / "disk1"))
    f = tmp_path / "a.pdf"
    f.write_bytes(b"one")
    assert derived.cached("t", f, (), lambda: [1]) == [1]
    for _ in range(50):  # the upload runs beside the request
        if store.list("derived"):
            break
        time.sleep(0.02)
    assert store.list("derived")
    derived.clear_memory()
    monkeypatch.setenv("PM_DERIVED_DIR", str(tmp_path / "disk2"))  # a new instance
    assert derived.cached("t", f, (), lambda: [2]) == [1]
    assert list((tmp_path / "disk2" / "t").glob("*.json.gz"))  # and it is on the new disk now
