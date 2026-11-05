-- Least-privilege database accounts (D5 2.5; SR-04, SR-06; T-06).
-- Run once as oralcare_owner after the tables exist (start the API once with the owner account, or run migrations):
--   psql -h localhost -U oralcare_owner -d oralcare -v app_password="'<random>'" -v backup_password="'<random>'" -f deploy/postgres/roles.sql
-- Then point the API at the app role: DATABASE_URL=postgresql+psycopg://oralcare_app:<random>@<host>:5432/oralcare

CREATE ROLE oralcare_app LOGIN PASSWORD :app_password;
CREATE ROLE oralcare_backup LOGIN PASSWORD :backup_password;

REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO oralcare_app, oralcare_backup;

-- Application: data access only, no DDL, no TRUNCATE.
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO oralcare_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO oralcare_app;

-- Audit trail is append-only for the application: it can add and read events, never change or delete them.
REVOKE UPDATE, DELETE, TRUNCATE ON audit_events FROM oralcare_app;

-- Backup job: read-only, used by pg_dump.
GRANT SELECT ON ALL TABLES IN SCHEMA public TO oralcare_backup;
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO oralcare_backup;

-- Check (D5 "How to check"): as oralcare_app, both of these must fail with "permission denied":
--   UPDATE audit_events SET action = 'x';
--   DROP TABLE patients;
