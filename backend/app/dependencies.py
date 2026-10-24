from collections.abc import Callable
from fastapi import Depends,HTTPException,status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError,jwt
from sqlalchemy.orm import Session
from .config import get_settings
from .database import get_db
from .models import Patient,RevokedToken,Role,User
oauth2_scheme=OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token")
def current_user(token:str=Depends(oauth2_scheme),db:Session=Depends(get_db)):
    try: payload=jwt.decode(token,get_settings().jwt_secret,algorithms=[get_settings().jwt_algorithm]); email=payload.get("sub"); token_id=payload.get("jti")
    except JWTError: email=None
    if not email or not token_id or db.query(RevokedToken).filter(RevokedToken.token_id==token_id).first():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail="Invalid authentication credentials")
    user=db.query(User).filter(User.email==email,User.is_active.is_(True)).first() if email else None
    if not user: raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail="Invalid authentication credentials")
    return user
def require_roles(*roles: Role) -> Callable:
    def check(user: User = Depends(current_user)):
        if user.role not in roles: raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="Access denied")
        return user
    return check
def require_patient_read(patient:Patient,user:User):
    if user.role==Role.ADMIN or (user.role==Role.DENTIST and patient.assigned_dentist_id==user.id): return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="Access denied")
