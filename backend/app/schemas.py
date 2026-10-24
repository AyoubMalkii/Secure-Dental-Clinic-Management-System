from datetime import datetime
from pydantic import BaseModel, EmailStr, Field
from .models import Role
class PatientCreate(BaseModel): full_name:str=Field(min_length=2,max_length=180); medical_summary:str|None=Field(default=None,max_length=5000); assigned_dentist_id:int|None=None
class AppointmentCreate(BaseModel): patient_id:int; dentist_id:int; starts_at:datetime
class AppointmentUpdate(BaseModel): status:str=Field(pattern="^(scheduled|cancelled|no_show|completed)$")
class StaffCreate(BaseModel): email:EmailStr; password:str=Field(min_length=14,max_length=128); role:Role
