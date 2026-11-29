from datetime import datetime, timedelta

from jose import jwt
from passlib.context import CryptContext

# Single source of configuration, shared with token verification in routes/auth.py.
from settings import ACCESS_TOKEN_EXPIRE_MINUTES, ALGORITHM, require_secret_key

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, require_secret_key(), algorithm=ALGORITHM)
