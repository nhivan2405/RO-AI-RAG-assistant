"""Password and bearer-token primitives without external dependencies."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

from src.auth.exceptions import RegistrationError


SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SALT_BYTES = 16
TOKEN_BYTES = 32


def validate_email(email: str) -> str:
    """Normalize a minimal local-account email address."""
    if not isinstance(email, str):
        raise RegistrationError("Email is invalid")
    normalized_email = email.strip().casefold()
    if (
        len(normalized_email) > 254
        or normalized_email.count("@") != 1
        or normalized_email.startswith("@")
        or normalized_email.endswith("@")
    ):
        raise RegistrationError("Email is invalid")
    return normalized_email


def validate_password(password: str) -> None:
    """Reject passwords that are too short or too large to handle safely."""
    if not isinstance(password, str) or not 8 <= len(password) <= 128:
        raise RegistrationError("Password must contain between 8 and 128 characters")


def hash_password(password: str) -> str:
    """Return a salted scrypt password hash with its parameters."""
    validate_password(password)
    salt = secrets.token_bytes(SALT_BYTES)
    derived_key = _derive_key(password, salt)
    return "$".join(
        (
            "scrypt",
            str(SCRYPT_N),
            str(SCRYPT_R),
            str(SCRYPT_P),
            _encode(salt),
            _encode(derived_key),
        )
    )


def verify_password(password: str, stored_hash: str) -> bool:
    """Compare a password to a stored scrypt hash in constant time."""
    try:
        (
            algorithm,
            n_value,
            r_value,
            p_value,
            salt_value,
            key_value,
        ) = stored_hash.split("$")
        if algorithm != "scrypt":
            return False
        salt = _decode(salt_value)
        expected_key = _decode(key_value)
        derived_key = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_value),
            r=int(r_value),
            p=int(p_value),
            dklen=len(expected_key),
        )
    except (AttributeError, TypeError, ValueError):
        return False
    return hmac.compare_digest(derived_key, expected_key)


def create_session_token() -> str:
    """Create an opaque bearer token stored only as a hash."""
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(token: str) -> str:
    """Hash an opaque session token before database storage or lookup."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _derive_key(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=64,
    )


def _encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii")


def _decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value.encode("ascii"))
