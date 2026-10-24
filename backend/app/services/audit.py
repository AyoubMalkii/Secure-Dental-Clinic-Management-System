from sqlalchemy.orm import Session
from ..models import AuditEvent,User
def record_event(db:Session,actor:User|None,action:str,target_type:str,target_id:str,old_value:str|None=None,new_value:str|None=None):
    db.add(AuditEvent(actor_id=actor.id if actor else None,action=action,target_type=target_type,target_id=target_id,old_value=old_value,new_value=new_value)); db.commit()
