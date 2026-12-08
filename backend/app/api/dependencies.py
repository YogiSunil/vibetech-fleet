
from dataclasses import dataclass
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import Organization, User


ACCESS_TOKEN_COOKIE = "access_token"


DatabaseSession = Annotated[
    Session,
    Depends(get_db),
]


@dataclass
class AuthContext:
    user: User
    organization: Organization


def get_current_auth(
    db: DatabaseSession,
    access_token: Annotated[
        str | None,
        Cookie(alias=ACCESS_TOKEN_COOKIE),
    ] = None,
) -> AuthContext:
    """Validate the current authenticated session."""

    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required",
    )

    if not access_token:
        raise unauthorized

    user_id = decode_access_token(access_token)

    if user_id is None:
        raise unauthorized

    user = db.get(User, user_id)

    if user is None or not user.is_active:
        raise unauthorized

    organization = db.get(
        Organization,
        user.organization_id,
    )

    if organization is None or not organization.is_active:
        raise unauthorized

    return AuthContext(
        user=user,
        organization=organization,
    )


CurrentAuth = Annotated[
    AuthContext,
    Depends(get_current_auth),
]


def require_admin(
    auth: CurrentAuth,
) -> AuthContext:
    """Restrict access to organization administrators."""

    if auth.user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required",
        )

    return auth


AdminAuth = Annotated[
    AuthContext,
    Depends(require_admin),
]
