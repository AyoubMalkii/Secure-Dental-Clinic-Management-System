"""Security contract evidence for Deliverable 4 (EV-05). Run from the project root: pytest -q"""
from datetime import datetime, timedelta, timezone
from conftest import PASSWORD, auth, login, user_id


def next_slot(days=7, hour=9, minute=0):
    day = datetime.now(timezone.utc) + timedelta(days=days)
    return day.replace(hour=hour, minute=minute, second=0, microsecond=0)


def test_protected_routes_require_authentication(client):
    assert client.get('/api/v1/patients/1').status_code == 401
    assert client.get('/api/v1/admin/staff').status_code == 401


def test_admin_route_rejects_receptionist(client):
    assert client.get('/api/v1/admin/staff',headers=auth(client,'reception@example.test')).status_code == 403


def test_record_scope_rejects_unassigned_dentist(client):
    assert client.get('/api/v1/patients/1',headers=auth(client,'dentist.b@example.test')).status_code == 403


def test_assigned_dentist_can_read_patient(client):
    response=client.get('/api/v1/patients/1',headers=auth(client,'dentist.a@example.test'))
    assert response.status_code == 200 and response.json()['full_name'] == 'Assigned Patient'


def test_receptionist_sees_basic_patient_details_not_clinical_history(client):
    headers=auth(client,'reception@example.test')
    basic=client.get('/api/v1/patients/1/basic',headers=headers)
    assert basic.status_code == 200 and 'medical_summary' not in basic.json()
    assert client.get('/api/v1/patients/1',headers=headers).status_code == 403


def test_fifth_failed_login_locks_account(client):
    for _ in range(5): assert login(client,'reception@example.test','wrong-password').status_code == 401
    assert login(client,'reception@example.test',PASSWORD).status_code == 429


def test_logout_invalidates_token(client):
    headers=auth(client,'admin@example.test')
    assert client.post('/api/v1/auth/logout',headers=headers).status_code == 204
    assert client.get('/api/v1/admin/staff',headers=headers).status_code == 401


def test_appointment_conflict_is_rejected(client):
    headers=auth(client,'reception@example.test'); body={'patient_id':1,'dentist_id':user_id('dentist.a@example.test'),'starts_at':next_slot().isoformat()}
    first=client.post('/api/v1/appointments',headers=headers,json=body)
    second=client.post('/api/v1/appointments',headers=headers,json=body)
    assert first.status_code == 201 and second.status_code == 409
