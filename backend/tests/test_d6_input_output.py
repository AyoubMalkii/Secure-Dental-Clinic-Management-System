"""Deliverable 6 regression tests: the exact inputs from each exploit report, replayed after the fix.

Run from the project root: pytest -q
"""
from conftest import auth


# ---------------------------------------------------------------- 2.1 SQL injection

def test_sql_injection_in_search_is_treated_as_text(client):
    headers = auth(client, "reception@example.test")
    for payload in ("' OR '1'='1' --", "x' UNION SELECT id, email, password_hash, null, null, null FROM users --"):
        response = client.get("/api/v1/patients/search", params={"name": payload}, headers=headers)
        assert response.status_code == 200 and response.json() == []


def test_like_wildcards_match_literally(client):
    headers = auth(client, "reception@example.test")
    assert client.get("/api/v1/patients/search", params={"name": "%%"}, headers=headers).json() == []
    assert client.get("/api/v1/patients/search", params={"name": "_s"}, headers=headers).json() == []
    assert len(client.get("/api/v1/patients/search", params={"name": "Assigned"}, headers=headers).json()) == 1
    client.post("/api/v1/patients", headers=headers, json={"full_name": "Literal 100% Patient"})
    assert [p["full_name"] for p in client.get("/api/v1/patients/search", params={"name": "0%"}, headers=headers).json()] == ["Literal 100% Patient"]


# ---------------------------------------------------------------- 2.4 Malicious upload

import zlib  # noqa: E402

HIDDEN = b"<</Type/Catalog/OpenAction<</S/JavaScript/JS(app.alert('XSS from PDF'))>>>>"
HEX_ESCAPED_PDF = b"%PDF-1.7\n1 0 obj<</Type/Catalog/Open#41ction<</S/J#61vaScript/J#53(app.alert('XSS from PDF'))>>>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF"
FLATE_PDF = b"%PDF-1.7\n1 0 obj<</Type/ObjStm/N 1/First 0/Filter/FlateDecode>>stream\n" + zlib.compress(HIDDEN) + b"\nendstream\nendobj\n%%EOF"
BENIGN_PDF = b"%PDF-1.7\n1 0 obj<</Length 44/Filter/FlateDecode>>stream\n" + zlib.compress(b"BT /F1 12 Tf 72 712 Td (Lab results OK) Tj ET") + b"\nendstream\nendobj\n%%EOF"


def upload(client, headers, name, data):
    return client.post("/api/v1/patients/1/documents", headers=headers, files={"file": (name, data)}, data={"category": "medical_report"})


def test_pdf_javascript_hidden_by_name_escapes_is_rejected(client):
    response = upload(client, auth(client, "reception@example.test"), "lab-results.pdf", HEX_ESCAPED_PDF)
    assert response.status_code == 422 and "active content" in response.json()["detail"]


def test_pdf_javascript_hidden_in_compressed_stream_is_rejected(client):
    response = upload(client, auth(client, "reception@example.test"), "referral.pdf", FLATE_PDF)
    assert response.status_code == 422 and "active content" in response.json()["detail"]


def test_uninspectable_and_bomb_pdfs_are_rejected(client):
    headers = auth(client, "reception@example.test")
    assert upload(client, headers, "hex.pdf", b"%PDF-1.7\n1 0 obj<</Filter/ASCIIHexDecode>>stream\n2F4A53>\nendstream endobj").status_code == 422
    assert upload(client, headers, "locked.pdf", b"%PDF-1.7\ntrailer<</Encrypt 5 0 R>>").status_code == 422
    bomb = b"%PDF-1.7\n1 0 obj<</Filter/FlateDecode>>stream\n" + zlib.compress(b"\0" * (60 * 1024 * 1024)) + b"\nendstream endobj"
    assert upload(client, headers, "bomb.pdf", bomb).status_code == 422


def test_ordinary_compressed_pdf_is_still_accepted(client):
    assert upload(client, auth(client, "reception@example.test"), "report.pdf", BENIGN_PDF).status_code == 201


# ---------------------------------------------------------------- 2.5 CSRF

def test_cross_site_login_form_is_rejected(client):
    """Login CSRF: a hostile page auto-submits a form that signs the victim in as the attacker."""
    response = client.post("/api/v1/auth/token", headers={"Origin": "http://127.0.0.1:8899"},
                           data={"username": "reception@example.test", "password": "CorrectHorseBattery1"})
    assert response.status_code == 403 and "set-cookie" not in response.headers


def test_login_from_a_foreign_origin_is_rejected_even_with_the_header(client):
    response = client.post("/api/v1/auth/token", headers={"Origin": "http://127.0.0.1:8899", "X-Requested-With": "XMLHttpRequest"},
                           data={"username": "reception@example.test", "password": "CorrectHorseBattery1"})
    assert response.status_code == 403


def test_login_from_the_app_still_works(client):
    response = client.post("/api/v1/auth/token", headers={"Origin": "http://localhost:5173", "X-Requested-With": "XMLHttpRequest"},
                           data={"username": "reception@example.test", "password": "CorrectHorseBattery1"})
    assert response.status_code == 200


def test_cross_site_form_cannot_change_data(client):
    response = client.post("/api/v1/patients", headers={"Origin": "http://127.0.0.1:8899", "Content-Type": "text/plain"}, content=b'{"full_name":"CSRF Patient"}')
    assert response.status_code == 401


# ---------------------------------------------------------------- 1. Route inventory: every input bounded

import pytest  # noqa: E402

HUGE_ID = "99999999999999999999"


@pytest.mark.parametrize("path", [f"/api/v1/patients/{HUGE_ID}/basic", f"/api/v1/documents/{HUGE_ID}", f"/api/v1/patients/{HUGE_ID}/treatment-records",
                                  "/api/v1/patients/0/basic", "/api/v1/patients/-5/basic", f"/api/v1/appointments?dentist_id={HUGE_ID}",
                                  f"/api/v1/patients/search?dentist_id={HUGE_ID}"])
def test_out_of_range_ids_are_rejected_not_500(client, path):
    assert client.get(path, headers=auth(client, "reception@example.test")).status_code == 422


def test_out_of_range_id_in_a_body_is_rejected(client):
    body = {"patient_id": int(HUGE_ID), "dentist_id": 1, "starts_at": "2030-01-01T09:00:00Z"}
    assert client.post("/api/v1/appointments", headers=auth(client, "reception@example.test"), json=body).status_code == 422


@pytest.mark.parametrize("data", [{"username": "reception@example.test", "password": "A" * 200_000},
                                  {"username": "x" * 10_000, "password": "whatever"},
                                  {"username": "reception@example.test", "password": "CorrectHorseBattery1", "otp": "12345678901"},
                                  {"username": "reception@example.test", "password": ""}])
def test_sign_in_fields_are_bounded(client, data):
    response = client.post("/api/v1/auth/token", data=data, headers={"X-Requested-With": "XMLHttpRequest"})
    assert response.status_code == 422 and "A" * 100 not in response.text


def test_oversized_refresh_cookie_is_refused(client):
    from app.config import get_settings
    client.cookies.set(get_settings().refresh_cookie_name, "x" * 5000)
    assert client.post("/api/v1/auth/refresh", headers={"X-Requested-With": "XMLHttpRequest"}).status_code == 401
