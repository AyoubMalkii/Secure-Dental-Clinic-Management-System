"""Request schemas: unknown fields are rejected and every field has type and length limits (D5 2.4, SR-03)."""
from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated, Literal
from fastapi import Path
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

# Every identifier is a positive integer that fits the database column: larger numbers used to
# reach SQLite and fail with a 500 instead of a 422 (D6 route inventory).
MAX_ID = 2_147_483_647
PathId = Annotated[int, Path(gt=0, le=MAX_ID)]
Name = Field(min_length=2, max_length=180)
Phone = Field(default=None, pattern=r"^\+?[0-9 ()-]{6,20}$")
ClinicalText = Field(default=None, max_length=5000)
AppointmentStatus = Literal["scheduled", "cancelled", "no_show", "completed"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def check_birth_date(value: date | None) -> date | None:
    if value is not None and not (date(1900, 1, 1) <= value <= date.today()): raise ValueError("date of birth is out of range")
    return value


def check_appointment_start(value: datetime | None) -> datetime | None:
    if value is None: return value
    if value.tzinfo is None: raise ValueError("starts_at must include a time zone")
    now = datetime.now(timezone.utc)
    if not (now < value <= now + timedelta(days=365)): raise ValueError("starts_at must be in the future and at most 12 months ahead")
    return value


class PatientCreate(Strict):
    full_name: str = Name
    date_of_birth: date | None = None
    phone: str | None = Phone
    email: EmailStr | None = None
    assigned_dentist_id: int | None = Field(default=None, gt=0, le=MAX_ID)
    _dob = field_validator("date_of_birth")(check_birth_date)


class PatientBasicUpdate(Strict):
    full_name: str | None = Field(default=None, min_length=2, max_length=180)
    date_of_birth: date | None = None
    phone: str | None = Phone
    email: EmailStr | None = None
    _dob = field_validator("date_of_birth")(check_birth_date)


class PatientClinicalUpdate(Strict):
    medical_summary: str | None = ClinicalText
    allergies: str | None = ClinicalText
    conditions: str | None = ClinicalText


class AppointmentCreate(Strict):
    patient_id: int = Field(gt=0, le=MAX_ID)
    dentist_id: int = Field(gt=0, le=MAX_ID)
    starts_at: datetime
    duration_minutes: int = Field(default=30, ge=15, le=240)
    _start = field_validator("starts_at")(check_appointment_start)


class AppointmentUpdate(Strict):
    status: AppointmentStatus | None = None
    starts_at: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=15, le=240)
    _start = field_validator("starts_at")(check_appointment_start)

    @model_validator(mode="after")
    def something_to_change(self):
        if self.status is None and self.starts_at is None and self.duration_minutes is None: raise ValueError("nothing to update")
        return self


class AvailabilitySlot(Strict):
    weekday: int = Field(ge=0, le=6)
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def ordered(self):
        if self.start_time >= self.end_time: raise ValueError("start_time must be before end_time")
        return self


class AvailabilityUpdate(Strict):
    slots: list[AvailabilitySlot] = Field(max_length=21)


class TreatmentRecordCreate(Strict):
    visit_date: date
    examination: str | None = ClinicalText
    diagnosis: str | None = ClinicalText
    treatment: str | None = ClinicalText
    notes: str | None = ClinicalText


class TreatmentRecordUpdate(Strict):
    examination: str | None = ClinicalText
    diagnosis: str | None = ClinicalText
    treatment: str | None = ClinicalText
    notes: str | None = ClinicalText


class PrescriptionCreate(Strict):
    treatment_record_id: int = Field(gt=0, le=MAX_ID)
    medication: str = Field(min_length=2, max_length=200)
    dosage: str = Field(min_length=1, max_length=200)
    instructions: str | None = Field(default=None, max_length=2000)


class PrescriptionUpdate(Strict):
    dosage: str | None = Field(default=None, min_length=1, max_length=200)
    instructions: str | None = Field(default=None, max_length=2000)
    status: Literal["active", "cancelled"] | None = None


class StaffCreate(Strict):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    role: Literal["receptionist", "dentist"]  # administrators are created only with the server CLI


class StaffUpdate(Strict):
    email: EmailStr | None = None
    role: Literal["receptionist", "dentist"] | None = None


class PasswordChange(Strict):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class MfaCode(Strict):
    code: str = Field(pattern=r"^[0-9]{6}$")


class ReviewFlagUpdate(Strict):
    status: Literal["reviewed"]
