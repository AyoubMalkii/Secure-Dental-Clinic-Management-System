"""Run from backend: python scripts/create_admin.py admin@example.com 'long-password'.

Administrators can only be created here, on the server, never through the API (D5 permission matrix).
The administrator enrolls TOTP MFA at first sign-in before any administrator function is available.
"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.database import SessionLocal,initialize_schema
from app.models import Role,User
from app.security import hash_password,password_policy_error
if len(sys.argv)!=3: raise SystemExit("Usage: python scripts/create_admin.py EMAIL PASSWORD")
email,password=sys.argv[1].strip().lower(),sys.argv[2]
error=password_policy_error(password)
if error: raise SystemExit(error)
initialize_schema()
with SessionLocal() as db:
    if db.query(User).filter(User.email==email).first(): raise SystemExit("User already exists")
    db.add(User(email=email,password_hash=hash_password(password),role=Role.ADMIN)); db.commit()
print("Admin account created. Sign in and enroll MFA to unlock administrator functions.")
