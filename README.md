# OralCare Secure

React + FastAPI secure dental clinic platform. The security design is documented in Deliverable 5; `backend/docs/security-design.md` maps every D5 decision to the code and the test that proves it.

## Run locally (Windows PowerShell)

1. Backend environment (once), from the project folder:
   ```powershell
   python -m venv .venv
   .venv\Scripts\python.exe -m pip install -r backend\requirements.txt
   copy backend\.env.example backend\.env
   ```
   Put a long random `JWT_SECRET` in `backend\.env` (for example the output of `python -c "import secrets; print(secrets.token_urlsafe(48))"`). Without `DATABASE_URL` the API uses a local SQLite file.
2. Start the API from `backend`:
   ```powershell
   ..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
   ```
3. Start the frontend from `frontend`: `npm ci` (once), then `npm run dev`. Open `http://localhost:5173` in Chrome or Edge.

Optional local services: create `secrets\db_password.txt` with a random value, then `docker compose up -d database clamav`. Set `CLAMAV_HOST=localhost` in `backend\.env` to scan uploads with ClamAV.

## First administrator and sign-in

Administrators are created only on the server, never through the web app. From `backend`, with a password of 14 to 64 characters that is not common and does not contain the clinic name, a role name or the word "password":

```powershell
..\.venv\Scripts\python.exe scripts\create_admin.py admin@clinic.example "your-own-long-passphrase"
```

At first sign-in the administrator links an authenticator app (TOTP). Administrator functions stay locked until this is done, and every later administrator sign-in asks for the 6-digit code. Staff accounts created by the administrator must choose their own password at first sign-in.

## Security tests

From the project folder:

```powershell
.venv\Scripts\python.exe -m pytest -q
```

The tests use their own temporary database and never touch `oralcare-dev.db`. `backend/tests/test_security_contract.py` is the D4 evidence (EV-05); `backend/tests/test_d5_design.py` checks each "How to check" entry of D5 and the permission matrix.

## Deployment files

- `deploy/nginx/oralcare.conf`: HTTPS, HSTS and Content-Security-Policy in front of the API and the built frontend.
- `deploy/postgres/roles.sql`: least-privilege database accounts; the audit table is append-only for the application.
- `deploy/backup/backup.sh` and `restore-test.md`: nightly encrypted off-site backup and the monthly restore test.
- `docker-compose.yml`: PostgreSQL with its password in a Docker secret, and ClamAV.

## Important security note

This is a university project, not a certified medical system. Test only systems and environments you are authorized to test, and never use real patient data.
