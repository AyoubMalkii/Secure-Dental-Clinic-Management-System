"""Audit trail (SR-04) and snooping detection (SR-12).

The application database role may only INSERT and SELECT on audit_events (deploy/postgres/roles.sql),
so recorded events cannot be changed or deleted through the application.
"""
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from ..config import get_settings
from ..context import client_ip, request_id
from ..models import AuditEvent, ReviewFlag, User

# Record views and searches counted towards the SR-12 threshold.
VIEW_ACTIONS = ("patient_basic_view", "patient_record_view", "patient_search", "clinical_history_view", "document_download")


def record_event(db: Session, actor: User | None, action: str, target_type: str, target_id: str,
                 old_value: str | None = None, new_value: str | None = None, outcome: str = "success"):
    db.add(AuditEvent(actor_id=actor.id if actor else None, actor_role=actor.role.value if actor else None,
                      action=action, target_type=target_type, target_id=str(target_id), old_value=old_value,
                      new_value=new_value, outcome=outcome, request_id=request_id.get(), client_ip=client_ip.get()))
    db.commit()
    if actor is not None and action in VIEW_ACTIONS: check_snooping(db, actor)


def check_snooping(db: Session, actor: User):
    """Flag, without blocking, a user whose views and searches in the last hour exceed the threshold."""
    since = datetime.now(timezone.utc) - timedelta(hours=1)
    count = db.query(AuditEvent).filter(AuditEvent.actor_id == actor.id, AuditEvent.action.in_(VIEW_ACTIONS),
                                        AuditEvent.occurred_at >= since).count()
    if count <= get_settings().snooping_threshold_per_hour: return
    already_flagged = db.query(ReviewFlag).filter(ReviewFlag.user_id == actor.id, ReviewFlag.created_at >= since).first()
    if already_flagged: return
    flag = ReviewFlag(user_id=actor.id, event_count=count); db.add(flag); db.commit()
    db.add(AuditEvent(actor_id=None, action="review_flag_created", target_type="user", target_id=str(actor.id),
                      new_value=f"{count} views/searches in one hour", request_id=request_id.get(), client_ip=client_ip.get()))
    db.commit()
