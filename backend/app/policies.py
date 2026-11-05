"""PatientAccessPolicy: the single place that decides who may reach which patient data (D5 2.3, Key Decision 1).

Rules (D5 Section 3 permission matrix):
- Receptionists and administrators: basic profile of any patient; never clinical data or documents.
- Dentists: basic profile, clinical data, treatment records, prescriptions and documents of their
  own patients only, meaning the assigned dentist or a dentist with an appointment for that patient.
Anything not explicitly allowed is denied, logged, and answered with 403.
"""
from fastapi import HTTPException
from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Query, Session
from .dependencies import deny
from .models import Appointment, Patient, Role, User


class PatientAccessPolicy:
    def __init__(self, db: Session, user: User):
        self.db = db; self.user = user

    def _dentist_patient_clause(self):
        has_appointment = exists(select(Appointment.id).where(Appointment.patient_id == Patient.id, Appointment.dentist_id == self.user.id))
        return or_(Patient.assigned_dentist_id == self.user.id, has_appointment)

    def is_own_patient(self, patient: Patient) -> bool:
        if self.user.role != Role.DENTIST: return False
        if patient.assigned_dentist_id == self.user.id: return True
        return self.db.query(Appointment.id).filter(Appointment.patient_id == patient.id, Appointment.dentist_id == self.user.id).first() is not None

    # Function- and object-level rules
    def can_view_basic(self, patient: Patient) -> bool:
        return self.user.role in (Role.RECEPTIONIST, Role.ADMIN) or self.is_own_patient(patient)
    can_edit_basic = can_view_basic

    def can_view_clinical(self, patient: Patient) -> bool: return self.is_own_patient(patient)
    can_edit_clinical = can_view_clinical
    can_view_documents = can_view_clinical

    def can_upload_document(self, patient: Patient) -> bool:
        return self.user.role == Role.RECEPTIONIST or self.is_own_patient(patient)

    def require(self, allowed: bool, patient: Patient, action: str):
        if not allowed: deny(self.db, self.user, "patient", str(patient.id), reason=action)

    # Search results are filtered by the same rule rather than checked afterwards.
    def scope(self, query: Query) -> Query:
        if self.user.role == Role.DENTIST: return query.filter(self._dentist_patient_clause())
        if self.user.role in (Role.RECEPTIONIST, Role.ADMIN): return query
        return query.filter(False)


def get_patient_or_404(db: Session, patient_id: int) -> Patient:
    patient = db.get(Patient, patient_id)
    if not patient: raise HTTPException(status_code=404, detail="Patient not found")
    return patient
