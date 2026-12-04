import re
import secrets
from hashlib import sha256

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError

password_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2, type=Type.ID)
SESSION_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except (InvalidHashError, VerificationError):
        return False


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def session_digest(token: str | None) -> str | None:
    if token is None or SESSION_TOKEN.fullmatch(token) is None:
        return None
    return sha256(token.encode("ascii")).hexdigest()
