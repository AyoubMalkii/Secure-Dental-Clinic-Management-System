# Monthly restore test (SR-06)

Done once a month by the administrator, on a machine that holds the offline age private key. Record each run in the table.

1. Download the latest archive from the off-site storage.
2. Decrypt: `age --decrypt --identity backup-key.txt oralcare-<stamp>.tar.age > restore.tar`
3. Extract: `tar -xf restore.tar` (gives `database.dump` and the `uploads` folder).
4. Restore into a scratch database, never the live one:
   `createdb oralcare_restore_test && pg_restore --dbname=oralcare_restore_test database.dump`
5. Check: the row counts of `patients`, `appointments` and `audit_events` match the live system on the backup date, and one document from `uploads` opens.
6. Delete the scratch database and the decrypted files: `dropdb oralcare_restore_test`, then delete `restore.tar`, `database.dump` and `uploads`.

| Date | Archive | Rows checked | Document opened | Result | Done by |
|------|---------|--------------|-----------------|--------|---------|
|      |         |              |                 |        |         |
