import enum
from datetime import date, datetime, time, timezone
from sqlalchemy import Boolean, Date, DateTime, Enum, ForeignKey, Integer, String, Text, Time
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base


def utcnow(): return datetime.now(timezone.utc)


class Role(str,enum.Enum): ADMIN="admin"; DENTIST="dentist"; RECEPTIONIST="receptionist"


class User(Base):
    __tablename__="users"
    id:Mapped[int]=mapped_column(primary_key=True)
    email:Mapped[str]=mapped_column(String(255),unique=True,index=True)
    password_hash:Mapped[str]=mapped_column(String(255))
    role:Mapped[Role]=mapped_column(Enum(Role))
    is_active:Mapped[bool]=mapped_column(default=True)
    failed_login_count:Mapped[int]=mapped_column(Integer,default=0)
    locked_until:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    # Temporary password from an administrator reset (D5 2.1): single use, expires, must be changed.
    must_change_password:Mapped[bool]=mapped_column(Boolean,default=False)
    temporary_password_expires_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    # Every access token carries this number; raising it ends all sessions (deactivation, reset, password change).
    token_version:Mapped[int]=mapped_column(Integer,default=0)
    # TOTP MFA for administrators (D5 2.1).
    mfa_secret:Mapped[str|None]=mapped_column(String(64),nullable=True)
    mfa_enabled:Mapped[bool]=mapped_column(Boolean,default=False)
    mfa_last_step:Mapped[int|None]=mapped_column(Integer,nullable=True)


class Patient(Base):
    __tablename__="patients"
    id:Mapped[int]=mapped_column(primary_key=True)
    full_name:Mapped[str]=mapped_column(String(180),index=True)
    date_of_birth:Mapped[date|None]=mapped_column(Date,nullable=True)
    phone:Mapped[str|None]=mapped_column(String(32),nullable=True)
    email:Mapped[str|None]=mapped_column(String(255),nullable=True)
    # Clinical fields: assigned dentist only (FR-03, field-level rule in PatientAccessPolicy).
    medical_summary:Mapped[str|None]=mapped_column(Text,nullable=True)
    allergies:Mapped[str|None]=mapped_column(Text,nullable=True)
    conditions:Mapped[str|None]=mapped_column(Text,nullable=True)
    assigned_dentist_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)


class AuditEvent(Base):
    __tablename__="audit_events"
    id:Mapped[int]=mapped_column(primary_key=True)
    actor_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    actor_role:Mapped[str|None]=mapped_column(String(20),nullable=True)
    action:Mapped[str]=mapped_column(String(100),index=True)
    target_type:Mapped[str]=mapped_column(String(50))
    target_id:Mapped[str]=mapped_column(String(64))
    old_value:Mapped[str|None]=mapped_column(Text,nullable=True)
    new_value:Mapped[str|None]=mapped_column(Text,nullable=True)
    outcome:Mapped[str]=mapped_column(String(20),default="success")
    request_id:Mapped[str|None]=mapped_column(String(64),nullable=True)
    client_ip:Mapped[str|None]=mapped_column(String(64),nullable=True)
    occurred_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow,index=True)


class Appointment(Base):
    __tablename__="appointments"
    id:Mapped[int]=mapped_column(primary_key=True)
    patient_id:Mapped[int]=mapped_column(ForeignKey("patients.id"),index=True)
    dentist_id:Mapped[int]=mapped_column(ForeignKey("users.id"),index=True)
    starts_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),index=True)
    duration_minutes:Mapped[int]=mapped_column(Integer,default=30)
    status:Mapped[str]=mapped_column(String(20),default="scheduled")


class RevokedToken(Base):
    __tablename__="revoked_tokens"
    id:Mapped[int]=mapped_column(primary_key=True)
    token_id:Mapped[str]=mapped_column(String(64),unique=True,index=True)
    expires_at:Mapped[datetime]=mapped_column(DateTime(timezone=True))


class RefreshToken(Base):
    """Opaque refresh token, stored only as a SHA-256 hash and rotated on every use (D5 2.2)."""
    __tablename__="refresh_tokens"
    id:Mapped[int]=mapped_column(primary_key=True)
    user_id:Mapped[int]=mapped_column(ForeignKey("users.id"),index=True)
    family_id:Mapped[str]=mapped_column(String(64),index=True)
    token_hash:Mapped[str]=mapped_column(String(64),unique=True,index=True)
    session_started_at:Mapped[datetime]=mapped_column(DateTime(timezone=True))
    last_used_at:Mapped[datetime]=mapped_column(DateTime(timezone=True))
    revoked:Mapped[bool]=mapped_column(Boolean,default=False)


class TreatmentRecord(Base):
    __tablename__="treatment_records"
    id:Mapped[int]=mapped_column(primary_key=True)
    patient_id:Mapped[int]=mapped_column(ForeignKey("patients.id"),index=True)
    dentist_id:Mapped[int]=mapped_column(ForeignKey("users.id"))
    visit_date:Mapped[date]=mapped_column(Date)
    examination:Mapped[str|None]=mapped_column(Text,nullable=True)
    diagnosis:Mapped[str|None]=mapped_column(Text,nullable=True)
    treatment:Mapped[str|None]=mapped_column(Text,nullable=True)
    notes:Mapped[str|None]=mapped_column(Text,nullable=True)
    updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)


class Prescription(Base):
    __tablename__="prescriptions"
    id:Mapped[int]=mapped_column(primary_key=True)
    patient_id:Mapped[int]=mapped_column(ForeignKey("patients.id"),index=True)
    treatment_record_id:Mapped[int]=mapped_column(ForeignKey("treatment_records.id"))
    dentist_id:Mapped[int]=mapped_column(ForeignKey("users.id"))
    medication:Mapped[str]=mapped_column(String(200))
    dosage:Mapped[str]=mapped_column(String(200))
    instructions:Mapped[str|None]=mapped_column(Text,nullable=True)
    status:Mapped[str]=mapped_column(String(20),default="active")
    issued_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)


class Document(Base):
    __tablename__="documents"
    id:Mapped[int]=mapped_column(primary_key=True)
    patient_id:Mapped[int]=mapped_column(ForeignKey("patients.id"),index=True)
    uploaded_by:Mapped[int]=mapped_column(ForeignKey("users.id"))
    category:Mapped[str]=mapped_column(String(30))
    original_name:Mapped[str]=mapped_column(String(120))
    stored_name:Mapped[str]=mapped_column(String(64),unique=True)
    content_type:Mapped[str]=mapped_column(String(50))
    size_bytes:Mapped[int]=mapped_column(Integer)
    scan_status:Mapped[str]=mapped_column(String(20))
    uploaded_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)


class DentistAvailability(Base):
    __tablename__="dentist_availability"
    id:Mapped[int]=mapped_column(primary_key=True)
    dentist_id:Mapped[int]=mapped_column(ForeignKey("users.id"),index=True)
    weekday:Mapped[int]=mapped_column(Integer)
    start_time:Mapped[time]=mapped_column(Time)
    end_time:Mapped[time]=mapped_column(Time)


class ReviewFlag(Base):
    """SR-12: raised when a user's record views or searches exceed the hourly threshold."""
    __tablename__="review_flags"
    id:Mapped[int]=mapped_column(primary_key=True)
    user_id:Mapped[int]=mapped_column(ForeignKey("users.id"),index=True)
    event_count:Mapped[int]=mapped_column(Integer)
    status:Mapped[str]=mapped_column(String(20),default="open")
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)
