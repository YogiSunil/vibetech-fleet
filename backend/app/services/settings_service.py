from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import AuthContext
from app.core.security import hash_password, verify_password
from app.db.errors import database_operation
from app.models import Organization, User
from app.schemas.settings import AccountUpdate, OrganizationUpdate, UserCreate, UserUpdate


def _lock_actor(db: Session, auth: AuthContext, *, admin: bool = False) -> tuple[Organization, User]:
    org_id, actor_id = auth.organization.id, auth.user.id
    org = db.scalar(select(Organization).where(Organization.id == org_id).with_for_update().execution_options(populate_existing=True))
    actor = db.scalar(select(User).where(User.id == actor_id, User.organization_id == org_id).with_for_update().execution_options(populate_existing=True))
    if org is None or not org.is_active or actor is None or not actor.is_active or actor.auth_version != auth.auth_version:
        raise HTTPException(status_code=401, detail="Authentication required")
    if admin and actor.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    return org, actor


def _user(db: Session, org_id: UUID, user_id: UUID, *, lock: bool = False) -> User:
    query = select(User).where(User.id == user_id, User.organization_id == org_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    user = db.scalar(query)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        diag = getattr(exc.orig, "diag", None)
        if getattr(diag, "table_name", None) == "users" and getattr(diag, "constraint_name", None) == "users_email_key":
            raise HTTPException(status_code=409, detail="Email is already in use") from None
        raise


@database_operation
def update_organization(db: Session, auth: AuthContext, data: OrganizationUpdate) -> Organization:
    org, _ = _lock_actor(db, auth, admin=True)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(org, field, value)
    _commit(db)
    db.refresh(org)
    return org


@database_operation
def list_users(db: Session, org_id: UUID, *, limit: int, offset: int, search: str | None, role: str | None, is_active: bool | None) -> tuple[list[User], int]:
    filters = [User.organization_id == org_id]
    if search:
        term = "%" + search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        filters.append(or_(*(column.ilike(term, escape="\\") for column in (User.first_name, User.last_name, User.email))))
    if role:
        filters.append(User.role == role)
    if is_active is not None:
        filters.append(User.is_active == is_active)
    total = db.scalar(select(func.count()).select_from(User).where(*filters))
    records = list(db.scalars(select(User).where(*filters).order_by(User.first_name, User.last_name, User.id).offset(offset).limit(limit)))
    return records, int(total or 0)


@database_operation
def get_user(db: Session, org_id: UUID, user_id: UUID) -> User:
    return _user(db, org_id, user_id)


@database_operation
def create_user(db: Session, auth: AuthContext, data: UserCreate) -> User:
    org, _ = _lock_actor(db, auth, admin=True)
    user = User(organization_id=org.id, first_name=data.first_name, last_name=data.last_name,
                email=str(data.email), role=data.role, is_active=True, password_hash=hash_password(data.password))
    db.add(user)
    _commit(db)
    db.refresh(user)
    return user


@database_operation
def update_user(db: Session, auth: AuthContext, user_id: UUID, data: UserUpdate) -> User:
    org, actor = _lock_actor(db, auth, admin=True)
    user = _user(db, org.id, user_id, lock=True)
    changes = data.model_dump(exclude_unset=True)
    if user.id == actor.id and (changes.get("is_active") is False or changes.get("role", "admin") != "admin"):
        raise HTTPException(status_code=409, detail="Administrators cannot deactivate or demote themselves")
    leaves_admin = user.is_active and user.role == "admin" and (changes.get("is_active") is False or changes.get("role", "admin") != "admin")
    if leaves_admin:
        count = db.scalar(select(func.count()).select_from(User).where(User.organization_id == org.id, User.is_active.is_(True), User.role == "admin"))
        if count <= 1:
            raise HTTPException(status_code=409, detail="Organization must retain an active administrator")
    security_changed = any(field in changes and changes[field] != getattr(user, field) for field in ("role", "is_active", "email"))
    for field, value in changes.items():
        setattr(user, field, value)
    if security_changed:
        user.auth_version += 1
    _commit(db)
    db.refresh(user)
    return user


@database_operation
def update_account(db: Session, auth: AuthContext, data: AccountUpdate) -> User:
    _, actor = _lock_actor(db, auth)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(actor, field, value)
    _commit(db)
    db.refresh(actor)
    return actor


@database_operation
def change_password(db: Session, auth: AuthContext, current: str, new: str) -> None:
    _, actor = _lock_actor(db, auth)
    if not verify_password(current, actor.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if verify_password(new, actor.password_hash):
        raise HTTPException(status_code=422, detail="New password must differ from current password")
    actor.password_hash = hash_password(new)
    actor.auth_version += 1
    _commit(db)


@database_operation
def reset_password(db: Session, auth: AuthContext, user_id: UUID, admin_password: str, new: str) -> None:
    org, actor = _lock_actor(db, auth, admin=True)
    if not verify_password(admin_password, actor.password_hash):
        raise HTTPException(status_code=400, detail="Administrator password is incorrect")
    user = _user(db, org.id, user_id, lock=True)
    if verify_password(new, user.password_hash):
        raise HTTPException(status_code=422, detail="New password must differ from current password")
    user.password_hash = hash_password(new)
    user.auth_version += 1
    _commit(db)
