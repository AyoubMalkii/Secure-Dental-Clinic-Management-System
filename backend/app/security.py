"""Credential, token and MFA primitives (D5 2.1 and 2.2)."""
import base64
import hashlib
import hmac
import secrets
import string
import struct
import time
from datetime import datetime,timedelta,timezone
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4
from jose import jwt
from passlib.context import CryptContext
from .config import get_settings

password_context=CryptContext(schemes=["bcrypt"],deprecated="auto",bcrypt__rounds=get_settings().bcrypt_rounds)
def hash_password(password): return password_context.hash(password)
def verify_password(password,password_hash): return password_context.verify(password,password_hash)
# Verifying against a throwaway hash keeps the response time the same for unknown emails.
DUMMY_HASH=hash_password(secrets.token_urlsafe(16))

# Password policy: 14-64 characters, no composition rules, not common, not context words (ASVS V6.2.1, V6.2.4, V6.2.11).
MIN_PASSWORD_LENGTH,MAX_PASSWORD_LENGTH=14,64
CONTEXT_WORDS=("oralcare","dental","dentist","clinic","receptionist","password","admin")

@lru_cache
def common_passwords()->frozenset[str]:
    path=Path(__file__).parent/"data"/"common_passwords.txt"
    return frozenset(line.strip().lower() for line in path.read_text(encoding="utf8").splitlines() if line.strip())

def password_policy_error(password:str)->str|None:
    if len(password)<MIN_PASSWORD_LENGTH or len(password)>MAX_PASSWORD_LENGTH: return f"Password must be {MIN_PASSWORD_LENGTH} to {MAX_PASSWORD_LENGTH} characters long"
    if len(password.encode("utf8"))>72: return "Password is too long"
    lowered=password.lower()
    if lowered in common_passwords(): return "Password is too common"
    if any(word in lowered for word in CONTEXT_WORDS): return "Password must not contain the clinic name, a role name or the word password"
    return None

def generate_temporary_password(length:int=16)->str:
    alphabet=string.ascii_letters+string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))

# Access tokens: short-lived JWT, algorithm pinned on decode (ASVS V6.8.2).
def create_access_token(user)->str:
    s=get_settings(); now=datetime.now(timezone.utc)
    claims={"sub":str(user.id),"ver":user.token_version,"jti":str(uuid4()),"iat":int(now.timestamp()),"exp":now+timedelta(minutes=s.access_token_minutes)}
    return jwt.encode(claims,s.jwt_secret,algorithm=s.jwt_algorithm)

def decode_access_token(token:str)->dict:
    s=get_settings()
    return jwt.decode(token,s.jwt_secret,algorithms=[s.jwt_algorithm],options={"require_exp":True,"require_iat":True,"require_sub":True,"require_jti":True})

# Refresh tokens: 32 random bytes, only the SHA-256 hash is stored (ASVS V7.2.3).
def new_refresh_token()->tuple[str,str]:
    raw=secrets.token_urlsafe(32); return raw,hash_refresh_token(raw)
def hash_refresh_token(raw:str)->str: return hashlib.sha256(raw.encode()).hexdigest()

# TOTP (RFC 6238): 30-second step, 6 digits, each code accepted once (ASVS V6.5.1, V6.5.5).
TOTP_STEP,TOTP_DIGITS=30,6
def generate_totp_secret()->str: return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")

def totp_code(secret:str,step:int)->str:
    key=base64.b32decode(secret+"="*(-len(secret)%8))
    digest=hmac.new(key,struct.pack(">Q",step),hashlib.sha1).digest()
    offset=digest[-1]&0x0F
    value=struct.unpack(">I",digest[offset:offset+4])[0]&0x7FFFFFFF
    return str(value%10**TOTP_DIGITS).zfill(TOTP_DIGITS)

def verify_totp(secret:str,code:str,last_used_step:int|None,now:float|None=None)->int|None:
    """Return the matched time step, or None. Allows one step of clock drift; never reuses a step."""
    if not code or not code.isdigit() or len(code)!=TOTP_DIGITS: return None
    current=int((now if now is not None else time.time())//TOTP_STEP)
    for step in (current-1,current,current+1):
        if last_used_step is not None and step<=last_used_step: continue
        if hmac.compare_digest(totp_code(secret,step),code): return step
    return None

def totp_provisioning_uri(secret:str,email:str)->str:
    return f"otpauth://totp/OralCare%20Secure:{quote(email)}?secret={secret}&issuer=OralCare%20Secure&digits={TOTP_DIGITS}&period={TOTP_STEP}"
