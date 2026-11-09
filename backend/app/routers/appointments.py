"""Appointments and dentist schedules (FR-04, FR-05, FR-06, FR-25)."""
from datetime import date, datetime, time, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session
from ..context import as_utc
from ..database import get_db
from ..dependencies import current_user, deny, require_roles
from ..models import Appointment, DentistAvailability, Patient, Role, User
from ..schemas import MAX_ID, AppointmentCreate, AppointmentStatus, AppointmentUpdate, AvailabilityUpdate, PathId
from ..services.audit import record_event
from .patients import require_dentist

router = APIRouter(prefix="/api/v1", tags=["appointments"], dependencies=[Depends(current_user)])
FRONT_DESK = (Role.RECEPTIONIST, Role.ADMIN)
FINAL_STATUSES = {"cancelled", "no_show", "completed"}


def appointment_view(a: Appointment, patient_name: str | None = None) -> dict:
    # The patient's name is basic-profile data that every role allowed to see this appointment may see.
    return {"id": a.id, "patient_id": a.patient_id, "patient_name": patient_name, "dentist_id": a.dentist_id, "starts_at": a.starts_at,
            "duration_minutes": a.duration_minutes, "status": a.status}


def check_slot(db: Session, dentist: User, starts_at: datetime, duration: int, ignore_id: int | None = None):
    """Reject a slot outside the dentist's working hours or overlapping another scheduled appointment.

    Runs inside the request's transaction after locking the dentist row, so two simultaneous
    bookings for the same dentist are serialised on PostgreSQL (D5 2.4, ASVS V2.3.3, V2.3.4).
    """
    db.query(User).filter(User.id == dentist.id).with_for_update().first()
    starts_at = as_utc(starts_at).astimezone(timezone.utc); ends_at = starts_at + timedelta(minutes=duration)
    slots = db.query(DentistAvailability).filter(DentistAvailability.dentist_id == dentist.id).all()
    if slots and not any(s.weekday == starts_at.weekday() and s.start_time <= starts_at.time() and ends_at.time() <= s.end_time
                         and ends_at.date() == starts_at.date() for s in slots):
        raise HTTPException(status_code=409, detail="Outside the dentist's working hours")
    nearby = db.query(Appointment).filter(Appointment.dentist_id == dentist.id, Appointment.status == "scheduled",
                                          Appointment.starts_at > starts_at - timedelta(minutes=240),
                                          Appointment.starts_at < ends_at)
    for other in nearby.all():
        if other.id == ignore_id: continue
        other_start = as_utc(other.starts_at)
        if other_start < ends_at and starts_at < other_start + timedelta(minutes=other.duration_minutes):
            raise HTTPException(status_code=409, detail="Dentist is unavailable at this time")


@router.post("/appointments", status_code=status.HTTP_201_CREATED)
def create_appointment(payload: AppointmentCreate, user: User = Depends(require_roles(*FRONT_DESK)), db: Session = Depends(get_db)):
    if not db.get(Patient, payload.patient_id): raise HTTPException(status_code=404, detail="Patient not found")
    dentist = require_dentist(db, payload.dentist_id)
    check_slot(db, dentist, payload.starts_at, payload.duration_minutes)
    appointment = Appointment(**payload.model_dump()); db.add(appointment); db.commit(); db.refresh(appointment)
    record_event(db, user, "appointment_created", "appointment", str(appointment.id), None,
                 f"scheduled {payload.starts_at.isoformat()} dentist {dentist.id} patient {payload.patient_id}")
    return appointment_view(appointment)


@router.patch("/appointments/{appointment_id}")
def update_appointment(appointment_id: PathId, payload: AppointmentUpdate, user: User = Depends(require_roles(*FRONT_DESK)), db: Session = Depends(get_db)):
    """FR-05 and FR-25: reschedule, cancel or record a no-show; every change records who, when and old/new values."""
    appointment = db.get(Appointment, appointment_id)
    if not appointment: raise HTTPException(status_code=404, detail="Appointment not found")
    if appointment.status in FINAL_STATUSES: raise HTTPException(status_code=409, detail=f"A {appointment.status} appointment cannot be changed")
    changes = payload.model_dump(exclude_none=True)
    if "starts_at" in changes or "duration_minutes" in changes:
        if changes.get("status", "scheduled") != "scheduled": raise HTTPException(status_code=422, detail="Reschedule and status change must be separate requests")
        check_slot(db, db.get(User, appointment.dentist_id), changes.get("starts_at", appointment.starts_at),
                   changes.get("duration_minutes", appointment.duration_minutes), ignore_id=appointment.id)
    old = {key: str(getattr(appointment, key)) for key in changes}
    for key, value in changes.items(): setattr(appointment, key, value)
    db.commit()
    record_event(db, user, "appointment_updated", "appointment", str(appointment.id), str(old), str({k: str(v) for k, v in changes.items()}))
    return appointment_view(appointment)


@router.get("/appointments")
def list_appointments(user: User = Depends(require_roles(Role.RECEPTIONIST, Role.DENTIST, Role.ADMIN)), db: Session = Depends(get_db),
                      day: date | None = None, dentist_id: int | None = Query(default=None, gt=0, le=MAX_ID), appointment_status: AppointmentStatus | None = None):
    """Front desk sees every appointment; a dentist sees only their own schedule (FR-06)."""
    query = db.query(Appointment)
    if user.role == Role.DENTIST: query = query.filter(Appointment.dentist_id == user.id)
    elif dentist_id: query = query.filter(Appointment.dentist_id == dentist_id)
    if day: query = query.filter(Appointment.starts_at >= datetime.combine(day, time.min, tzinfo=timezone.utc),
                                 Appointment.starts_at <= datetime.combine(day, time.max, tzinfo=timezone.utc))
    if appointment_status: query = query.filter(Appointment.status == appointment_status)
    appointments = query.order_by(Appointment.starts_at).limit(200).all()
    names = dict(db.query(Patient.id, Patient.full_name).filter(Patient.id.in_({a.patient_id for a in appointments})).all()) if appointments else {}
    return [appointment_view(a, names.get(a.patient_id)) for a in appointments]


# ---------- dentist availability (FR-06) ----------

@router.get("/dentists")
def list_dentists(user: User = Depends(require_roles(Role.RECEPTIONIST, Role.DENTIST, Role.ADMIN)), db: Session = Depends(get_db)):
    return [{"id": d.id, "email": d.email} for d in db.query(User).filter(User.role == Role.DENTIST, User.is_active.is_(True)).order_by(User.email).all()]


def availability_view(db: Session, dentist_id: int) -> list[dict]:
    slots = db.query(DentistAvailability).filter(DentistAvailability.dentist_id == dentist_id).order_by(DentistAvailability.weekday, DentistAvailability.start_time).all()
    return [{"weekday": s.weekday, "start_time": s.start_time, "end_time": s.end_time} for s in slots]


@router.get("/dentists/{dentist_id}/availability")
def get_availability(dentist_id: PathId, request: Request, db: Session = Depends(get_db)):
    user: User = request.state.user; require_dentist(db, dentist_id)
    if not (user.role in FRONT_DESK or user.id == dentist_id): deny(db, user, "availability", str(dentist_id))
    return availability_view(db, dentist_id)


@router.put("/dentists/{dentist_id}/availability")
def set_availability(dentist_id: PathId, payload: AvailabilityUpdate, request: Request, db: Session = Depends(get_db)):
    user: User = request.state.user; require_dentist(db, dentist_id)
    if not (user.role == Role.ADMIN or user.id == dentist_id): deny(db, user, "availability", str(dentist_id))
    old = availability_view(db, dentist_id)
    db.query(DentistAvailability).filter(DentistAvailability.dentist_id == dentist_id).delete()
    for slot in payload.slots: db.add(DentistAvailability(dentist_id=dentist_id, **slot.model_dump()))
    db.commit()
    new = availability_view(db, dentist_id)
    record_event(db, user, "availability_updated", "availability", str(dentist_id), str(old), str(new))
    return new
