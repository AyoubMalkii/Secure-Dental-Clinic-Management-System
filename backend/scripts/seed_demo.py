"""Local demo only: wipes the development database and fills it with invented staff and patients.

Run from backend: python scripts/seed_demo.py   (or "Seed demo data" in VS Code's Run and Debug).
Refuses to run in production. Every account uses the same demo password, printed at the end.
"""
import sys
from datetime import date
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import get_settings
from app.database import Base, SessionLocal, engine, initialize_schema
from app.models import Patient, Role, User
from app.security import hash_password

if get_settings().is_production: raise SystemExit("seed_demo.py is for local development only")
PASSWORD = "Lavender-Orbit-Canyon-42"
Base.metadata.drop_all(bind=engine); initialize_schema()
with SessionLocal() as db:
    pw = hash_password(PASSWORD)
    staff = {e: User(email=e, password_hash=pw, role=r) for e, r in [
        ("admin@clinic.test", Role.ADMIN), ("dr.mansour@clinic.test", Role.DENTIST), ("dr.jebali@clinic.test", Role.DENTIST),
        ("sara@clinic.test", Role.RECEPTIONIST), ("attacker.leila@clinic.test", Role.RECEPTIONIST)]}
    db.add_all(staff.values()); db.commit()
    db.add_all([
        Patient(full_name="Nour Ben Salem", date_of_birth=date(1988, 3, 14), phone="+216 20 111 222", medical_summary="Hypertension",
                allergies="Penicillin", assigned_dentist_id=staff["dr.mansour@clinic.test"].id),
        Patient(full_name="Karim Trabelsi", date_of_birth=date(1975, 9, 2), phone="+216 22 333 444", assigned_dentist_id=staff["dr.jebali@clinic.test"].id),
        Patient(full_name="Amal Gharbi", date_of_birth=date(1999, 12, 21), phone="+216 98 765 432", assigned_dentist_id=staff["dr.mansour@clinic.test"].id)])
    db.commit()
print("Demo data ready. Accounts:", ", ".join(staff), f"\nPassword for all: {PASSWORD}")
