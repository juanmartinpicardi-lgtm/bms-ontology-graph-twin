"""What was worked out from a file, kept so it is worked out once: a PDF page's words, a plan's line work.

Reading a drawing page with pdfplumber takes about a second on a laptop and several on Cloud Run. The answer depends
only on the file's bytes, so it is kept under a key made from them:

    memory                                      this process (the callers' own lru_cache, and the one here)
    data/derived/<kind>/<key>.json.gz           this disk: survives a code reload
    gs://<bucket>/derived/<kind>/<key>.json.gz  the bucket, when one is set: survives a deploy (Cloud Run's disk does not)

    words = derived.cached("words", path, (page,), lambda: read_the_page(), version=1)

`version` is part of the key: raise it when the code that makes the value changes, and every file is read again.
Two requests that want the same value at the same moment wait for one computation instead of each doing it. The value
must be JSON (lists, dicts, numbers, text); it comes back exactly as it went in, tuples as lists. Nothing here is a
fact: it is a copy of what the file says, and deleting the folder only costs the time to read the files again.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import logging
import os
import threading
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
PREFIX = "derived"
MEMORY = 256  # values kept in this process
log = logging.getLogger("projectmodel.derived")

_lock = threading.Lock()
_memory: OrderedDict[str, Any] = OrderedDict()
_busy: dict[str, threading.Lock] = {}
_hashes: dict[tuple, str] = {}


def folder() -> Path:
    """Where the copies are kept on disk (`PM_DERIVED_DIR` moves it: the tests use a temporary folder)."""
    return Path(os.environ.get("PM_DERIVED_DIR") or ROOT / "data" / PREFIX)


def file_key(path: Path | str) -> str:
    """The file's content as a short key (SHA-256), remembered per path, size and modified time."""
    p = Path(path)
    st = p.stat()
    k = (str(p), st.st_size, st.st_mtime_ns)
    if k not in _hashes:
        h = hashlib.sha256()
        with p.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        _hashes[k] = h.hexdigest()[:24]
    return _hashes[k]


def _bucket():
    """The bucket's store, or None when files only live on this disk."""
    try:
        from ..db.blobs import get_blobs
        b = get_blobs()
        return b if b.bucket is not None else None
    except Exception:  # noqa: BLE001 - no bucket is a normal state
        return None


def _read(name: str) -> Any:
    """The kept value, from the disk, else from the bucket (and then put on the disk). None when there is none."""
    p = folder() / name
    try:
        if p.is_file():
            return json.loads(gzip.decompress(p.read_bytes()))
    except (OSError, ValueError, EOFError):
        pass  # a cut-off file: read the source again
    b = _bucket()
    if b is None:
        return None
    try:
        raw = b.get(f"{PREFIX}/{name}")
        if raw is None:
            return None
        value = json.loads(gzip.decompress(raw))
        _to_disk(p, raw)
        return value
    except Exception:  # noqa: BLE001 - the bucket not answering only costs the time to read the file
        log.warning("derived: could not read %s from the bucket", name, exc_info=True)
        return None


def _to_disk(p: Path, raw: bytes) -> None:
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f"{p.name}.{threading.get_ident()}.tmp")
        tmp.write_bytes(raw)
        tmp.replace(p)  # whole or not at all: another thread never reads half a file
    except OSError:
        log.warning("derived: could not write %s", p, exc_info=True)


def _write(name: str, value: Any) -> None:
    raw = gzip.compress(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode(), compresslevel=5)
    _to_disk(folder() / name, raw)
    b = _bucket()
    if b is not None:  # off the request's path: an upload is a network call
        def up() -> None:
            try:
                b.put(f"{PREFIX}/{name}", raw, "application/gzip")
            except Exception:  # noqa: BLE001
                log.warning("derived: could not save %s to the bucket", name, exc_info=True)
        threading.Thread(target=up, daemon=True).start()


def _remember(name: str, value: Any) -> None:
    with _lock:
        _memory[name] = value
        _memory.move_to_end(name)
        while len(_memory) > MEMORY:
            _memory.popitem(last=False)


def cached(kind: str, path: Path | str, parts: tuple, compute: Callable[[], Any], version: int = 1) -> Any:
    """`compute()` for this file and these `parts` (a page number, a crop), from the copy when there is one."""
    try:
        key = hashlib.sha1(json.dumps([file_key(path), version, list(parts)], default=str).encode()).hexdigest()[:24]
    except OSError:
        return compute()  # no such file: let the reader say so
    name = f"{kind}/{key}.json.gz"
    with _lock:
        if name in _memory:
            _memory.move_to_end(name)
            return _memory[name]
        busy = _busy.setdefault(name, threading.Lock())
    with busy:
        with _lock:
            if name in _memory:  # another request made it while this one waited
                return _memory[name]
        value = _read(name)
        if value is None:
            value = json.loads(json.dumps(compute(), ensure_ascii=False))  # as it will come back from the copy
            _write(name, value)
        _remember(name, value)
    with _lock:
        _busy.pop(name, None)
    return value


def clear_memory() -> None:
    """Forget what this process holds (tests)."""
    with _lock:
        _memory.clear()
        _hashes.clear()
