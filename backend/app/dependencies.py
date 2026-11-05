"""Authentication and role checks used by every protected router (D5 2.3)."""
from collections.abc import Callable
from fastapi import Depends,HTTPException,Request,status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy.orm import Session
from .database import get_db
from .models import RevokedToken,Role,User
from .security import decode_access_token
from .services.audit import record_event

oauth2_scheme=OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token",auto_error=False)
# A user holding a temporary password may only reach these routes until it is changed.
PASSWORD_CHANGE_ROUTES={"/api/v1/me","/api/v1/auth/change-password","/api/v1/auth/logout"}

def unauthorized(): return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail="Invalid authentication credentials",headers={"WWW-Authenticate":"Bearer"})

def current_user(request:Request,token:str|None=Depends(oauth2_scheme),db:Session=Depends(get_db))->User:
    if not token: raise unauthorized()
    try: payload=decode_access_token(token); user_id=int(payload["sub"]); token_id=payload["jti"]; version=int(payload["ver"])
    except (JWTError,KeyError,TypeError,ValueError): raise unauthorized()
    if db.query(RevokedToken).filter(RevokedToken.token_id==token_id).first(): raise unauthorized()
    user=db.get(User,user_id)
    if not user or not user.is_active: raise unauthorized()
    if version!=user.token_version: raise unauthorized()
    if user.must_change_password and request.url.path not in PASSWORD_CHANGE_ROUTES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="Password change required")
    request.state.user=user; request.state.user_id=user.id
    return user

def deny(db:Session,user:User,target_type:str,target_id:str,reason:str="role"):
    """Every authorization failure is logged before the 403 is returned (ASVS V16.3.2)."""
    record_event(db,user,"access_denied",target_type,str(target_id),new_value=reason,outcome="denied")
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="Access denied")

def require_roles(*roles: Role) -> Callable:
    def check(request:Request,user: User = Depends(current_user),db:Session=Depends(get_db)):
        if user.role not in roles: deny(db,user,"route",request.url.path)
        return user
    return check

def require_admin(request:Request,user:User=Depends(require_roles(Role.ADMIN)),db:Session=Depends(get_db))->User:
    """Administrator functions also require completed TOTP enrollment (D5 2.1, TB-02)."""
    if not user.mfa_enabled:
        record_event(db,user,"access_denied","route",request.url.path,new_value="mfa_not_enrolled",outcome="denied")
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="MFA enrollment required")
    return user
