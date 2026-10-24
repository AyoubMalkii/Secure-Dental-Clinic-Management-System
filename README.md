# OralCare Secure

React + FastAPI starter for the secure dental clinic platform.

## Run locally

1. Start PostgreSQL with `docker compose up -d database`, or keep the backend's SQLite development default.
2. In `backend`, create and activate a virtual environment, then run `pip install -r requirements.txt`.
3. Copy `.env.example` to `.env`, set a unique `JWT_SECRET`, then start the API: `uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload`.
4. In `frontend`, run `npm install` then `npm run dev`.

The frontend starts at `http://localhost:5173`; the API health endpoint is `http://localhost:8001/api/v1/health`.

Run the backend security evidence suite with `.venv\Scripts\python.exe -m pytest -q` after completing the backend setup.

## First administrator and sign-in

The application opens on a sign-in page. It does not let a user choose a role in the browser. Create the first administrator from the `backend` directory, choosing a unique password of at least 14 characters:

```powershell
..\.venv\Scripts\python.exe scripts\create_admin.py admin@clinic.example "replace-with-a-unique-password"
```

Sign in with that account. The authenticated `/api/v1/me` response determines the portal: administrator, receptionist, or dentist. An administrator can create receptionist and dentist accounts from **Staff accounts**.

## Role-based access

The app opens on a staff sign-in page. After authentication, the API returns the account role and the frontend shows the corresponding receptionist, dentist, or administrator workspace. Roles are enforced on the API for every protected request; changing a browser URL does not grant access.

## Important security note

This is a development starter, not a deployed medical system. Configure HTTPS, PostgreSQL credentials, secrets, backup encryption, audit database permissions, rate limits, secure uploads, and production logging before any shared deployment. Test only systems and environments you are authorized to test.
