"""Run from backend: python scripts/create_admin.py admin@example.com 'long-password'."""
import sys
from app.database import SessionLocal,initialize_schema
from app.models import Role,User
from app.security import hash_password
if len(sys.argv)!=3: raise SystemExit("Usage: python scripts/create_admin.py EMAIL PASSWORD")
email,password=sys.argv[1:]
if len(password)<14: raise SystemExit("Use a password of at least 14 characters")
initialize_schema()
with SessionLocal() as db:
    if db.query(User).filter(User.email==email).first(): raise SystemExit("User already exists")
    db.add(User(email=email,password_hash=hash_password(password),role=Role.ADMIN)); db.commit()
print("Admin account created.")
