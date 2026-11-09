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
