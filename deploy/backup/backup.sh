#!/bin/sh
# Nightly encrypted off-site backup (D5 2.5 Backups; TB-06; SR-06; T-07).
# Runs on the clinic server, for example from cron: 30 2 * * * /srv/oralcare/deploy/backup/backup.sh
# Needs: pg_dump, age, sftp. Only the age PUBLIC key is on the server; the private key is kept offline,
# so a stolen archive or a compromised off-site account reveals nothing.
set -eu

BACKUP_DIR=/var/backups/oralcare
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
AGE_RECIPIENT_FILE=/run/secrets/backup_age_public_key      # age1... public key
export PGPASSFILE=/run/secrets/backup_pgpass                # credentials of the read-only oralcare_backup role
SFTP_TARGET=oralcare-backup@offsite.example                 # key-only, write-only account

umask 077
mkdir -p "$BACKUP_DIR"
ARCHIVE="$BACKUP_DIR/oralcare-$STAMP.tar.age"

# Database dump (read-only role) plus the document store. The plain dump only exists in a private
# tmpfs folder for the few seconds before it is encrypted, and is removed even if a step fails.
WORK=$(mktemp -d /dev/shm/oralcare-backup.XXXXXX)
trap 'rm -rf "$WORK"' EXIT
pg_dump --host=database --username=oralcare_backup --dbname=oralcare --format=custom --file="$WORK/database.dump"
tar --create --file=- -C "$WORK" database.dump -C /srv/oralcare uploads \
  | age --encrypt --recipients-file "$AGE_RECIPIENT_FILE" --output "$ARCHIVE"

# Upload over SSH (encrypted in transit), then keep 30 days locally.
printf 'put %s\n' "$ARCHIVE" | sftp -b - -o BatchMode=yes "$SFTP_TARGET"
find "$BACKUP_DIR" -name 'oralcare-*.tar.age' -mtime +30 -delete

echo "backup ok $ARCHIVE"
