from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.dependencies import ACCESS_TOKEN_COOKIE, AdminAuth, CurrentAuth, DatabaseSession
from app.core.config import settings
from app.core.rate_limit import LoginRateLimiter
from app.schemas.auth import MessageResponse
from app.schemas.settings import (
    AccountUpdate, ChangePassword, OrganizationDetail, OrganizationUpdate,
    ResetPassword, UserCreate, UserDetail, UserPage, UserUpdate,
)
from app.services.settings_service import (
    change_password, create_user, get_user, list_users, reset_password,
    update_account, update_organization, update_user,
)


def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(tags=["Settings"], dependencies=[Depends(no_store)])
password_rate_limiter = LoginRateLimiter(message="Too many password attempts. Try again later.")


def limit_password(request: Request, user_id: UUID) -> None:
    password_rate_limiter.check(request.client.host if request.client else "unknown", str(user_id))


@router.get("/organization", response_model=OrganizationDetail)
def organization(auth: CurrentAuth):
    return auth.organization


@router.patch("/organization", response_model=OrganizationDetail)
def edit_organization(data: OrganizationUpdate, auth: AdminAuth, db: DatabaseSession):
    return update_organization(db, auth, data)


@router.get("/users", response_model=UserPage)
def users(
    auth: AdminAuth, db: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    search: Annotated[str | None, Query(max_length=100)] = None,
    role: Literal["admin", "employee"] | None = None,
    is_active: bool | None = None,
):
    records, total = list_users(db, auth.organization.id, limit=limit, offset=offset, search=search, role=role, is_active=is_active)
    return UserPage(items=[UserDetail.model_validate(user) for user in records], total=total, limit=limit, offset=offset)


@router.post("/users", response_model=UserDetail, status_code=201)
def add_user(data: UserCreate, auth: AdminAuth, db: DatabaseSession):
    return create_user(db, auth, data)


@router.get("/users/{user_id}", response_model=UserDetail)
def user_detail(user_id: UUID, auth: AdminAuth, db: DatabaseSession):
    return get_user(db, auth.organization.id, user_id)


@router.patch("/users/{user_id}", response_model=UserDetail)
def edit_user(user_id: UUID, data: UserUpdate, auth: AdminAuth, db: DatabaseSession):
    return update_user(db, auth, user_id, data)


@router.post("/users/{user_id}/reset-password", response_model=MessageResponse)
def admin_reset(user_id: UUID, data: ResetPassword, request: Request, auth: AdminAuth, db: DatabaseSession):
    limit_password(request, auth.user.id)
    reset_password(db, auth, user_id, data.admin_password, data.new_password)
    return MessageResponse(message="Password reset")


@router.get("/account", response_model=UserDetail)
def account(auth: CurrentAuth):
    return auth.user


@router.patch("/account", response_model=UserDetail)
def edit_account(data: AccountUpdate, auth: CurrentAuth, db: DatabaseSession):
    return update_account(db, auth, data)


@router.post("/account/change-password", response_model=MessageResponse)
def account_password(data: ChangePassword, request: Request, response: Response, auth: CurrentAuth, db: DatabaseSession):
    limit_password(request, auth.user.id)
    change_password(db, auth, data.current_password, data.new_password)
    response.delete_cookie(key=ACCESS_TOKEN_COOKIE, path="/", httponly=True, secure=settings.COOKIE_SECURE, samesite="lax")
    return MessageResponse(message="Password changed; sign in again")
