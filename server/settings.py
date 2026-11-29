import os

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", 90))
PASSWORD_RESET_EXPIRE_MINUTES = int(os.getenv("PASSWORD_RESET_EXPIRE_MINUTES", 15))


def require_secret_key() -> str:
    """Return the JWT signing key; refuse to run with a missing or default key."""
    if not SECRET_KEY:
        raise RuntimeError("SECRET_KEY is not set; refusing to sign tokens with a default key")
    return SECRET_KEY
