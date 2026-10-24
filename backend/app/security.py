from datetime import datetime,timedelta,timezone
from uuid import uuid4
from jose import jwt
from passlib.context import CryptContext
from .config import get_settings
password_context=CryptContext(schemes=["bcrypt"],deprecated="auto")
def hash_password(password): return password_context.hash(password)
def verify_password(password,password_hash): return password_context.verify(password,password_hash)
def create_access_token(subject):
    s=get_settings(); return jwt.encode({"sub":subject,"jti":str(uuid4()),"exp":datetime.now(timezone.utc)+timedelta(minutes=s.access_token_minutes)},s.jwt_secret,algorithm=s.jwt_algorithm)
