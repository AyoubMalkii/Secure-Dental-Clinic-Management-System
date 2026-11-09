"""Test configuration: an isolated SQLite file and upload folder, set before the app is imported."""
import os
import shutil
import tempfile
from pathlib import Path

TEST_DIR = Path(tempfile.mkdtemp(prefix="oralcare-tests-"))
os.environ.update({
    "DATABASE_URL": f"sqlite:///{(TEST_DIR / 'test.db').as_posix()}",
    "UPLOAD_DIR": str(TEST_DIR / "uploads"),
    "ENVIRONMENT": "test",
    "JWT_SECRET": "test-secret-that-is-at-least-32-bytes-long",
    "COOKIE_SECURE": "false",          # the test client talks plain HTTP
    "BCRYPT_ROUNDS": "4",              # fast hashing for tests only
    "LOGIN_IP_LIMIT_PER_MINUTE": "1000",
    "CLAMAV_HOST": "",
    "REQUIRE_MALWARE_SCAN": "false",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Patient, Role, User  # noqa: E402
from app.security import hash_password, totp_code  # noqa: E402
from app.services import throttle  # noqa: E402

PASSWORD = "CorrectHorseBattery1"


@pytest.fixture(autouse=True)
def fresh_database():
    """Every test starts from the same known data: one admin, two dentists, one receptionist, one patient."""
    throttle.reset()
    Base.metadata.drop_all(bind=engine); Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        users = {
            "admin": User(email="admin@example.test", password_hash=hash_password(PASSWORD), role=Role.ADMIN),
            "dentist_a": User(email="dentist.a@example.test", password_hash=hash_password(PASSWORD), role=Role.DENTIST),
            "dentist_b": User(email="dentist.b@example.test", password_hash=hash_password(PASSWORD), role=Role.DENTIST),
            "reception": User(email="reception@example.test", password_hash=hash_password(PASSWORD), role=Role.RECEPTIONIST),
        }
        db.add_all(users.values()); db.commit()
        db.add(Patient(full_name="Assigned Patient", medical_summary="Penicillin allergy", assigned_dentist_id=users["dentist_a"].id)); db.commit()
    yield


@pytest.fixture()
def client():
    with TestClient(app) as result: yield result


def pytest_sessionfinish(session, exitstatus):
    engine.dispose(); shutil.rmtree(TEST_DIR, ignore_errors=True)


def login(client, email, password=PASSWORD, otp=None):
    data = {"username": email, "password": password}
    if otp: data["otp"] = otp
    return client.post("/api/v1/auth/token", data=data, headers={"X-Requested-With": "XMLHttpRequest"})


def auth(client, email, password=PASSWORD) -> dict:
    response = login(client, email, password); assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def enroll_admin_mfa(client) -> tuple[dict, str]:
    """Sign in as the administrator and complete TOTP enrollment; returns headers and the secret."""
    headers = auth(client, "admin@example.test")
    secret = client.post("/api/v1/auth/mfa/setup", headers=headers).json()["secret"]
    import time
    code = totp_code(secret, int(time.time() // 30))
    assert client.post("/api/v1/auth/mfa/verify", headers=headers, json={"code": code}).status_code == 200
    return headers, secret


def user_id(email) -> int:
    with SessionLocal() as db: return db.query(User).filter(User.email == email).first().id
