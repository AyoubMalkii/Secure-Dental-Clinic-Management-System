"""Authentication and session routes (D5 2.1, 2.2; SR-02, SR-07, SR-08, SR-09)."""
import uuid
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, Form, HTTPException, Request, Response, status
from sqlalchemy.orm import Session
from ..config import get_settings
from ..context import as_utc
from ..database import get_db
from ..dependencies import current_user, oauth2_scheme
from ..models import RefreshToken, RevokedToken, Role, User
from ..schemas import MfaCode, PasswordChange
from ..security import (DUMMY_HASH, create_access_token, decode_access_token, generate_totp_secret, hash_password,
                        hash_refresh_token, new_refresh_token, password_policy_error, totp_provisioning_uri,
                        verify_password, verify_totp)
from ..services import throttle
from ..services.audit import record_event

public = APIRouter(prefix="/api/v1/auth", tags=["auth"])
protected = APIRouter(prefix="/api/v1", tags=["auth"], dependencies=[Depends(current_user)])

INVALID_LOGIN = "Invalid email or password"
LOCKED = "Too many attempts. Try again later."


def utcnow(): return datetime.now(timezone.utc)


def failed(detail=INVALID_LOGIN, code=status.HTTP_401_UNAUTHORIZED):
    return HTTPException(status_code=code, detail=detail, headers={"WWW-Authenticate": "Bearer"} if code == 401 else None)


def set_refresh_cookie(response: Response, raw: str):
    s = get_settings()
    response.set_cookie(s.refresh_cookie_name, raw, max_age=s.refresh_idle_minutes * 60, httponly=True,
                        secure=s.cookie_secure, samesite="strict", path="/")


def clear_refresh_cookie(response: Response):
    s = get_settings(); response.delete_cookie(s.refresh_cookie_name, path="/", secure=s.cookie_secure, httponly=True, samesite="strict")


def start_session(db: Session, user: User, response: Response, family_id: str | None = None, started_at: datetime | None = None) -> str:
    """Issue a new access token and a new refresh token (new values on every login and refresh, ASVS V7.2.4)."""
    raw, token_hash = new_refresh_token(); now = utcnow()
    db.add(RefreshToken(user_id=user.id, family_id=family_id or uuid.uuid4().hex, token_hash=token_hash,
                        session_started_at=started_at or now, last_used_at=now))
    db.commit(); set_refresh_cookie(response, raw)
    return create_access_token(user)


def revoke_all_sessions(db: Session, user: User):
    """Deactivation, password reset and password change end every session (ASVS V7.4.2, V7.4.3)."""
    user.token_version = (user.token_version or 0) + 1
    db.query(RefreshToken).filter(RefreshToken.user_id == user.id, RefreshToken.revoked.is_(False)).update({"revoked": True})
    db.commit()


def session_payload(user: User, access_token: str) -> dict:
    return {"access_token": access_token, "token_type": "bearer", "must_change_password": user.must_change_password,
            "mfa_enrollment_required": user.role == Role.ADMIN and not user.mfa_enabled}


def require_same_site_request(request: Request, db: Session, action: str):
    """CSRF defence for the two routes that set or use the session cookie: sign-in and refresh.

    A cross-site HTML form cannot add a custom header, and the browser always sends the real Origin,
    so both must match before the request is processed (D5 2.4, ASVS V3.5.1, D6 2.5).
    """
    origin = request.headers.get("origin")
    if request.headers.get("x-requested-with") != "XMLHttpRequest" or (origin and origin not in get_settings().allowed_origins):
        record_event(db, None, f"{action}_rejected_csrf", "origin", origin or "none", outcome="denied")
        raise HTTPException(status_code=403, detail="Access denied")


@public.post("/token")
def login(request: Request, response: Response,
          username: str = Form(min_length=3, max_length=255), password: str = Form(min_length=1, max_length=128),
          otp: str | None = Form(default=None, pattern=r"^[0-9]{6}$"), db: Session = Depends(get_db)):
    # Bounded fields: a 200,000-character password used to reach the hashing library and fail with a 500.
    require_same_site_request(request, db, "login")
    s = get_settings(); now = utcnow(); ip = request.client.host if request.client else "unknown"
    if not throttle.ip_allowed(ip):
        record_event(db, None, "login_rate_limited", "ip", ip, outcome="denied"); raise failed(LOCKED, 429)
    email = username.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if user is None:
        verify_password(password, DUMMY_HASH)
        if throttle.unknown_email_locked(email): raise failed(LOCKED, 429)
        throttle.register_unknown_failure(email)
        record_event(db, None, "login_failed", "email", "unknown", outcome="failure"); raise failed()
    if as_utc(user.locked_until) and as_utc(user.locked_until) > now:
        record_event(db, user, "login_blocked_locked", "user", str(user.id), outcome="denied"); raise failed(LOCKED, 429)
    password_ok = verify_password(password, user.password_hash)
    expired_temporary = user.must_change_password and as_utc(user.temporary_password_expires_at) and as_utc(user.temporary_password_expires_at) < now
    if not password_ok or not user.is_active or expired_temporary:
        user.failed_login_count += 1
        if user.failed_login_count >= s.lockout_threshold:
            user.locked_until = now + timedelta(minutes=s.lockout_minutes); user.failed_login_count = 0
            db.commit(); record_event(db, user, "login_locked", "user", str(user.id), outcome="denied")
        else:
            db.commit(); record_event(db, user, "login_failed", "user", str(user.id), outcome="failure")
        raise failed()
    if user.role == Role.ADMIN and user.mfa_enabled:
        step = verify_totp(user.mfa_secret, otp or "", user.mfa_last_step)
        if step is None:
            user.failed_login_count += 1; db.commit()
            record_event(db, user, "mfa_failed", "user", str(user.id), outcome="failure")
            raise failed("MFA code required" if not otp else "Invalid MFA code")
        user.mfa_last_step = step
    user.failed_login_count = 0; user.locked_until = None
    access_token = start_session(db, user, response)
    record_event(db, user, "login_success", "user", str(user.id), new_value="password+totp" if user.mfa_enabled else "password")
    return session_payload(user, access_token)


@public.post("/refresh")
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    s = get_settings()
    require_same_site_request(request, db, "refresh")
    raw = request.cookies.get(s.refresh_cookie_name)
    if not raw or len(raw) > 128: raise failed("Session expired")
    stored = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(raw)).first()
    if stored is None: clear_refresh_cookie(response); raise failed("Session expired")
    user = db.get(User, stored.user_id)
    if stored.revoked:
        # A rotated token was used again: assume it was stolen and end the whole session family.
        db.query(RefreshToken).filter(RefreshToken.family_id == stored.family_id).update({"revoked": True}); db.commit()
        record_event(db, user, "refresh_token_reuse", "session", stored.family_id, outcome="denied")
        raise failed("Session expired")
    now = utcnow()
    idle_expired = as_utc(stored.last_used_at) + timedelta(minutes=s.refresh_idle_minutes) < now
    absolute_expired = as_utc(stored.session_started_at) + timedelta(hours=s.session_absolute_hours) < now
    invalidated = user is None or not user.is_active
    stored.revoked = True; db.commit()
    if idle_expired or absolute_expired or invalidated:
        record_event(db, user, "session_expired", "session", stored.family_id, outcome="denied")
        clear_refresh_cookie(response); raise failed("Session expired")
    access_token = start_session(db, user, response, family_id=stored.family_id, started_at=as_utc(stored.session_started_at))
    return session_payload(user, access_token)


@protected.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    user: User = request.state.user; s = get_settings()
    payload = decode_access_token(token)
    db.add(RevokedToken(token_id=payload["jti"], expires_at=datetime.fromtimestamp(payload["exp"], tz=timezone.utc)))
    raw = request.cookies.get(s.refresh_cookie_name)
    if raw:
        stored = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(raw), RefreshToken.user_id == user.id).first()
        if stored: db.query(RefreshToken).filter(RefreshToken.family_id == stored.family_id).update({"revoked": True})
    db.commit(); clear_refresh_cookie(response)
    record_event(db, user, "logout", "user", str(user.id))
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@protected.get("/me")
def me(request: Request):
    user: User = request.state.user
    return {"id": user.id, "email": user.email, "role": user.role, "must_change_password": user.must_change_password,
            "mfa_enabled": user.mfa_enabled}


@protected.post("/auth/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(payload: PasswordChange, request: Request, response: Response, db: Session = Depends(get_db)):
    user: User = request.state.user
    if not verify_password(payload.current_password, user.password_hash):
        record_event(db, user, "password_change_failed", "user", str(user.id), outcome="failure")
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if payload.new_password == payload.current_password: raise HTTPException(status_code=422, detail="New password must be different")
    error = password_policy_error(payload.new_password)
    if error: raise HTTPException(status_code=422, detail=error)
    user.password_hash = hash_password(payload.new_password); user.must_change_password = False; user.temporary_password_expires_at = None
    revoke_all_sessions(db, user); clear_refresh_cookie(response)
    record_event(db, user, "password_changed", "user", str(user.id))
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@protected.post("/auth/mfa/setup")
def mfa_setup(request: Request, db: Session = Depends(get_db)):
    user: User = request.state.user
    if user.role != Role.ADMIN or user.mfa_enabled: raise HTTPException(status_code=400, detail="MFA setup is not available for this account")
    user.mfa_secret = generate_totp_secret(); db.commit()
    record_event(db, user, "mfa_setup_started", "user", str(user.id))
    return {"secret": user.mfa_secret, "otpauth_uri": totp_provisioning_uri(user.mfa_secret, user.email)}


@protected.post("/auth/mfa/verify")
def mfa_verify(payload: MfaCode, request: Request, db: Session = Depends(get_db)):
    user: User = request.state.user
    if user.role != Role.ADMIN or user.mfa_enabled or not user.mfa_secret: raise HTTPException(status_code=400, detail="MFA setup is not in progress")
    step = verify_totp(user.mfa_secret, payload.code, user.mfa_last_step)
    if step is None:
        record_event(db, user, "mfa_failed", "user", str(user.id), outcome="failure"); raise HTTPException(status_code=400, detail="Invalid MFA code")
    user.mfa_enabled = True; user.mfa_last_step = step; db.commit()
    record_event(db, user, "mfa_enabled", "user", str(user.id))
    return {"mfa_enabled": True}
