#!/usr/bin/env bash
# Daily backup of the database and uploaded images. Keeps 14 days.
# Needs DATABASE_URL. Cron: 0 2 * * * cd /path/to/LIPBINGS && ./scripts/backup.sh
# Restore: pg_restore --clean --if-exists -d "$DATABASE_URL" backups/db-DATE.dump
#          tar -xzf backups/media-DATE.tar.gz
set -euo pipefail
: "${DATABASE_URL:?DATABASE_URL is not set}"
dir="${BACKUP_DIR:-backups}"
stamp=$(date +%F-%H%M)
umask 077
mkdir -p "$dir"
pg_dump --format=custom --file="$dir/db-$stamp.dump" "$DATABASE_URL"
tar -czf "$dir/media-$stamp.tar.gz" media
find "$dir" -type f \( -name 'db-*.dump' -o -name 'media-*.tar.gz' \) -mtime +14 -delete
echo "Backup saved in $dir"
