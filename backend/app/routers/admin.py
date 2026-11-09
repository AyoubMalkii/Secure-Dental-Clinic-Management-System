"""Administrator functions behind TB-02: role check plus TOTP enrollment on the whole router (FR-01, FR-31, SR-04, SR-12)."""
from datetime import date, datetime, time, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session
from ..config import get_settings
from ..context import as_utc
from ..database import get_db
from ..dependencies import require_admin
from ..models import Appointment, AuditEvent, ReviewFlag, Role, User
from ..schemas import PathId, ReviewFlagUpdate, StaffCreate, StaffUpdate
from ..security import generate_temporary_password, hash_password, password_policy_error
from ..services.audit import record_event
from .auth import revoke_all_sessions

router = APIRouter(prefix="/api/v1/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def staff_view(account: User) -> dict:
    locked = bool(account.locked_until and as_utc(account.locked_until) > datetime.now(timezone.utc))
    return {"id": account.id, "email": account.email, "role": account.role, "is_active": account.is_active,
            "mfa_enabled": account.mfa_enabled, "locked": locked}


def get_staff(db: Session, staff_id: int) -> User:
    account = db.get(User, staff_id)
    if not account or account.role == Role.ADMIN: raise HTTPException(status_code=404, detail="Staff account not found")
    return account


@router.get("/staff")
def list_staff(request: Request, db: Session = Depends(get_db)):
    record_event(db, request.state.user, "staff_accounts_list", "user", "all")
    return [staff_view(account) for account in db.query(User).order_by(User.id).all()]


@router.post("/staff", status_code=status.HTTP_201_CREATED)
def create_staff(payload: StaffCreate, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower()
    if db.query(User).filter(User.email == email).first(): raise HTTPException(status_code=409, detail="Account already exists")
    error = password_policy_error(payload.password)
    if error: raise HTTPException(status_code=422, detail=error)
    # The administrator chooses an initial password, so the user must replace it at first sign-in (ASVS V6.4.1).
    account = User(email=email, password_hash=hash_password(payload.password), role=Role(payload.role), must_change_password=True,
                   temporary_password_expires_at=datetime.now(timezone.utc) + timedelta(hours=get_settings().temporary_password_hours))
    db.add(account); db.commit(); db.refresh(account)
    record_event(db, request.state.user, "staff_account_created", "user", str(account.id), new_value=f"{account.email} ({account.role.value})")
    return staff_view(account)


@router.patch("/staff/{staff_id}")
def update_staff(staff_id: PathId, payload: StaffUpdate, request: Request, db: Session = Depends(get_db)):
    account = get_staff(db, staff_id); changes = payload.model_dump(exclude_none=True)
    if "email" in changes:
        changes["email"] = changes["email"].lower()
        if db.query(User).filter(User.email == changes["email"], User.id != account.id).first(): raise HTTPException(status_code=409, detail="Account already exists")
    old = {key: str(getattr(account, key).value if key == "role" else getattr(account, key)) for key in changes}
    for key, value in changes.items(): setattr(account, key, Role(value) if key == "role" else value)
    if "role" in changes: revoke_all_sessions(db, account)  # a new role starts from a new session
    db.commit()
    record_event(db, request.state.user, "staff_account_updated", "user", str(account.id), str(old), str(changes))
    return staff_view(account)


@router.patch("/staff/{staff_id}/deactivate")
def deactivate_staff(staff_id: PathId, request: Request, db: Session = Depends(get_db)):
    account = get_staff(db, staff_id)
    account.is_active = False; db.commit(); revoke_all_sessions(db, account)
    record_event(db, request.state.user, "staff_account_deactivated", "user", str(account.id), "active", "inactive")
    return staff_view(account)


@router.post("/staff/{staff_id}/reset-password")
def reset_password(staff_id: PathId, request: Request, db: Session = Depends(get_db)):
    account = get_staff(db, staff_id); temporary = generate_temporary_password()
    account.password_hash = hash_password(temporary); account.must_change_password = True
    account.temporary_password_expires_at = datetime.now(timezone.utc) + timedelta(hours=get_settings().temporary_password_hours)
    account.failed_login_count = 0; account.locked_until = None
    revoke_all_sessions(db, account)
    record_event(db, request.state.user, "staff_password_reset", "user", str(account.id))
    # Shown once to the administrator and never stored in clear or logged.
    return {"id": account.id, "temporary_password": temporary, "expires_in_hours": get_settings().temporary_password_hours}


@router.post("/staff/{staff_id}/unlock")
def unlock_staff(staff_id: PathId, request: Request, db: Session = Depends(get_db)):
    account = get_staff(db, staff_id); account.locked_until = None; account.failed_login_count = 0; db.commit()
    record_event(db, request.state.user, "staff_account_unlocked", "user", str(account.id))
    return staff_view(account)


@router.get("/audit-events")
def audit_events(request: Request, limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)):
    record_event(db, request.state.user, "audit_log_view", "audit", "list")
    events = db.query(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit).all()
    return [{"id": e.id, "occurred_at": e.occurred_at, "actor_id": e.actor_id, "actor_role": e.actor_role, "action": e.action,
             "target_type": e.target_type, "target_id": e.target_id, "old_value": e.old_value, "new_value": e.new_value,
             "outcome": e.outcome, "request_id": e.request_id, "client_ip": e.client_ip} for e in events]


@router.get("/review-flags")
def review_flags(request: Request, db: Session = Depends(get_db)):
    record_event(db, request.state.user, "review_flags_view", "review_flag", "list")
    return [{"id": f.id, "user_id": f.user_id, "event_count": f.event_count, "status": f.status, "created_at": f.created_at}
            for f in db.query(ReviewFlag).order_by(ReviewFlag.id.desc()).all()]


@router.patch("/review-flags/{flag_id}")
def close_review_flag(flag_id: PathId, payload: ReviewFlagUpdate, request: Request, db: Session = Depends(get_db)):
    flag = db.get(ReviewFlag, flag_id)
    if not flag: raise HTTPException(status_code=404, detail="Review flag not found")
    old = flag.status; flag.status = payload.status; db.commit()
    record_event(db, request.state.user, "review_flag_updated", "review_flag", str(flag.id), old, flag.status)
    return {"id": flag.id, "status": flag.status}


@router.get("/statistics/appointments")
def appointment_statistics(request: Request, start: date, end: date, db: Session = Depends(get_db)):
    """FR-31: counts only, no patient-identifying data."""
    if end < start or (end - start).days > 366: raise HTTPException(status_code=422, detail="Invalid date range")
    since = datetime.combine(start, time.min, tzinfo=timezone.utc); until = datetime.combine(end, time.max, tzinfo=timezone.utc)
    window = db.query(Appointment).filter(Appointment.starts_at >= since, Appointment.starts_at <= until)
    by_status = dict(window.with_entities(Appointment.status, func.count()).group_by(Appointment.status).all())
    by_dentist = window.with_entities(Appointment.dentist_id, Appointment.status, func.count()).group_by(Appointment.dentist_id, Appointment.status).all()
    record_event(db, request.state.user, "statistics_view", "appointments", f"{start}..{end}")
    return {"start": start, "end": end, "by_status": by_status,
            "by_dentist": [{"dentist_id": dentist, "status": state, "count": count} for dentist, state, count in by_dentist]}
