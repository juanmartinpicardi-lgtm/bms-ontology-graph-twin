#!/usr/bin/env bash
# The test suite on Postgres: every store the tests open lives in a fresh database, dropped at the end.
#
#   scripts/test_postgres.sh                      a throwaway Postgres in Docker (port 55432), then the suite
#   PG=postgresql://user:pass@host:port scripts/test_postgres.sh tests/test_api.py     your own server, some tests
#
# A few tests open SQLite files directly (sqlite3.connect) to check the SQLite side itself; they are skipped here.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -z "${PG:-}" ]]; then
  if ! docker ps --format '{{.Names}}' | grep -qx pm-pg-test; then
    docker run -d --rm --name pm-pg-test -e POSTGRES_USER=pm -e POSTGRES_PASSWORD=pm -e POSTGRES_DB=pm -p 55432:5432 \
      postgres:17 -c max_connections=600 -c fsync=off >/dev/null
    until docker exec pm-pg-test pg_isready -U pm >/dev/null 2>&1; do sleep 1; done
  fi
  PG="postgresql://pm:pm@localhost:55432"
fi

DB="pm_test_$(date +%s)_$$"
uv run python - "$PG" "$DB" <<'PY'
import sys, psycopg
with psycopg.connect(sys.argv[1] + "/postgres", autocommit=True) as c:
    c.execute(f'CREATE DATABASE "{sys.argv[2]}"')
PY
cleanup() {
  uv run python - "$PG" "$DB" <<'PY'
import sys, psycopg
with psycopg.connect(sys.argv[1] + "/postgres", autocommit=True) as c:
    c.execute(f'DROP DATABASE IF EXISTS "{sys.argv[2]}" WITH (FORCE)')
PY
}
trap cleanup EXIT

# Some tests read the app's own graph (data/kg.sqlite on SQLite, the public schema here): map Alpha into it first,
# as the app does on its first start
echo "Mapping Alpha into the test database..."
PM_DATABASE_URL="$PG/$DB" uv run python -c "from projectmodel.build import build_all; from projectmodel.db.backend import MAIN_DB; build_all(MAIN_DB)" >/dev/null

SQLITE_ONLY=(
  --deselect tests/test_agent.py::test_tool_loop_runs_the_tools_and_streams_the_answer
  --deselect tests/test_ai.py::test_not_enabled_models_fall_back_to_the_contender
  --deselect tests/test_ai.py::test_old_llm_calls_table_gets_the_new_columns
  --deselect tests/test_nodes.py::test_a_database_from_before_controllers_migrates
  --deselect tests/test_sequences.py::test_old_database_gains_the_document_method
  --deselect tests/test_sources.py::test_an_older_database_migrates
)
PM_DATABASE_URL="$PG/$DB" uv run python -m pytest -q "${SQLITE_ONLY[@]}" "${@:-tests}"
