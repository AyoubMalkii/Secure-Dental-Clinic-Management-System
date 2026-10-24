import enum
from datetime import datetime
from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base
class Role(str,enum.Enum): ADMIN="admin"; DENTIST="dentist"; RECEPTIONIST="receptionist"
class User(Base):
    __tablename__="users"; id:Mapped[int]=mapped_column(primary_key=True); email:Mapped[str]=mapped_column(String(255),unique=True,index=True); password_hash:Mapped[str]=mapped_column(String(255)); role:Mapped[Role]=mapped_column(Enum(Role)); is_active:Mapped[bool]=mapped_column(default=True); failed_login_count:Mapped[int]=mapped_column(Integer,default=0); locked_until:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
class Patient(Base):
    __tablename__="patients"; id:Mapped[int]=mapped_column(primary_key=True); full_name:Mapped[str]=mapped_column(String(180),index=True); medical_summary:Mapped[str|None]=mapped_column(Text,nullable=True); assigned_dentist_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
class AuditEvent(Base):
    __tablename__="audit_events"; id:Mapped[int]=mapped_column(primary_key=True); actor_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True); action:Mapped[str]=mapped_column(String(100)); target_type:Mapped[str]=mapped_column(String(50)); target_id:Mapped[str]=mapped_column(String(64)); old_value:Mapped[str|None]=mapped_column(Text,nullable=True); new_value:Mapped[str|None]=mapped_column(Text,nullable=True); occurred_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=datetime.utcnow)
class Appointment(Base):
    __tablename__="appointments"; id:Mapped[int]=mapped_column(primary_key=True); patient_id:Mapped[int]=mapped_column(ForeignKey("patients.id"),index=True); dentist_id:Mapped[int]=mapped_column(ForeignKey("users.id"),index=True); starts_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),index=True); status:Mapped[str]=mapped_column(String(20),default="scheduled")
class RevokedToken(Base):
    __tablename__="revoked_tokens"; id:Mapped[int]=mapped_column(primary_key=True); token_id:Mapped[str]=mapped_column(String(64),unique=True,index=True); expires_at:Mapped[datetime]=mapped_column(DateTime(timezone=True))
