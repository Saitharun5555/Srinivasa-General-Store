#!/usr/bin/env bash
set -euo pipefail
umask 077

backup_dir=/var/backups/srinivasa
timestamp=$(date -u +%Y%m%dT%H%M%SZ)
database_url=${DATABASE_URL/postgresql+psycopg:/postgresql:}
uploads_parent=$(dirname "$UPLOAD_DIR")
uploads_name=$(basename "$UPLOAD_DIR")

mkdir -p "$backup_dir"
pg_dump --format=custom --no-owner --file="$backup_dir/database-$timestamp.dump" "$database_url"
tar --create --gzip \
    --file="$backup_dir/uploads-$timestamp.tar.gz" \
    --directory="$uploads_parent" "$uploads_name"
