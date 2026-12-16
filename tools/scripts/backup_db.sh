#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$BACKUP_DIR"

if [[ "${DATABASE_URL:-}" == sqlite* ]]; then
  DB_PATH="${DATABASE_URL#sqlite:///}"
  OUT_FILE="${BACKUP_DIR}/floodrescue_sqlite_${TIMESTAMP}.db.gz"
  gzip -c "$DB_PATH" > "$OUT_FILE"
else
  OUT_FILE="${BACKUP_DIR}/floodrescue_pg_${TIMESTAMP}.sql.gz"
  pg_dump "${DATABASE_URL:-postgresql://floodrescue:floodrescue@localhost:5432/floodrescue}" | gzip -c > "$OUT_FILE"
fi

find "$BACKUP_DIR" -type f -name "floodrescue_*.gz" -mtime +"$RETENTION_DAYS" -delete
echo "Backup written to $OUT_FILE"
