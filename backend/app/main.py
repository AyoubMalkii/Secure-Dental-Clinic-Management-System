from datetime import datetime, timedelta, timezone
from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from .config import get_settings
from .database import get_db, initialize_schema
from .dependencies import current_user, require_patient_read, require_roles
from jose import JWTError, jwt
from .models import Appointment, Patient, RevokedToken, Role, User
from .schemas import AppointmentCreate, AppointmentUpdate, PatientCreate, StaffCreate
from .security import create_access_token, hash_password, verify_password
from .services.audit import record_event

settings = get_settings()
app = FastAPI(title="OralCare Secure API", version="0.2.0", docs_url="/docs" if settings.environment != "production" else None)
app.add_middleware(CORSMiddleware, allow_origins=[x.strip() for x in settings.cors_origins.split(',')], allow_credentials=True, allow_methods=['GET','POST','PATCH'], allow_headers=['Authorization','Content-Type'])

@app.middleware('http')
async def headers(request: Request, call_next):
    response: Response = await call_next(request)
    response.headers.update({'X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer','Cache-Control':'no-store'})
    return response

@app.on_event('startup')
def start(): initialize_schema()

@app.get('/api/v1/health')
def health(): return {'status':'ok'}

@app.get('/api/v1/me')
def me(user: User = Depends(current_user)): return {'id':user.id,'email':user.email,'role':user.role}

@app.get('/api/v1/admin/staff')
def staff(user: User = Depends(require_roles(Role.ADMIN)), db: Session = Depends(get_db)):
    record_event(db,user,'staff_accounts_list','user','all')
    return [{'id':x.id,'email':x.email,'role':x.role,'is_active':x.is_active} for x in db.query(User).all()]

@app.post('/api/v1/admin/staff', status_code=status.HTTP_201_CREATED)
def create_staff(payload: StaffCreate, user: User = Depends(require_roles(Role.ADMIN)), db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email).first(): raise HTTPException(status_code=409,detail='Account already exists')
    account=User(email=payload.email,password_hash=hash_password(payload.password),role=payload.role); db.add(account); db.commit(); db.refresh(account)
    record_event(db,user,'staff_account_created','user',str(account.id)); return {'id':account.id,'email':account.email,'role':account.role}

@app.patch('/api/v1/admin/staff/{staff_id}/deactivate')
def deactivate_staff(staff_id: int, user: User = Depends(require_roles(Role.ADMIN)), db: Session = Depends(get_db)):
    account=db.get(User,staff_id)
    if not account: raise HTTPException(status_code=404,detail='Staff account not found')
    account.is_active=False; db.commit(); record_event(db,user,'staff_account_deactivated','user',str(account.id),'active','inactive'); return {'id':account.id,'is_active':False}

@app.post('/api/v1/auth/token')
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user=db.query(User).filter(User.email == form.username,User.is_active.is_(True)).first(); now=datetime.utcnow()
    if user and user.locked_until and user.locked_until > now: raise HTTPException(status_code=429,detail='Account temporarily locked')
    if not user or not verify_password(form.password,user.password_hash):
        if user:
            user.failed_login_count += 1
            if user.failed_login_count >= 5: user.locked_until=now+timedelta(minutes=15); user.failed_login_count=0
            db.commit(); record_event(db,user,'login_failed','user',str(user.id))
        raise HTTPException(status_code=401,detail='Invalid email or password',headers={'WWW-Authenticate':'Bearer'})
    user.failed_login_count=0; user.locked_until=None; db.commit(); record_event(db,user,'login','user',str(user.id)); return {'access_token':create_access_token(user.email),'token_type':'bearer'}

@app.post('/api/v1/auth/logout', status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    token=request.headers.get('Authorization','').removeprefix('Bearer ').strip()
    try:
        payload=jwt.decode(token,settings.jwt_secret,algorithms=[settings.jwt_algorithm]); token_id=payload['jti']; expiry=datetime.fromtimestamp(payload['exp'],tz=timezone.utc)
    except (JWTError, KeyError, TypeError): raise HTTPException(status_code=401,detail='Invalid authentication credentials')
    db.add(RevokedToken(token_id=token_id,expires_at=expiry)); db.commit(); record_event(db,user,'logout','user',str(user.id)); return Response(status_code=status.HTTP_204_NO_CONTENT)

@app.post('/api/v1/patients', status_code=status.HTTP_201_CREATED)
def register_patient(payload: PatientCreate, user: User = Depends(require_roles(Role.RECEPTIONIST,Role.ADMIN)), db: Session = Depends(get_db)):
    patient=Patient(**payload.model_dump()); db.add(patient); db.commit(); db.refresh(patient); record_event(db,user,'patient_registered','patient',str(patient.id)); return {'id':patient.id,'full_name':patient.full_name}

@app.get('/api/v1/patients/{patient_id}/basic')
def patient_basic(patient_id: int, user: User = Depends(require_roles(Role.RECEPTIONIST,Role.DENTIST,Role.ADMIN)), db: Session = Depends(get_db)):
    patient=db.get(Patient,patient_id)
    if not patient: raise HTTPException(status_code=404,detail='Patient not found')
    if user.role == Role.DENTIST: require_patient_read(patient,user)
    record_event(db,user,'patient_basic_view','patient',str(patient.id)); return {'id':patient.id,'full_name':patient.full_name}

@app.post('/api/v1/appointments', status_code=status.HTTP_201_CREATED)
def create_appointment(payload: AppointmentCreate, user: User = Depends(require_roles(Role.RECEPTIONIST,Role.ADMIN)), db: Session = Depends(get_db)):
    if not db.get(Patient,payload.patient_id) or not db.get(User,payload.dentist_id): raise HTTPException(status_code=404,detail='Patient or dentist not found')
    if db.query(Appointment).filter(Appointment.dentist_id==payload.dentist_id,Appointment.starts_at==payload.starts_at,Appointment.status=='scheduled').first(): raise HTTPException(status_code=409,detail='Dentist is unavailable at this time')
    appointment=Appointment(**payload.model_dump()); db.add(appointment); db.commit(); db.refresh(appointment); record_event(db,user,'appointment_created','appointment',str(appointment.id),None,'scheduled'); return {'id':appointment.id,'status':appointment.status}

@app.patch('/api/v1/appointments/{appointment_id}')
def update_appointment(appointment_id: int, payload: AppointmentUpdate, user: User = Depends(require_roles(Role.RECEPTIONIST,Role.ADMIN)), db: Session = Depends(get_db)):
    appointment=db.get(Appointment,appointment_id)
    if not appointment: raise HTTPException(status_code=404,detail='Appointment not found')
    old=appointment.status; appointment.status=payload.status; db.commit(); record_event(db,user,'appointment_status_changed','appointment',str(appointment.id),old,payload.status); return {'id':appointment.id,'status':appointment.status}

@app.get('/api/v1/patients/{patient_id}')
def patient_detail(patient_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    patient=db.get(Patient,patient_id)
    if not patient: raise HTTPException(status_code=404,detail='Patient not found')
    require_patient_read(patient,user); record_event(db,user,'patient_record_view','patient',str(patient.id)); return {'id':patient.id,'full_name':patient.full_name,'medical_summary':patient.medical_summary}
