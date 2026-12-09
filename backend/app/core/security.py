
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash

from app.core.config import settings


password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """Generate a secure password hash."""
    return password_hasher.hash(password)


def verify_password(
    plain_password: str,
    hashed_password: str,
) -> bool:
    """Verify a password against its stored hash."""
    return password_hasher.verify(
        plain_password,
        hashed_password,
    )


def create_access_token(user_id: UUID, auth_version: int = 0) -> str:
    """Generate a signed JWT access token."""
    now = datetime.now(timezone.utc)

    expires_at = now + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": expires_at,
        "jti": str(uuid4()),
        "type": "access",
        "ver": auth_version,
    }

    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


def decode_access_token_claims(token: str) -> tuple[UUID, int] | None:
    """Validate an access token and return its user ID and version."""
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={
                "require": ["sub", "iat", "exp", "jti", "type", "ver"]
            },
        )

        if payload["type"] != "access" or type(payload["ver"]) is not int or payload["ver"] < 0:
            return None

        return UUID(payload["sub"]), payload["ver"]

    except (InvalidTokenError, ValueError, TypeError):
        return None


def decode_access_token(token: str) -> UUID | None:
    claims = decode_access_token_claims(token)
    return claims[0] if claims else None
