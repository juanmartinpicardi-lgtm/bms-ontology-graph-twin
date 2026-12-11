"""Documents and other files that must survive a restart: in a Cloud Storage bucket on GCP, on disk otherwise.

The guided setup (`data/intake/<building>/`: uploads, answers) and the project documents (`data/library/<site>/`)
are written as files by the modules that own them, as before. On Cloud Run the disk is thrown away on every restart,
so the API mirrors those folders to the bucket:

    PM_BUCKET=my-project-projectmodel-docs     files are kept in gs://my-project-projectmodel-docs/
    PM_BUCKET unset                            the files on disk are the only copy (local runs, tests)

    blobs = get_blobs()
    blobs.restore("intake")              # once at start: bucket -> data/intake/ (what is not on disk yet)
    blobs.save_dir("intake/troop-d")     # after a change: data/intake/troop-d/ -> bucket, deleting what is gone

Keys are paths under data/ ("intake/troop-d/state.json"). Files keep their bytes untouched (CLAUDE.md §8: sources
are never changed); only a person's action in the app adds or removes one.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data"
MIRRORED = ("intake", "library")  # the folders under data/ that are kept in the bucket
# Manufacturer PDFs the equipment library read (hundreds of MB): not copied down at start, read from the bucket when
# a person opens one (api/library.py _pdf).
LAZY = ("library/oem/",)


class LocalBlobs:
    """No bucket: the files on disk are the store."""

    bucket = None

    def __init__(self, root: Path = DATA):
        self.root = root

    def describe(self) -> str:
        return "files on this machine's disk (data/)"

    def put(self, key: str, data: bytes, content_type: str | None = None) -> None:
        p = self.root / key
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def get(self, key: str) -> bytes | None:
        p = self.root / key
        return p.read_bytes() if p.is_file() else None

    def delete(self, key: str) -> None:
        (self.root / key).unlink(missing_ok=True)

    def list(self, prefix: str) -> list[str]:
        base = self.root / prefix
        if not base.exists():
            return []
        return sorted(str(p.relative_to(self.root)) for p in base.rglob("*") if p.is_file())

    def save_dir(self, prefix: str) -> int:
        return 0  # the disk is the copy

    def restore(self, prefix: str) -> int:
        return 0


class GcsBlobs:
    """A Cloud Storage bucket, mirrored to and from data/ (see the module docstring)."""

    def __init__(self, bucket: str, root: Path = DATA, client=None):
        if client is None:
            from google.cloud import storage
            client = storage.Client()
        self.bucket_name = bucket.removeprefix("gs://").strip("/")
        self.bucket = client.bucket(self.bucket_name)
        self.root = root

    def describe(self) -> str:
        return f"Cloud Storage bucket gs://{self.bucket_name}"

    def put(self, key: str, data: bytes, content_type: str | None = None) -> None:
        self.bucket.blob(key).upload_from_string(data, content_type=content_type or "application/octet-stream")

    def get(self, key: str) -> bytes | None:
        b = self.bucket.blob(key)
        return b.download_as_bytes() if b.exists() else None

    def delete(self, key: str) -> None:
        b = self.bucket.blob(key)
        if b.exists():
            b.delete()

    def list(self, prefix: str) -> list[str]:
        return sorted(b.name for b in self.bucket.list_blobs(prefix=prefix.rstrip("/") + "/"))

    def save_dir(self, prefix: str) -> int:
        """data/<prefix>/ -> the bucket: new and changed files go up, files gone from disk go from the bucket.
        Returns the number of files written or deleted."""
        local = self.root / prefix
        on_disk = {str(p.relative_to(self.root)): p for p in local.rglob("*") if p.is_file()} if local.exists() else {}
        remote = {b.name: b for b in self.bucket.list_blobs(prefix=prefix.rstrip("/") + "/")}
        n = 0
        for key, p in on_disk.items():
            b = remote.get(key)
            if b is not None and b.size == p.stat().st_size and _same(b, p):
                continue
            self.bucket.blob(key).upload_from_filename(str(p))
            n += 1
        for key, b in remote.items():
            if key not in on_disk:
                b.delete()
                n += 1
        return n

    def restore(self, prefix: str) -> int:
        """The bucket -> data/<prefix>/, for files the disk does not have (a fresh container). Returns how many."""
        n = 0
        for b in self.bucket.list_blobs(prefix=prefix.rstrip("/") + "/"):
            p = self.root / b.name
            if p.exists() or b.name.startswith(LAZY):
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            b.download_to_filename(str(p))
            n += 1
        return n


def _same(blob, path: Path) -> bool:
    import base64
    import hashlib
    if not blob.md5_hash:
        return False
    return base64.b64encode(hashlib.md5(path.read_bytes()).digest()).decode() == blob.md5_hash


@lru_cache(maxsize=1)
def get_blobs():
    bucket = os.environ.get("PM_BUCKET", "").strip()
    return GcsBlobs(bucket) if bucket else LocalBlobs()


def restore_all() -> int:
    """At start: everything the bucket keeps that this disk does not have yet."""
    b = get_blobs()
    return sum(b.restore(p) for p in MIRRORED)
