"""A Postgres connection that behaves like the `sqlite3` connection the store was written for.

    conn = PgConnection("postgresql://user:pass@host/db", schema="public")
    conn.execute("SELECT * FROM nodes WHERE project = ?", (p,)).fetchall()   # rows: r[0], r["id"], r.keys()
    with conn:                                                              # commit, or roll back on error
        conn.execute("INSERT INTO notes (...) VALUES (?, ...)", (...)).lastrowid

What it keeps from sqlite3, so the calling code does not change:
- SQLite SQL, translated per statement (sqlmap.py); `executemany`, `executescript`.
- Transactions: a write opens one (as sqlite3 does), `with conn:` or `commit()` ends it; reads alone commit nothing.
- Rows read by position or by column name, `keys()`, `dict(row)`, unpacking.
- `lastrowid` after an INSERT into a table with an identity `id`.
- Loose types, as SQLite has: Python ints, floats and bools are sent untyped and Postgres casts them to the column
  (an int compared with a TEXT column works); SUM and AVG come back as int or float, never Decimal.

Each store path gets its own schema (backend.py), so two databases never mix, as two SQLite files would not.
"""
from __future__ import annotations

import os
import threading
from functools import lru_cache

import psycopg
from psycopg import adapt, sql as pgsql

from . import sqlmap


# SQLite counts a comparison as 0 or 1: SUM(status = 'confirmed') is a count. Postgres has no sum(boolean); this
# adds one to the schema (NULL over no rows, as SQLite's SUM).
HELPERS = """
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
                 WHERE p.proname = 'sum' AND n.nspname = current_schema()) THEN
    CREATE FUNCTION pm_bool_add(int8, boolean) RETURNS int8 LANGUAGE sql IMMUTABLE
      AS 'SELECT COALESCE($1, 0) + CASE WHEN $2 THEN 1 ELSE 0 END';
    CREATE AGGREGATE sum(boolean) (SFUNC = pm_bool_add, STYPE = int8);
  END IF;
EXCEPTION WHEN duplicate_function OR unique_violation THEN NULL;
END $$;
"""
_HELPED: set[str] = set()

# Connections kept open between stores. The API opens a store per request and closes it after; a new connection to
# Cloud SQL costs a login (and, through the proxy, a TLS handshake) every time, on each of the ten requests a page
# makes. A closed store hands its connection back here and the next one takes it. `PM_DB_POOL=0` turns it off; the
# number is how many idle connections are kept per database (default 8).
_idle: dict[str, list] = {}
_idle_lock = threading.Lock()


def _pool_size() -> int:
    try:
        return max(0, int(os.environ.get("PM_DB_POOL", "8")))
    except ValueError:
        return 8


def _take(url: str):
    with _idle_lock:
        conns = _idle.get(url) or []
        while conns:
            c = conns.pop()
            if not c.closed and not c.broken:
                return c
    return None


def _give_back(url: str, conn) -> bool:
    """Keep the connection for the next store when it is healthy, idle and there is room."""
    if conn.closed or conn.broken or conn.info.transaction_status != psycopg.pq.TransactionStatus.IDLE:
        return False
    with _idle_lock:
        conns = _idle.setdefault(url, [])
        if len(conns) >= _pool_size():
            return False
        conns.append(conn)
        return True


class _Released:
    """What a closed PgConnection holds in place of its connection: closed, and unusable."""
    closed = True

    def __getattr__(self, name):
        raise psycopg.InterfaceError("the connection is closed")


class _Untyped(adapt.Dumper):
    """Numbers and booleans sent as text with no type: the server casts them to the column, as SQLite would."""
    oid = 0  # unknown

    def dump(self, obj):
        if isinstance(obj, bool):
            return b"1" if obj else b"0"
        return repr(obj).encode() if isinstance(obj, float) else str(obj).encode()


class _Number(adapt.Loader):
    """numeric (SUM, AVG over integers) as int when whole, else float."""

    def load(self, data):
        s = bytes(data).decode()
        try:
            return int(s)
        except ValueError:
            return float(s)


@lru_cache(maxsize=512)
def _row_class(names: tuple[str, ...]):
    index = {n: i for i, n in enumerate(names)}

    class Row(tuple):
        __slots__ = ()

        def __getitem__(self, k):
            if isinstance(k, str):
                return tuple.__getitem__(self, index[k])
            return tuple.__getitem__(self, k)

        def keys(self):
            return list(names)

        def __repr__(self):
            return f"Row({dict(zip(names, self))})"

    return Row


def _rows(cursor):
    names = tuple(d.name for d in cursor.description or ())
    cls = _row_class(names)
    return lambda values: cls(values)


class Cursor:
    def __init__(self, conn: "PgConnection", cur: psycopg.Cursor | None, lastrowid=None):
        self._conn, self._cur, self.lastrowid = conn, cur, lastrowid

    @property
    def rowcount(self) -> int:
        return self._cur.rowcount if self._cur is not None else -1

    @property
    def description(self):
        return self._cur.description if self._cur is not None else None

    def fetchone(self):
        if self._cur is None or self._cur.description is None:
            return None
        return self._cur.fetchone()

    def fetchall(self):
        if self._cur is None or self._cur.description is None:
            return []
        return self._cur.fetchall()

    def fetchmany(self, size: int = 1):
        if self._cur is None or self._cur.description is None:
            return []
        return self._cur.fetchmany(size)

    def __iter__(self):
        return iter(self.fetchall())

    def close(self) -> None:
        if self._cur is not None:
            self._cur.close()


class PgConnection:
    """See the module docstring."""

    def __init__(self, url: str, schema: str = "public", drop_on_close: bool = False):
        self.url, self.schema, self._drop = url, schema, drop_on_close
        self.row_factory = None  # set by callers written for sqlite3; rows are always readable by name here
        self._lock = threading.RLock()
        self._pk: dict[str, list[str]] = {}
        self._cols: dict[str, list[str]] = {}
        self._identity: set[str] | None = None
        self._in_tx = False
        # What the store remembers as "tables checked" (store.py). A throwaway schema is new every time: never.
        self.ready_key = None if drop_on_close else (url, schema)
        self._conn = _take(url)
        if self._conn is not None:
            try:  # a kept connection the server has since dropped (a restart, an idle limit) fails here: open a new one
                self._enter_schema()
                return
            except psycopg.OperationalError:
                try:
                    self._conn.close()
                except Exception:  # noqa: BLE001
                    pass
        self._conn = psycopg.connect(url, autocommit=True)
        self._conn.adapters.register_dumper(int, _Untyped)
        self._conn.adapters.register_dumper(float, _Untyped)
        self._conn.adapters.register_dumper(bool, _Untyped)
        self._conn.adapters.register_loader("numeric", _Number)
        self._conn.row_factory = _rows
        self._enter_schema()

    def _enter_schema(self) -> None:
        schema = self.schema
        with self._conn.cursor() as c:
            # one trip to the server for both
            c.execute(pgsql.SQL("CREATE SCHEMA IF NOT EXISTS {0}; SET search_path TO {0}")
                      .format(pgsql.Identifier(schema)))
            if schema not in _HELPED:
                c.execute(HELPERS)
                _HELPED.add(schema)

    # catalog -------------------------------------------------------------------------------------

    def _primary_key(self, table: str) -> list[str]:
        if table not in self._pk:
            with self._conn.cursor() as c:
                c.execute("SELECT a.attname FROM pg_index i JOIN pg_attribute a ON a.attrelid = i.indrelid"
                          " AND a.attnum = ANY(i.indkey) WHERE i.indrelid = to_regclass(%s) AND i.indisprimary"
                          " ORDER BY array_position(i.indkey, a.attnum)", (f'"{self.schema}".{table}',))
                self._pk[table] = [r[0] for r in c.fetchall()]
        return self._pk[table]

    def _all_columns(self, table: str) -> list[str]:
        if table not in self._cols:
            with self._conn.cursor() as c:
                c.execute("SELECT column_name FROM information_schema.columns WHERE table_schema = %s AND"
                          " table_name = %s ORDER BY ordinal_position", (self.schema, table))
                self._cols[table] = [r[0] for r in c.fetchall()]
        return self._cols[table]

    def _identity_tables(self) -> set[str]:
        if self._identity is None:
            with self._conn.cursor() as c:
                c.execute("SELECT table_name FROM information_schema.columns WHERE table_schema = %s AND"
                          " column_name = 'id' AND (is_identity = 'YES' OR column_default LIKE 'nextval%%')",
                          (self.schema,))
                self._identity = {r[0] for r in c.fetchall()}
        return self._identity

    def _forget_catalog(self) -> None:
        self._pk.clear()
        self._cols.clear()
        self._identity = None

    def translate(self, sql: str) -> str:
        return sqlmap.translate(sql, self._primary_key, self._all_columns)

    # sqlite3's interface ---------------------------------------------------------------------------

    def _begin_if_write(self, sql: str) -> None:
        if not self._in_tx and sqlmap.is_write(sql):
            self._conn.execute("BEGIN")
            self._in_tx = True

    def execute(self, sql: str, params=()) -> Cursor:
        with self._lock:
            if isinstance(params, dict):
                raise TypeError("named parameters are not supported on Postgres: use ? placeholders")
            q = self.translate(sql)
            ddl = q.lstrip()[:6].upper() in ("CREATE", "ALTER ", "DROP T", "DROP I")
            self._begin_if_write(q)
            table = sqlmap.insert_table(q)
            returning = table and table in self._identity_tables() and " RETURNING " not in q.upper()
            cur = self._conn.cursor()
            try:
                cur.execute(q + (" RETURNING id" if returning else ""), tuple(params))
            except Exception:
                cur.close()
                self._abort()
                raise
            if ddl:
                self._forget_catalog()
            if returning:
                row = cur.fetchone()
                return Cursor(self, None, row[0] if row else None)
            return Cursor(self, cur)

    def executemany(self, sql: str, seq) -> Cursor:
        seq = [tuple(p) for p in seq]
        if not seq:
            return Cursor(self, None)
        with self._lock:
            q = self.translate(sql)
            self._begin_if_write(q)
            cur = self._conn.cursor()
            try:
                cur.executemany(q, seq)
            except Exception:
                cur.close()
                self._abort()
                raise
            return Cursor(self, cur)

    def executescript(self, script: str) -> Cursor:
        """As sqlite3: commit what is pending, then run each statement on its own."""
        with self._lock:
            self.commit()
            for stmt in sqlmap.statements(script):
                q = self.translate(stmt)
                try:
                    self._conn.execute(q)
                except Exception:
                    self._abort()
                    raise
            self._forget_catalog()
            return Cursor(self, None)

    def _abort(self) -> None:
        """A failed statement: Postgres refuses everything after it in the transaction, so roll it back now. SQLite
        keeps the earlier statements; the callers here always use `with conn:` around writes that must stay
        together, which rolls back as well."""
        if self._in_tx:
            self._conn.execute("ROLLBACK")
            self._in_tx = False

    def commit(self) -> None:
        with self._lock:
            if self._in_tx:
                self._conn.execute("COMMIT")
                self._in_tx = False

    def rollback(self) -> None:
        with self._lock:
            if self._in_tx:
                self._conn.execute("ROLLBACK")
                self._in_tx = False

    @property
    def in_transaction(self) -> bool:
        return self._in_tx

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self.commit()
        else:
            self.rollback()
        return False

    def close(self) -> None:
        if self._conn.closed:
            return
        conn, kept = self._conn, False
        try:
            self.rollback()
            if self._drop:
                conn.execute(pgsql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(pgsql.Identifier(self.schema)))
                _HELPED.discard(self.schema)
            kept = bool(_pool_size()) and _give_back(self.url, conn)
        finally:
            self._conn = _Released()  # this object can no longer use the connection, kept (see _idle) or not
            if not kept:
                conn.close()

    def __del__(self):
        try:
            self.close()
        except Exception:  # noqa: BLE001 - the interpreter may be shutting down
            pass
