import os

from dotenv import load_dotenv

load_dotenv()

_FALSE_VALUES = {"0", "false", "no", "off"}
# Keys that must never sign tokens; "supersecretkey" was the default in the code
# and was also used in the original deployment.
WEAK_SECRET_KEYS = frozenset({"supersecretkey", "secret", "changeme"})
MIN_SECRET_KEY_LENGTH = 32
COOKIE_SAMESITE_VALUES = frozenset({"lax", "strict", "none"})

DATABASE_URL = os.getenv("DATABASE_URL")
SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", 90))
PASSWORD_RESET_EXPIRE_MINUTES = int(os.getenv("PASSWORD_RESET_EXPIRE_MINUTES", 15))

# Browser origins allowed to call the API from another origin (comma-separated).
# Behind the production nginx the frontend and the API share one origin, so it is
# empty there; the default covers the Vite dev server.
_DEV_CORS_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", _DEV_CORS_ORIGINS).split(",")
    if origin.strip()
]

# Authentication cookie. "lax" suits a frontend served from the same site as the
# API; "none" is only needed when they live on different sites (and needs Secure).
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true").strip().lower() not in _FALSE_VALUES
COOKIE_SAMESITE = os.getenv("COOKIE_SAMESITE", "lax").strip().lower()
# When the application lives under a path of a shared host (e.g. /ats/), the cookie
# is limited to that path so the other applications on the host never receive it.
COOKIE_PATH = os.getenv("COOKIE_PATH", "/").strip() or "/"


def require_secret_key() -> str:
    """Return the JWT signing key; refuse a missing, default or short key."""
    if not SECRET_KEY:
        raise RuntimeError("SECRET_KEY is not set; refusing to sign tokens with a default key")
    if SECRET_KEY in WEAK_SECRET_KEYS or len(SECRET_KEY) < MIN_SECRET_KEY_LENGTH:
        raise RuntimeError(
            f"SECRET_KEY is too weak (a known default or shorter than {MIN_SECRET_KEY_LENGTH} "
            "characters). Generate one with: "
            'python -c "import secrets; print(secrets.token_urlsafe(48))"'
        )
    return SECRET_KEY


def auth_cookie_options() -> dict:
    """Attributes of the authentication cookie (shared by login, refresh and logout)."""
    return {
        "httponly": True,
        "secure": COOKIE_SECURE,
        "samesite": COOKIE_SAMESITE,
        "path": COOKIE_PATH,
    }


def validate_settings() -> None:
    """Fail at startup on configuration that would break or weaken authentication."""
    require_secret_key()
    if COOKIE_SAMESITE not in COOKIE_SAMESITE_VALUES:
        raise RuntimeError(
            f"COOKIE_SAMESITE must be one of {sorted(COOKIE_SAMESITE_VALUES)}, "
            f"got {COOKIE_SAMESITE!r}"
        )
    if COOKIE_SAMESITE == "none" and not COOKIE_SECURE:
        raise RuntimeError("COOKIE_SAMESITE=none requires COOKIE_SECURE=true (browsers drop it)")
    if not COOKIE_PATH.startswith("/"):
        raise RuntimeError(f"COOKIE_PATH must start with '/', got {COOKIE_PATH!r}")
