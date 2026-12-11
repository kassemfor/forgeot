#!/usr/bin/env bash
set -euo pipefail

BACKUP_FILE="${1:?Usage: restore.sh <backup_file.sql.gz>}"
PG_CONTAINER="${FORGEOT_PG_CONTAINER:-forgeot-postgres}"
PG_USER="${POSTGRES_USER:-forgeot}"
PG_DB="${POSTGRES_DB:-forgeot}"

if docker ps --format '{{.Names}}' | grep -qx "$PG_CONTAINER"; then
  gunzip -c "$BACKUP_FILE" | docker exec -i "$PG_CONTAINER" psql -U "$PG_USER" -d "$PG_DB"
else
  gunzip -c "$BACKUP_FILE" | PGPASSWORD="${POSTGRES_PASSWORD:-forgeot_dev_pw}" psql -h "${PG_HOST:-127.0.0.1}" -p "${PG_PORT:-5442}" -U "$PG_USER" -d "$PG_DB"
fi

echo "Restore completed from $BACKUP_FILE"
