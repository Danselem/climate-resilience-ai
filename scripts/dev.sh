#!/usr/bin/env bash
# Start the whole pilot: database, mart check, API, interface.
#
# Everything is configuration, because ports collide:
#
#   CRP_DB_PORT=5434 CRP_API_PORT=8010 make dev
#
# Ctrl-C stops the API with the interface.

set -euo pipefail

API_PORT="${CRP_API_PORT:-8000}"
UI_PORT="${CRP_UI_PORT:-8501}"
DB_PORT="${CRP_DB_PORT:-5433}"
DOCS_DSN="${CRP_DOCUMENTS_DSN:-postgresql://crp:crp@localhost:${DB_PORT}/crp}"

cd "$(dirname "$0")/.."

# WeasyPrint loads Pango through dyld, which reads this at process start.
# Setting it in a running process has no effect, so it has to be exported before
# the API starts — otherwise report generation fails in the interface.
if [ "$(uname -s)" = "Darwin" ] && [ -d /opt/homebrew/lib ]; then
  export DYLD_FALLBACK_LIBRARY_PATH="${DYLD_FALLBACK_LIBRARY_PATH:-/opt/homebrew/lib}"
fi

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
fail() { printf '\n\033[31m%s\033[0m\n' "$*" >&2; exit 1; }

db_ready() {
  uv run python - "$DOCS_DSN" <<'PY' >/dev/null 2>&1
import sys
import psycopg
psycopg.connect(sys.argv[1], connect_timeout=2).close()
PY
}

say "database  : postgresql://localhost:${DB_PORT}"
if db_ready; then
  echo "  already reachable"
else
  echo "  starting via docker compose (host port ${DB_PORT})"
  CRP_DB_PORT="${DB_PORT}" docker compose up -d db || fail \
    "could not start the database. If port ${DB_PORT} is busy, set CRP_DB_PORT."
  for _ in $(seq 1 30); do
    db_ready && break
    sleep 2
  done
  db_ready || fail "database did not become reachable on ${DB_PORT}"
fi

say "mart"
if [ ! -f data/mart.db ]; then
  fail "data/mart.db is missing. Run 'make data' once (it downloads and builds)."
fi
rows=$(uv run python - <<'PY'
import sqlite3
connection = sqlite3.connect("data/mart.db")
print(connection.execute("select count(*) from indicator_value").fetchone()[0])
PY
)
echo "  ${rows} published rows"

say "documents"
if uv run python - "$DOCS_DSN" <<'PY' >/dev/null 2>&1
import sys
import psycopg
with psycopg.connect(sys.argv[1], connect_timeout=2) as connection:
    count = connection.execute("select count(*) from document_chunk").fetchone()[0]
raise SystemExit(0 if count else 1)
PY
then
  echo "  index populated"
else
  echo "  indexing the catalogue (first run only)"
  CRP_DOCUMENTS_DSN="${DOCS_DSN}" uv run climate-resilience documents
fi

say "api       : http://127.0.0.1:${API_PORT}"
CRP_DOCUMENTS_DSN="${DOCS_DSN}" uv run climate-resilience serve --port "${API_PORT}" &
API_PID=$!
cleanup() {
  echo
  echo "stopping api ${API_PID}"
  kill "${API_PID}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

for _ in $(seq 1 30); do
  if curl -sf "http://127.0.0.1:${API_PORT}/health" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
curl -sf "http://127.0.0.1:${API_PORT}/health" >/dev/null 2>&1 \
  || fail "the API did not answer on ${API_PORT}"

if [ "${CRP_NO_UI:-0}" = "1" ]; then
  echo "  serving only; Ctrl-C to stop"
  wait "${API_PID}"
  exit 0
fi

say "interface : http://127.0.0.1:${UI_PORT}"
CRP_API_URL="http://127.0.0.1:${API_PORT}" \
  uv run streamlit run src/climate_resilience/ui/run.py \
  --server.port "${UI_PORT}" --server.headless true
