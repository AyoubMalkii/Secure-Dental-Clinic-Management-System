"""Patient profile, clinical data, treatment records and prescriptions (FR-02, FR-03, FR-07, FR-08, FR-10, FR-11).

Every patient-scoped route goes through PatientAccessPolicy (TB-03, D5 Key Decision 1).
"""
from datetime import date, datetime, time, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session
from ..database import get_db
from ..dependencies import current_user, require_roles
from ..models import Appointment, Patient, Prescription, Role, TreatmentRecord, User
from ..policies import PatientAccessPolicy, get_patient_or_404
from ..schemas import (MAX_ID, AppointmentStatus, PathId, PatientBasicUpdate, PatientClinicalUpdate, PatientCreate, PrescriptionCreate,
                       PrescriptionUpdate, TreatmentRecordCreate, TreatmentRecordUpdate)
from ..services.audit import record_event

router = APIRouter(prefix="/api/v1", tags=["patients"], dependencies=[Depends(current_user)])

BASIC_FIELDS = ("full_name", "date_of_birth", "phone", "email")
CLINICAL_FIELDS = ("medical_summary", "allergies", "conditions")


def basic_view(patient: Patient) -> dict:
    return {"id": patient.id, **{field: getattr(patient, field) for field in BASIC_FIELDS}, "assigned_dentist_id": patient.assigned_dentist_id}


def changes_of(entity, changes: dict) -> tuple[str, str]:
    old = {key: str(getattr(entity, key)) for key in changes}
    return str(old), str({key: str(value) for key, value in changes.items()})


def require_dentist(db: Session, user_id: int) -> User:
    dentist = db.get(User, user_id)
    if not dentist or dentist.role != Role.DENTIST or not dentist.is_active: raise HTTPException(status_code=422, detail="dentist_id must be an active dentist")
    return dentist


# ---------- registration, search and basic profile ----------

@router.post("/patients", status_code=status.HTTP_201_CREATED)
def register_patient(payload: PatientCreate, user: User = Depends(require_roles(Role.RECEPTIONIST, Role.ADMIN)), db: Session = Depends(get_db)):
    if payload.assigned_dentist_id: require_dentist(db, payload.assigned_dentist_id)
    patient = Patient(**payload.model_dump()); db.add(patient); db.commit(); db.refresh(patient)
    record_event(db, user, "patient_registered", "patient", str(patient.id))
    return basic_view(patient)


@router.get("/patients/search")
def search_patients(user: User = Depends(require_roles(Role.RECEPTIONIST, Role.DENTIST, Role.ADMIN)), db: Session = Depends(get_db),
                    name: str | None = Query(default=None, min_length=2, max_length=100), appointment_date: date | None = None,
                    dentist_id: int | None = Query(default=None, gt=0, le=MAX_ID), appointment_status: AppointmentStatus | None = None):
    """FR-11: results are filtered by the access policy, then by the requested criteria."""
    policy = PatientAccessPolicy(db, user); query = policy.scope(db.query(Patient))
    if name:
        # Bound parameter, and LIKE metacharacters escaped so % and _ typed by the user match themselves (D6 2.1).
        literal = name.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = query.filter(Patient.full_name.ilike(f"%{literal}%", escape="\\"))
    appointment_filters = []
    if appointment_date:
        appointment_filters += [Appointment.starts_at >= datetime.combine(appointment_date, time.min, tzinfo=timezone.utc),
                                Appointment.starts_at <= datetime.combine(appointment_date, time.max, tzinfo=timezone.utc)]
    if dentist_id: appointment_filters.append(Appointment.dentist_id == dentist_id)
    if appointment_status: appointment_filters.append(Appointment.status == appointment_status)
    if appointment_filters: query = query.filter(Patient.id.in_(db.query(Appointment.patient_id).filter(*appointment_filters)))
    patients = query.order_by(Patient.full_name).limit(50).all()
    results = []
    for patient in patients:
        appointments = db.query(Appointment).filter(Appointment.patient_id == patient.id)
        if user.role == Role.DENTIST: appointments = appointments.filter(Appointment.dentist_id == user.id)
        results.append({**basic_view(patient), "appointments": [
            {"id": a.id, "starts_at": a.starts_at, "duration_minutes": a.duration_minutes, "dentist_id": a.dentist_id, "status": a.status}
            for a in appointments.order_by(Appointment.starts_at).all()]})
    # The search terms themselves are not stored, only how many records were returned.
    record_event(db, user, "patient_search", "patient", "search", new_value=f"{len(results)} results")
    return results


@router.get("/patients/{patient_id}/basic")
def patient_basic(patient_id: PathId, request: Request, db: Session = Depends(get_db)):
    user = request.state.user; patient = get_patient_or_404(db, patient_id); policy = PatientAccessPolicy(db, user)
    policy.require(policy.can_view_basic(patient), patient, "view_basic")
    record_event(db, user, "patient_basic_view", "patient", str(patient.id))
    return basic_view(patient)


@router.patch("/patients/{patient_id}/basic")
def update_patient_basic(patient_id: PathId, payload: PatientBasicUpdate, request: Request, db: Session = Depends(get_db)):
    user = request.state.user; patient = get_patient_or_404(db, patient_id); policy = PatientAccessPolicy(db, user)
    policy.require(policy.can_edit_basic(patient), patient, "edit_basic")
    changes = payload.model_dump(exclude_unset=True)
    if not changes: raise HTTPException(status_code=422, detail="Nothing to update")
    if "full_name" in changes and not changes["full_name"]: raise HTTPException(status_code=422, detail="full_name cannot be empty")
    old, new = changes_of(patient, changes)
    for key, value in changes.items(): setattr(patient, key, value)
    db.commit(); record_event(db, user, "patient_basic_updated", "patient", str(patient.id), old, new)
    return basic_view(patient)


# ---------- clinical data (assigned dentist only) ----------

def clinical_view(patient: Patient) -> dict:
    return {**basic_view(patient), **{field: getattr(patient, field) for field in CLINICAL_FIELDS}}


@router.get("/patients/{patient_id}")
@router.get("/patients/{patient_id}/clinical")
def patient_clinical(patient_id: PathId, request: Request, db: Session = Depends(get_db)):
    user = request.state.user; patient = get_patient_or_404(db, patient_id); policy = PatientAccessPolicy(db, user)
    policy.require(policy.can_view_clinical(patient), patient, "view_clinical")
    record_event(db, user, "patient_record_view", "patient", str(patient.id))
    return clinical_view(patient)


@router.patch("/patients/{patient_id}/clinical")
def update_patient_clinical(patient_id: PathId, payload: PatientClinicalUpdate, request: Request, db: Session = Depends(get_db)):
    user = request.state.user; patient = get_patient_or_404(db, patient_id); policy = PatientAccessPolicy(db, user)
    policy.require(policy.can_edit_clinical(patient), patient, "edit_clinical")
    changes = payload.model_dump(exclude_unset=True)
    if not changes: raise HTTPException(status_code=422, detail="Nothing to update")
    old, new = changes_of(patient, changes)
    for key, value in changes.items(): setattr(patient, key, value)
    db.commit(); record_event(db, user, "patient_clinical_updated", "patient", str(patient.id), old, new)
    return clinical_view(patient)


# ---------- treatment records and clinical history (FR-07, FR-10) ----------

def record_view(record: TreatmentRecord) -> dict:
    return {"id": record.id, "patient_id": record.patient_id, "dentist_id": record.dentist_id, "visit_date": record.visit_date,
            "examination": record.examination, "diagnosis": record.diagnosis, "treatment": record.treatment, "notes": record.notes,
            "updated_at": record.updated_at}


@router.get("/patients/{patient_id}/treatment-records")
def clinical_history(patient_id: PathId, request: Request, db: Session = Depends(get_db)):
    user = request.state.user; patient = get_patient_or_404(db, patient_id); policy = PatientAccessPolicy(db, user)
    policy.require(policy.can_view_clinical(patient), patient, "view_history")
    records = db.query(TreatmentRecord).filter(TreatmentRecord.patient_id == patient.id).order_by(TreatmentRecord.visit_date.desc()).all()
    record_event(db, user, "clinical_history_view", "patient", str(patient.id))
    return [record_view(record) for record in records]


@router.post("/patients/{patient_id}/treatment-records", status_code=status.HTTP_201_CREATED)
def create_treatment_record(patient_id: PathId, payload: TreatmentRecordCreate, request: Request, db: Session = Depends(get_db)):
    user = request.state.user; patient = get_patient_or_404(db, patient_id); policy = PatientAccessPolicy(db, user)
    policy.require(policy.can_edit_clinical(patient), patient, "create_treatment_record")
    if payload.visit_date > date.today(): raise HTTPException(status_code=422, detail="visit_date cannot be in the future")
    record = TreatmentRecord(patient_id=patient.id, dentist_id=user.id, **payload.model_dump()); db.add(record); db.commit(); db.refresh(record)
    record_event(db, user, "treatment_record_created", "treatment_record", str(record.id), new_value=f"patient {patient.id}")
    return record_view(record)


def get_record_for(db: Session, user: User, record_id: int, action: str) -> TreatmentRecord:
    record = db.get(TreatmentRecord, record_id)
    if not record: raise HTTPException(status_code=404, detail="Treatment record not found")
    patient = get_patient_or_404(db, record.patient_id); policy = PatientAccessPolicy(db, user)
    policy.require(policy.can_edit_clinical(patient), patient, action)
    return record


@router.patch("/treatment-records/{record_id}")
def update_treatment_record(record_id: PathId, payload: TreatmentRecordUpdate, request: Request, db: Session = Depends(get_db)):
    user = request.state.user; record = get_record_for(db, user, record_id, "edit_treatment_record")
    changes = payload.model_dump(exclude_unset=True)
    if not changes: raise HTTPException(status_code=422, detail="Nothing to update")
    old, new = changes_of(record, changes)
    for key, value in changes.items(): setattr(record, key, value)
    record.updated_at = datetime.now(timezone.utc); db.commit()
    record_event(db, user, "treatment_record_updated", "treatment_record", str(record.id), old, new)
    return record_view(record)


# ---------- prescriptions (FR-08) ----------

def prescription_view(p: Prescription) -> dict:
    return {"id": p.id, "patient_id": p.patient_id, "treatment_record_id": p.treatment_record_id, "dentist_id": p.dentist_id,
            "medication": p.medication, "dosage": p.dosage, "instructions": p.instructions, "status": p.status, "issued_at": p.issued_at}


@router.get("/patients/{patient_id}/prescriptions")
def list_prescriptions(patient_id: PathId, request: Request, db: Session = Depends(get_db)):
    user = request.state.user; patient = get_patient_or_404(db, patient_id); policy = PatientAccessPolicy(db, user)
    policy.require(policy.can_view_clinical(patient), patient, "view_prescriptions")
    record_event(db, user, "clinical_history_view", "prescription", f"patient {patient.id}")
    return [prescription_view(p) for p in db.query(Prescription).filter(Prescription.patient_id == patient.id).order_by(Prescription.id.desc()).all()]


@router.post("/patients/{patient_id}/prescriptions", status_code=status.HTTP_201_CREATED)
def create_prescription(patient_id: PathId, payload: PrescriptionCreate, request: Request, db: Session = Depends(get_db)):
    user = request.state.user; patient = get_patient_or_404(db, patient_id); policy = PatientAccessPolicy(db, user)
    policy.require(policy.can_edit_clinical(patient), patient, "create_prescription")
    record = db.get(TreatmentRecord, payload.treatment_record_id)
    if not record or record.patient_id != patient.id: raise HTTPException(status_code=422, detail="treatment_record_id does not belong to this patient")
    prescription = Prescription(patient_id=patient.id, dentist_id=user.id, **payload.model_dump()); db.add(prescription); db.commit(); db.refresh(prescription)
    record_event(db, user, "prescription_created", "prescription", str(prescription.id), new_value=f"{prescription.medication} {prescription.dosage}")
    return prescription_view(prescription)


@router.patch("/prescriptions/{prescription_id}")
def update_prescription(prescription_id: PathId, payload: PrescriptionUpdate, request: Request, db: Session = Depends(get_db)):
    user = request.state.user; prescription = db.get(Prescription, prescription_id)
    if not prescription: raise HTTPException(status_code=404, detail="Prescription not found")
    patient = get_patient_or_404(db, prescription.patient_id); policy = PatientAccessPolicy(db, user)
    policy.require(policy.can_edit_clinical(patient), patient, "edit_prescription")
    if prescription.status == "cancelled": raise HTTPException(status_code=409, detail="Cancelled prescriptions cannot be changed")
    changes = payload.model_dump(exclude_unset=True)
    if not changes: raise HTTPException(status_code=422, detail="Nothing to update")
    old, new = changes_of(prescription, changes)
    for key, value in changes.items(): setattr(prescription, key, value)
    db.commit(); record_event(db, user, "prescription_updated", "prescription", str(prescription.id), old, new)
    return prescription_view(prescription)
