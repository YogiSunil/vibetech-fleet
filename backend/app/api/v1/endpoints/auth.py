
import logging

from fastapi import (
    APIRouter,
    HTTPException,
    Request,
    Response,
    status,
)

from app.api.dependencies import (
    ACCESS_TOKEN_COOKIE,
    CurrentAuth,
    DatabaseSession,
)
from app.core.config import settings
from app.core.rate_limit import enforce_login_rate_limit
from app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    MessageResponse,
    OrganizationResponse,
    UserResponse,
)
from app.services.auth_service import login_user


logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.post("/login", response_model=AuthResponse)
def login(
    credentials: LoginRequest,
    request: Request,
    response: Response,
    db: DatabaseSession,
) -> AuthResponse:
    """Authenticate a user and establish a session."""

    # Enforce rate limiting before password verification.
    enforce_login_rate_limit(
        request,
        credentials.email,
    )

    # Authenticate user credentials.
    result = login_user(
        db,
        credentials.email,
        credentials.password,
    )

    if result is None:
        logger.warning("Authentication failed: invalid credentials or inactive account")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    user, organization, access_token = result

    # Store the JWT in an HTTP-only cookie.
    response.set_cookie(
        key=ACCESS_TOKEN_COOKIE,
        value=access_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )

    # Prevent caching of sensitive authentication responses.
    response.headers["Cache-Control"] = "no-store"

    return AuthResponse(
        user=UserResponse.model_validate(user),
        organization=OrganizationResponse.model_validate(
            organization
        ),
    )


@router.post("/logout", response_model=MessageResponse)
def logout(response: Response) -> MessageResponse:
    """Clear the authentication cookie."""

    response.delete_cookie(
        key=ACCESS_TOKEN_COOKIE,
        path="/",
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
    )

    response.headers["Cache-Control"] = "no-store"

    return MessageResponse(
        message="Logged out successfully"
    )


@router.get("/me", response_model=AuthResponse)
def get_me(
    auth: CurrentAuth,
    response: Response,
) -> AuthResponse:
    """Return the currently authenticated user."""

    response.headers["Cache-Control"] = "no-store"

    return AuthResponse(
        user=UserResponse.model_validate(auth.user),
        organization=OrganizationResponse.model_validate(
            auth.organization
        ),
    )
