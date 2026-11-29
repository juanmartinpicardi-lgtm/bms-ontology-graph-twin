"""The store on Postgres (db/pg.py, db/backend.py). Skipped unless a Postgres is given:

    PM_TEST_DATABASE_URL=postgresql://pm:pm@localhost:55432/pm uv run python -m pytest tests/test_pg.py

scripts/test_postgres.sh runs the whole suite on Postgres instead (PM_DATABASE_URL), which also covers this file."""
import os

import pytest

URL = os.environ.get("PM_TEST_DATABASE_URL") or os.environ.get("PM_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="no Postgres: set PM_TEST_DATABASE_URL")


@pytest.fixture
def store(monkeypatch):
    from projectmodel.db.store import Store
    monkeypatch.setenv("PM_DATABASE_URL", URL)
    s = Store(":memory:")  # a schema of its own, dropped on close
    yield s
    s.conn.close()


def test_a_store_on_postgres_behaves_like_sqlite(store):
    from projectmodel.db.pg import PgConnection
    c = store.conn
    assert isinstance(c, PgConnection)
    with c:
        c.execute("CREATE TABLE t (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, n REAL, at TEXT DEFAULT (datetime('now')))")
        first = c.execute("INSERT INTO t (name, n) VALUES (?, ?)", ("ahu-1", 1.5)).lastrowid
        c.executemany("INSERT INTO t (name, n) VALUES (?, ?)", [("VAV-1", 2), ("vav-2", 3)])
    assert first == 1
    r = c.execute("SELECT id, name FROM t WHERE name LIKE 'vav%' ORDER BY id").fetchall()
    assert [x["name"] for x in r] == ["VAV-1", "vav-2"] and r[0][0] == 2 and list(r[0].keys()) == ["id", "name"]
    assert dict(r[0]) == {"id": 2, "name": "VAV-1"}
    # SQLite habits: a count from SUM(comparison), numbers back as int/float, ints compared with text
    total, avg = c.execute("SELECT SUM(name LIKE 'vav%'), AVG(n) FROM t").fetchone()
    assert total == 2 and isinstance(avg, float) and abs(avg - 6.5 / 3) < 1e-9
    assert c.execute("SELECT COUNT(*) FROM t WHERE name = ?", (1,)).fetchone()[0] == 0
    cols = [x["name"] for x in c.execute("PRAGMA table_info(t)")]
    assert cols == ["id", "name", "n", "at"]
    assert len(c.execute("SELECT at FROM t").fetchone()[0]) == 19  # 'YYYY-MM-DD HH:MM:SS'


def test_failed_write_rolls_back(store):
    c = store.conn
    with c:
        c.execute("CREATE TABLE u (k TEXT PRIMARY KEY, v TEXT)")
    with pytest.raises(Exception):
        with c:
            c.execute("INSERT INTO u VALUES (?, ?)", ("a", "1"))
            c.execute("INSERT INTO u VALUES (?, ?)", ("a", "2"))
    assert c.execute("SELECT COUNT(*) FROM u").fetchone()[0] == 0
    with c:
        c.execute("INSERT OR REPLACE INTO u VALUES (?, ?)", ("a", "1"))
        c.execute("INSERT OR REPLACE INTO u VALUES (?, ?)", ("a", "2"))
        c.execute("INSERT OR IGNORE INTO u VALUES (?, ?)", ("a", "3"))
    assert c.execute("SELECT v FROM u").fetchall() == [("2",)]


def test_two_store_paths_never_mix(monkeypatch, tmp_path):
    from projectmodel.db import backend
    from projectmodel.db.store import Store
    monkeypatch.setenv("PM_DATABASE_URL", URL)
    assert backend.schema_for(str(tmp_path / "a.sqlite")) != backend.schema_for(str(tmp_path / "b.sqlite"))
    a, b = Store(":memory:"), Store(":memory:")
    try:
        with a.conn:
            a.conn.execute("CREATE TABLE only_a (x TEXT)")
        assert not b.conn.execute("SELECT 1 FROM information_schema.tables WHERE table_schema = current_schema()"
                                  " AND table_name = 'only_a'").fetchall()
    finally:
        a.conn.close()
        b.conn.close()


def test_mapping_alpha_on_postgres(store):
    from pathlib import Path

    from projectmodel.adapters.haystack import read_blind_export
    from projectmodel.knowledge_model import load_knowledge_model
    from projectmodel.mapper.pipeline import Mapper
    root = Path(__file__).resolve().parents[1]
    Mapper(load_knowledge_model()).run(read_blind_export(root / "data/blind/alpha/names_paths.csv"), store,
                                       "alpha/names_paths")
    n = dict(store.conn.execute("SELECT kind, COUNT(*) FROM nodes GROUP BY kind").fetchall())
    assert n["point"] == 1842 and n["equipment"] > 100
