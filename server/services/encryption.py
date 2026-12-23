"""Encryption of secrets stored in the database: the broker keys of the users.

Whoever holds these keys can trade on the account, so a copy of the database alone (a
backup, a stolen disk) must not be enough to read them. They are encrypted with Fernet
(AES-128-CBC with an HMAC, from the ``cryptography`` package) under a key derived from
``SECRET_KEY``, which is not in the database. The API never returns them.

After a change of ``SECRET_KEY`` the stored keys cannot be read any more: they load as
``None`` and the user connects the broker again.
"""

from __future__ import annotations

import base64
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import String
from sqlalchemy.types import TypeDecorator

from settings import require_secret_key

# Keeps this key apart from every other use of SECRET_KEY (it also signs the sessions).
_PURPOSE = b"ats: broker keys"


@lru_cache(maxsize=2)
def _cipher(secret: str) -> Fernet:
    key = HKDF(algorithm=SHA256(), length=32, salt=None, info=_PURPOSE).derive(secret.encode())
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(text: str) -> str:
    """The text encrypted and signed; every call gives a different result."""
    return _cipher(require_secret_key()).encrypt(text.encode()).decode()


def decrypt(token: str) -> str | None:
    """The original text, or None when it was encrypted with another key or changed."""
    try:
        return _cipher(require_secret_key()).decrypt(token.encode()).decode()
    except InvalidToken:
        return None


class EncryptedString(TypeDecorator):
    """A text column that is encrypted in the database and plain in the application."""

    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else encrypt(value)

    def process_result_value(self, value, dialect):
        return None if value is None else decrypt(value)
