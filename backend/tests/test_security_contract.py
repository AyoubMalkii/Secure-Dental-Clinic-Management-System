"""Security contract evidence for Deliverable 4. Run: pytest -q backend/tests."""
from datetime import datetime, timezone
import pytest
from fastapi.testclient import TestClient
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Patient, Role, User
from app.security import hash_password


@pytest.fixture(scope='module', autouse=True)
def isolated_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        admin=User(email='admin@example.test',password_hash=hash_password('CorrectHorseBattery1'),role=Role.ADMIN)
        dentist_a=User(email='dentist.a@example.test',password_hash=hash_password('CorrectHorseBattery1'),role=Role.DENTIST)
        dentist_b=User(email='dentist.b@example.test',password_hash=hash_password('CorrectHorseBattery1'),role=Role.DENTIST)
        receptionist=User(email='reception@example.test',password_hash=hash_password('CorrectHorseBattery1'),role=Role.RECEPTIONIST)
        db.add_all([admin,dentist_a,dentist_b,receptionist]); db.commit()
        db.add(Patient(full_name='Assigned Patient',assigned_dentist_id=dentist_a.id)); db.commit()
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client():
    with TestClient(app) as result: yield result


def token(client, email):
    response=client.post('/api/v1/auth/token',data={'username':email,'password':'CorrectHorseBattery1'})
    assert response.status_code == 200
    return response.json()['access_token']


def headers(client, email): return {'Authorization':f'Bearer {token(client,email)}'}


def test_protected_routes_require_authentication(client):
    assert client.get('/api/v1/patients/1').status_code == 401
    assert client.get('/api/v1/admin/staff').status_code == 401


def test_admin_route_rejects_receptionist(client):
    assert client.get('/api/v1/admin/staff',headers=headers(client,'reception@example.test')).status_code == 403


def test_record_scope_rejects_unassigned_dentist(client):
    assert client.get('/api/v1/patients/1',headers=headers(client,'dentist.b@example.test')).status_code == 403


def test_assigned_dentist_can_read_patient(client):
    response=client.get('/api/v1/patients/1',headers=headers(client,'dentist.a@example.test'))
    assert response.status_code == 200 and response.json()['full_name'] == 'Assigned Patient'


def test_receptionist_sees_basic_patient_details_not_clinical_history(client):
    auth=headers(client,'reception@example.test')
    assert client.get('/api/v1/patients/1/basic',headers=auth).status_code == 200
    assert client.get('/api/v1/patients/1',headers=auth).status_code == 403


def test_fifth_failed_login_locks_account(client):
    for _ in range(5): assert client.post('/api/v1/auth/token',data={'username':'reception@example.test','password':'wrong-password'}).status_code == 401
    assert client.post('/api/v1/auth/token',data={'username':'reception@example.test','password':'CorrectHorseBattery1'}).status_code == 429


def test_logout_invalidates_token(client):
    auth=headers(client,'admin@example.test')
    assert client.post('/api/v1/auth/logout',headers=auth).status_code == 204
    assert client.get('/api/v1/admin/staff',headers=auth).status_code == 401


def test_appointment_conflict_is_rejected(client):
    auth=headers(client,'reception@example.test')
    with SessionLocal() as db:
        dentist=db.query(User).filter(User.email=='dentist.a@example.test').first()
        starts_at=datetime(2027,1,5,9,0,tzinfo=timezone.utc).isoformat()
    first=client.post('/api/v1/appointments',headers=auth,json={'patient_id':1,'dentist_id':dentist.id,'starts_at':starts_at})
    second=client.post('/api/v1/appointments',headers=auth,json={'patient_id':1,'dentist_id':dentist.id,'starts_at':starts_at})
    assert first.status_code == 201 and second.status_code == 409
