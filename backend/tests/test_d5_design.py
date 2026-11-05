"""Deliverable 5 evidence: one test per "How to Check" entry and per permission-matrix rule.

Run from the project root: pytest -q
"""
import io
import time
from datetime import date, datetime, timedelta, timezone
import pytest
from fastapi.routing import APIRoute
from PIL import Image
from jose import jwt
from conftest import PASSWORD, auth, enroll_admin_mfa, login, user_id
from app.config import get_settings
from app.database import SessionLocal
from app.main import PUBLIC_ROUTES, app
from app.models import AuditEvent, RefreshToken, ReviewFlag, User
from app.security import totp_code

REFRESH = {"X-Requested-With": "XMLHttpRequest"}


def slot(days=7, hour=9, minute=0):
    day = datetime.now(timezone.utc) + timedelta(days=days)
    return day.replace(hour=hour, minute=minute, second=0, microsecond=0)


def audit_actions(action):
    with SessionLocal() as db: return db.query(AuditEvent).filter(AuditEvent.action == action).all()


def png_bytes():
    out = io.BytesIO(); Image.new("RGB", (8, 8), "white").save(out, format="PNG"); return out.getvalue()


def book(client, headers, dentist_email="dentist.a@example.test", patient_id=1, **extra):
    body = {"patient_id": patient_id, "dentist_id": user_id(dentist_email), "starts_at": slot().isoformat(), **extra}
    return client.post("/api/v1/appointments", headers=headers, json=body)


# ---------------------------------------------------------------- 2.1 Authentication

def test_password_hash_is_bcrypt_and_never_plaintext():
    with SessionLocal() as db: stored = db.query(User).filter(User.email == "admin@example.test").first().password_hash
    assert stored.startswith("$2b$") and PASSWORD not in stored


@pytest.mark.parametrize("password", ["Short1234567", "Password123456", "oralcare-is-great", "a" * 65])
def test_weak_passwords_are_rejected(client, password):
    headers, _ = enroll_admin_mfa(client)
    response = client.post("/api/v1/admin/staff", headers=headers, json={"email": "new@example.test", "password": password, "role": "dentist"})
    assert response.status_code == 422 and password not in response.text


def test_unknown_email_gets_same_message_and_same_lockout(client):
    unknown = [login(client, "nobody@example.test", "whatever-password") for _ in range(5)]
    known = login(client, "reception@example.test", "wrong-password")
    assert all(r.status_code == 401 for r in unknown) and unknown[0].json() == known.json()
    assert login(client, "nobody@example.test", "whatever-password").status_code == 429


def test_lockout_is_recorded(client):
    for _ in range(5): login(client, "reception@example.test", "wrong-password")
    assert len(audit_actions("login_locked")) == 1 and audit_actions("login_failed")


def test_per_ip_login_rate_limit(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "login_ip_limit_per_minute", 3)
    codes = [login(client, "nobody@example.test", "x").status_code for _ in range(4)]
    assert codes[-1] == 429 and audit_actions("login_rate_limited")


def test_admin_functions_require_mfa_enrollment(client):
    headers = auth(client, "admin@example.test")
    assert client.get("/api/v1/admin/staff", headers=headers).status_code == 403
    headers, _ = enroll_admin_mfa(client)
    assert client.get("/api/v1/admin/staff", headers=headers).status_code == 200


def test_enrolled_admin_needs_a_fresh_totp_code(client):
    _, secret = enroll_admin_mfa(client)
    assert login(client, "admin@example.test").status_code == 401  # no code
    next_code = totp_code(secret, int(time.time() // 30) + 1)
    assert login(client, "admin@example.test", otp=next_code).status_code == 200
    assert login(client, "admin@example.test", otp=next_code).status_code == 401  # replay of the same code


def test_admin_password_reset_temporary_password_flow(client):
    headers, _ = enroll_admin_mfa(client)
    old_session = auth(client, "reception@example.test")
    reset = client.post(f"/api/v1/admin/staff/{user_id('reception@example.test')}/reset-password", headers=headers)
    temporary = reset.json()["temporary_password"]
    assert reset.status_code == 200 and temporary not in str([e.new_value for e in audit_actions("staff_password_reset")])
    assert client.get("/api/v1/patients/1/basic", headers=old_session).status_code == 401  # old sessions revoked
    temp_headers = auth(client, "reception@example.test", temporary)
    assert client.get("/api/v1/patients/1/basic", headers=temp_headers).status_code == 403  # must change first
    assert client.post("/api/v1/auth/change-password", headers=temp_headers, json={"current_password": "wrong", "new_password": "AnotherLongSecret42"}).status_code == 400
    assert client.post("/api/v1/auth/change-password", headers=temp_headers, json={"current_password": temporary, "new_password": "AnotherLongSecret42"}).status_code == 204
    assert login(client, "reception@example.test", temporary).status_code == 401  # temporary password works once
    assert client.get("/api/v1/patients/1/basic", headers=auth(client, "reception@example.test", "AnotherLongSecret42")).status_code == 200


def test_expired_temporary_password_is_refused(client):
    headers, _ = enroll_admin_mfa(client)
    temporary = client.post(f"/api/v1/admin/staff/{user_id('reception@example.test')}/reset-password", headers=headers).json()["temporary_password"]
    with SessionLocal() as db:
        db.query(User).filter(User.email == "reception@example.test").update({"temporary_password_expires_at": datetime.now(timezone.utc) - timedelta(minutes=1)}); db.commit()
    assert login(client, "reception@example.test", temporary).status_code == 401


# ---------------------------------------------------------------- 2.2 Sessions

def test_access_token_signed_with_none_or_other_key_is_rejected(client):
    claims = {"sub": "1", "jti": "x", "iat": int(time.time()), "exp": int(time.time()) + 600}
    forged = jwt.encode(claims, "another-key-that-is-long-enough-for-hs256", algorithm="HS256")
    assert client.get("/api/v1/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    unsigned = jwt.encode(claims, "", algorithm="HS256").rsplit(".", 1)[0] + "."
    assert client.get("/api/v1/me", headers={"Authorization": f"Bearer {unsigned}"}).status_code == 401


def test_refresh_cookie_flags_and_rotation(client):
    response = login(client, "reception@example.test")
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/" in cookie
    first = client.post("/api/v1/auth/refresh", headers=REFRESH)
    assert first.status_code == 200 and first.json()["access_token"] != response.json()["access_token"]


def test_reused_refresh_token_revokes_the_session_family(client):
    login(client, "reception@example.test"); name = get_settings().refresh_cookie_name
    stolen = client.cookies.get(name)
    assert client.post("/api/v1/auth/refresh", headers=REFRESH).status_code == 200
    client.cookies.set(name, stolen)
    assert client.post("/api/v1/auth/refresh", headers=REFRESH).status_code == 401
    assert audit_actions("refresh_token_reuse")
    with SessionLocal() as db: assert db.query(RefreshToken).filter(RefreshToken.revoked.is_(False)).count() == 0


def test_refresh_requires_csrf_header_and_allowed_origin(client):
    login(client, "reception@example.test")
    assert client.post("/api/v1/auth/refresh").status_code == 403
    assert client.post("/api/v1/auth/refresh", headers={**REFRESH, "Origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/v1/auth/refresh", headers={**REFRESH, "Origin": "http://localhost:5173"}).status_code == 200


def test_idle_and_absolute_session_limits(client):
    login(client, "reception@example.test")
    with SessionLocal() as db:
        db.query(RefreshToken).update({"last_used_at": datetime.now(timezone.utc) - timedelta(minutes=31)}); db.commit()
    assert client.post("/api/v1/auth/refresh", headers=REFRESH).status_code == 401
    login(client, "reception@example.test")
    with SessionLocal() as db:
        db.query(RefreshToken).filter(RefreshToken.revoked.is_(False)).update({"session_started_at": datetime.now(timezone.utc) - timedelta(hours=11)}); db.commit()
    assert client.post("/api/v1/auth/refresh", headers=REFRESH).status_code == 401


def test_logout_revokes_access_and_refresh_tokens(client):
    response = login(client, "reception@example.test"); headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    name = get_settings().refresh_cookie_name; cookie = client.cookies.get(name)
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/v1/me", headers=headers).status_code == 401
    client.cookies.set(name, cookie)
    assert client.post("/api/v1/auth/refresh", headers=REFRESH).status_code == 401


def test_deactivated_user_is_rejected_immediately(client):
    admin, _ = enroll_admin_mfa(client); reception = auth(client, "reception@example.test")
    assert client.patch(f"/api/v1/admin/staff/{user_id('reception@example.test')}/deactivate", headers=admin).status_code == 200
    assert client.get("/api/v1/patients/1/basic", headers=reception).status_code == 401
    assert login(client, "reception@example.test").status_code == 401


# ---------------------------------------------------------------- 2.3 Access control

def test_every_non_public_route_requires_authentication(client):
    for route in app.routes:
        if not isinstance(route, APIRoute) or route.path in PUBLIC_ROUTES: continue
        path = route.path.replace("{", "").replace("}", "")
        path = "/".join("1" if part.endswith("_id") else part for part in path.split("/"))
        method = sorted(route.methods)[0]
        assert client.request(method, path).status_code == 401, f"{method} {route.path}"


def test_role_in_request_body_is_ignored(client):
    headers = auth(client, "reception@example.test")
    response = client.post("/api/v1/patients", headers=headers, json={"full_name": "New Patient", "role": "admin"})
    assert response.status_code == 422


def test_administrator_cannot_read_clinical_data(client):
    headers, _ = enroll_admin_mfa(client)
    assert client.get("/api/v1/patients/1/basic", headers=headers).status_code == 200
    assert client.get("/api/v1/patients/1/clinical", headers=headers).status_code == 403
    assert client.get("/api/v1/patients/1/treatment-records", headers=headers).status_code == 403


def test_denied_access_is_logged(client):
    client.get("/api/v1/patients/1/clinical", headers=auth(client, "dentist.b@example.test"))
    denied = audit_actions("access_denied")
    assert denied and denied[0].outcome == "denied" and denied[0].request_id


def test_dentist_gains_access_through_an_appointment(client):
    reception = auth(client, "reception@example.test"); dentist_b = auth(client, "dentist.b@example.test")
    assert client.get("/api/v1/patients/1/basic", headers=dentist_b).status_code == 403
    assert book(client, reception, "dentist.b@example.test").status_code == 201
    assert client.get("/api/v1/patients/1/clinical", headers=dentist_b).status_code == 200


def test_clinical_records_and_prescriptions_are_assigned_dentist_only(client):
    dentist_a = auth(client, "dentist.a@example.test"); dentist_b = auth(client, "dentist.b@example.test"); reception = auth(client, "reception@example.test")
    record = client.post("/api/v1/patients/1/treatment-records", headers=dentist_a, json={"visit_date": str(date.today()), "diagnosis": "Caries 36"})
    assert record.status_code == 201
    record_id = record.json()["id"]
    prescription = client.post("/api/v1/patients/1/prescriptions", headers=dentist_a, json={"treatment_record_id": record_id, "medication": "Amoxicillin", "dosage": "500 mg"})
    assert prescription.status_code == 201
    for headers in (dentist_b, reception):
        assert client.post("/api/v1/patients/1/treatment-records", headers=headers, json={"visit_date": str(date.today())}).status_code == 403
        assert client.patch(f"/api/v1/treatment-records/{record_id}", headers=headers, json={"diagnosis": "x"}).status_code == 403
        assert client.get("/api/v1/patients/1/prescriptions", headers=headers).status_code == 403
        assert client.patch(f"/api/v1/prescriptions/{prescription.json()['id']}", headers=headers, json={"status": "cancelled"}).status_code == 403


def test_clinical_change_records_old_and_new_values(client):
    dentist_a = auth(client, "dentist.a@example.test")
    assert client.patch("/api/v1/patients/1/clinical", headers=dentist_a, json={"allergies": "Latex"}).status_code == 200
    event = audit_actions("patient_clinical_updated")[0]
    assert "None" in event.old_value and "Latex" in event.new_value and event.actor_role == "dentist"


def test_search_is_filtered_by_the_access_policy(client):
    reception = auth(client, "reception@example.test")
    client.post("/api/v1/patients", headers=reception, json={"full_name": "Other Patient"})
    assert len(client.get("/api/v1/patients/search", headers=reception).json()) == 2
    results = client.get("/api/v1/patients/search", headers=auth(client, "dentist.a@example.test")).json()
    assert [p["full_name"] for p in results] == ["Assigned Patient"]
    assert client.get("/api/v1/patients/search", params={"name": "' OR 1=1--"}, headers=reception).json() == []


def test_snooping_threshold_creates_one_review_flag(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "snooping_threshold_per_hour", 5)
    reception = auth(client, "reception@example.test")
    for _ in range(8): client.get("/api/v1/patients/1/basic", headers=reception)
    with SessionLocal() as db: assert db.query(ReviewFlag).count() == 1
    admin, _ = enroll_admin_mfa(client)
    assert client.get("/api/v1/admin/review-flags", headers=admin).json()[0]["user_id"] == user_id("reception@example.test")


# ---------------------------------------------------------------- 2.4 Input and output

def test_unknown_fields_and_bad_types_are_rejected_without_echoing_input(client):
    headers = auth(client, "reception@example.test")
    response = client.post("/api/v1/appointments", headers=headers, json={"patient_id": "abc", "dentist_id": 1, "starts_at": slot().isoformat()})
    assert response.status_code == 422 and "abc" not in response.text and response.json()["request_id"]


def test_appointment_must_be_future_and_with_an_active_dentist(client):
    headers = auth(client, "reception@example.test")
    assert book(client, headers, starts_at=(datetime.now(timezone.utc) - timedelta(days=1)).isoformat()).status_code == 422
    assert book(client, headers, "reception@example.test").status_code == 422


def test_overlapping_appointment_is_rejected(client):
    headers = auth(client, "reception@example.test")
    assert book(client, headers, starts_at=slot(hour=9).isoformat(), duration_minutes=30).status_code == 201
    assert book(client, headers, starts_at=slot(hour=9, minute=15).isoformat()).status_code == 409
    assert book(client, headers, starts_at=slot(hour=9, minute=30).isoformat()).status_code == 201


def test_reschedule_and_no_show_are_audited_and_final(client):
    headers = auth(client, "reception@example.test"); appointment = book(client, headers).json()
    moved = client.patch(f"/api/v1/appointments/{appointment['id']}", headers=headers, json={"starts_at": slot(hour=11).isoformat()})
    assert moved.status_code == 200
    event = audit_actions("appointment_updated")[0]
    assert event.actor_role == "receptionist" and "starts_at" in event.old_value and "11:00" in event.new_value
    assert client.patch(f"/api/v1/appointments/{appointment['id']}", headers=headers, json={"status": "no_show"}).status_code == 200
    assert client.patch(f"/api/v1/appointments/{appointment['id']}", headers=headers, json={"status": "scheduled"}).status_code == 409


def test_working_hours_are_enforced(client):
    dentist = auth(client, "dentist.a@example.test"); dentist_id = user_id("dentist.a@example.test"); day = slot()
    body = {"slots": [{"weekday": day.weekday(), "start_time": "08:00", "end_time": "12:00"}]}
    assert client.put(f"/api/v1/dentists/{dentist_id}/availability", headers=dentist, json=body).status_code == 200
    assert client.put(f"/api/v1/dentists/{user_id('dentist.b@example.test')}/availability", headers=dentist, json=body).status_code == 403
    reception = auth(client, "reception@example.test")
    assert book(client, reception, starts_at=slot(hour=13).isoformat()).status_code == 409
    assert book(client, reception, starts_at=slot(hour=10).isoformat()).status_code == 201


def test_security_headers_and_request_id(client):
    response = client.get("/api/v1/health")
    assert response.headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"
    assert response.headers["x-content-type-options"] == "nosniff" and response.headers["x-request-id"]


def upload(client, headers, name, data, patient_id=1):
    return client.post(f"/api/v1/patients/{patient_id}/documents", headers=headers, files={"file": (name, data)}, data={"category": "xray"})


def test_upload_rejects_renamed_html_wrong_type_and_oversized_files(client):
    headers = auth(client, "reception@example.test")
    assert upload(client, headers, "xray.pdf", b"<html><script>alert(1)</script></html>").status_code == 415
    assert upload(client, headers, "notes.html", b"<html></html>").status_code == 415
    assert upload(client, headers, "big.pdf", b"%PDF-" + b"0" * (10 * 1024 * 1024)).status_code == 413
    assert upload(client, headers, "macro.pdf", b"%PDF-1.7 /OpenAction /JavaScript (app.alert(1))").status_code == 422
    assert len(audit_actions("document_rejected")) == 4


def test_upload_stores_reencoded_image_and_downloads_only_through_the_policy(client):
    reception = auth(client, "reception@example.test")
    original = png_bytes() + b"<?php system($_GET['c']); ?>"
    created = upload(client, reception, "../../etc/x-ray.png", original)
    assert created.status_code == 201 and created.json()["original_name"] == "x-ray.png"
    document_id = created.json()["id"]
    assert client.get(f"/api/v1/documents/{document_id}", headers=reception).status_code == 403
    assert client.get(f"/api/v1/documents/{document_id}", headers=auth(client, "dentist.b@example.test")).status_code == 403
    download = client.get(f"/api/v1/documents/{document_id}", headers=auth(client, "dentist.a@example.test"))
    assert download.status_code == 200 and b"<?php" not in download.content
    assert download.headers["content-type"] == "image/png" and download.headers["content-disposition"].startswith("attachment")


def test_production_refuses_unscanned_uploads(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "require_malware_scan", True)
    assert upload(client, auth(client, "reception@example.test"), "scan.png", png_bytes()).status_code == 503


# ---------------------------------------------------------------- 2.5 Secrets and 2.6 Logging and errors

def test_production_refuses_default_secret():
    from app.config import Settings
    with pytest.raises(RuntimeError): Settings(environment="production", jwt_secret="development-only-change-me").validate_security()


def test_unexpected_errors_return_a_generic_message(client):
    @app.get("/api/v1/test-crash")
    def crash(): raise RuntimeError("database password=hunter2 leaked in stack trace")
    try:
        with __import__("fastapi.testclient").testclient.TestClient(app, raise_server_exceptions=False) as safe_client:
            response = safe_client.get("/api/v1/test-crash")
    finally:
        app.router.routes = [r for r in app.router.routes if getattr(r, "path", "") != "/api/v1/test-crash"]
    assert response.status_code == 500 and response.json()["detail"] == "An unexpected error occurred"
    assert "hunter2" not in response.text and "Traceback" not in response.text


def test_log_redaction_removes_secrets():
    from app.logging_config import redact
    line = redact("Authorization: Bearer abc.def.ghi password=hunter2 token: xyz")
    assert "hunter2" not in line and "abc.def.ghi" not in line and "xyz" not in line


def test_statistics_are_admin_only_and_contain_no_patient_data(client):
    reception = auth(client, "reception@example.test"); book(client, reception)
    params = {"start": str(date.today()), "end": str(date.today() + timedelta(days=30))}
    assert client.get("/api/v1/admin/statistics/appointments", headers=reception, params=params).status_code == 403
    admin, _ = enroll_admin_mfa(client)
    stats = client.get("/api/v1/admin/statistics/appointments", headers=admin, params=params)
    assert stats.json()["by_status"] == {"scheduled": 1} and "Assigned Patient" not in stats.text
