
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
)
from app.models import Organization, User


# Reduce timing differences between existing
# and nonexistent user accounts.
DUMMY_PASSWORD_HASH = hash_password(
    "dummy-password-not-used-for-login"
)


def authenticate_user(
    db: Session,
    email: str,
    password: str,
) -> tuple[User, Organization] | None:
    """Validate user credentials and account status."""

    normalized_email = email.strip().lower()

    user = db.scalar(
        select(User).where(
            User.email == normalized_email
        )
    )

    if user is None:
        verify_password(password, DUMMY_PASSWORD_HASH)
        return None

    if not verify_password(password, user.password_hash):
        return None

    if not user.is_active:
        return None

    organization = db.get(
        Organization,
        user.organization_id,
    )

    if organization is None or not organization.is_active:
        return None

    return user, organization


def login_user(
    db: Session,
    email: str,
    password: str,
) -> tuple[User, Organization, str] | None:
    """Authenticate a user and issue an access token."""

    result = authenticate_user(db, email, password)

    if result is None:
        return None

    user, organization = result

    access_token = create_access_token(user.id, user.auth_version)

    user.last_login_at = datetime.now(timezone.utc)

    db.commit()

    return user, organization, access_token
