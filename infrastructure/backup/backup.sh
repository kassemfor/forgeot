#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${1:-./backups}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="${BACKUP_DIR}/forgeot_backup_${TIMESTAMP}.sql.gz"
mkdir -p "$BACKUP_DIR"

PG_CONTAINER="${FORGEOT_PG_CONTAINER:-forgeot-postgres}"
PG_USER="${POSTGRES_USER:-forgeot}"
PG_DB="${POSTGRES_DB:-forgeot}"

if docker ps --format '{{.Names}}' | grep -qx "$PG_CONTAINER"; then
  docker exec "$PG_CONTAINER" pg_dump -U "$PG_USER" "$PG_DB" | gzip > "$OUT_FILE"
else
  PGPASSWORD="${POSTGRES_PASSWORD:-forgeot_dev_pw}" pg_dump -h "${PG_HOST:-127.0.0.1}" -p "${PG_PORT:-5442}" -U "$PG_USER" "$PG_DB" | gzip > "$OUT_FILE"
fi

echo "Backup written: $OUT_FILE ($(wc -c < "$OUT_FILE") bytes)"
