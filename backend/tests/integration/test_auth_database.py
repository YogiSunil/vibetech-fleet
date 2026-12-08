
from uuid import uuid4

import pytest

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.api.dependencies import (
    get_current_auth,
    require_admin,
)
from app.core.security import (
    create_access_token,
    hash_password,
)
from app.db.session import engine
from app.models import Organization, User
from app.services.auth_service import (
    authenticate_user,
    login_user,
)


TEST_PASSWORD = "TestPassword123!"


@pytest.fixture
def db():
    connection = engine.connect()
    transaction = connection.begin()

    session = Session(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )

    try:
        yield session

    finally:
        session.close()

        if transaction.is_active:
            transaction.rollback()

        connection.close()


@pytest.fixture
def accounts(db):
    organization_a = Organization(
        name="Test Organization A",
        timezone="America/Chicago",
        currency="USD",
        is_active=True,
    )

    organization_b = Organization(
        name="Test Organization B",
        timezone="America/Chicago",
        currency="USD",
        is_active=True,
    )

    db.add_all([
        organization_a,
        organization_b,
    ])

    db.flush()

    password_hash = hash_password(TEST_PASSWORD)

    admin = User(
        organization_id=organization_a.id,
        first_name="Test",
        last_name="Admin",
        email=f"admin-{uuid4().hex}@example.com",
        password_hash=password_hash,
        role="admin",
        is_active=True,
    )

    employee = User(
        organization_id=organization_a.id,
        first_name="Test",
        last_name="Employee",
        email=f"employee-{uuid4().hex}@example.com",
        password_hash=password_hash,
        role="employee",
        is_active=True,
    )

    other_admin = User(
        organization_id=organization_b.id,
        first_name="Other",
        last_name="Admin",
        email=f"admin-{uuid4().hex}@example.com",
        password_hash=password_hash,
        role="admin",
        is_active=True,
    )

    db.add_all([
        admin,
        employee,
        other_admin,
    ])

    db.flush()

    return {
        "organization_a": organization_a,
        "organization_b": organization_b,
        "admin": admin,
        "employee": employee,
        "other_admin": other_admin,
    }


def test_valid_database_credentials(db, accounts):
    admin = accounts["admin"]

    result = authenticate_user(
        db,
        admin.email,
        TEST_PASSWORD,
    )

    assert result is not None

    user, organization = result

    assert user.id == admin.id
    assert organization.id == admin.organization_id


def test_wrong_password_is_rejected(db, accounts):
    admin = accounts["admin"]

    result = authenticate_user(
        db,
        admin.email,
        "wrong-password",
    )

    assert result is None


def test_unknown_email_is_rejected(db):
    result = authenticate_user(
        db,
        f"unknown-{uuid4().hex}@example.com",
        TEST_PASSWORD,
    )

    assert result is None


def test_email_is_case_insensitive(db, accounts):
    admin = accounts["admin"]

    result = authenticate_user(
        db,
        admin.email.upper(),
        TEST_PASSWORD,
    )

    assert result is not None
    assert result[0].id == admin.id


def test_inactive_user_cannot_login(db, accounts):
    admin = accounts["admin"]

    admin.is_active = False
    db.flush()

    result = authenticate_user(
        db,
        admin.email,
        TEST_PASSWORD,
    )

    assert result is None


def test_inactive_organization_cannot_login(
    db,
    accounts,
):
    admin = accounts["admin"]
    organization = accounts["organization_a"]

    organization.is_active = False
    db.flush()

    result = authenticate_user(
        db,
        admin.email,
        TEST_PASSWORD,
    )

    assert result is None


def test_login_updates_last_login(db, accounts):
    admin = accounts["admin"]

    assert admin.last_login_at is None

    result = login_user(
        db,
        admin.email,
        TEST_PASSWORD,
    )

    assert result is not None

    db.refresh(admin)

    assert admin.last_login_at is not None


def test_admin_permission_is_granted(db, accounts):
    admin = accounts["admin"]

    token = create_access_token(admin.id)

    auth = get_current_auth(db, token)

    result = require_admin(auth)

    assert result.user.role == "admin"


def test_employee_admin_permission_is_denied(
    db,
    accounts,
):
    employee = accounts["employee"]

    token = create_access_token(employee.id)

    auth = get_current_auth(db, token)

    with pytest.raises(HTTPException) as exc:
        require_admin(auth)

    assert exc.value.status_code == 403


def test_user_organization_context(db, accounts):
    admin = accounts["admin"]
    other_admin = accounts["other_admin"]

    auth_a = get_current_auth(
        db,
        create_access_token(admin.id),
    )

    auth_b = get_current_auth(
        db,
        create_access_token(other_admin.id),
    )

    assert (
        auth_a.organization.id
        == accounts["organization_a"].id
    )

    assert (
        auth_b.organization.id
        == accounts["organization_b"].id
    )

    assert (
        auth_a.organization.id
        != auth_b.organization.id
    )


def test_unknown_token_user_is_rejected(db):
    token = create_access_token(uuid4())

    with pytest.raises(HTTPException) as exc:
        get_current_auth(db, token)

    assert exc.value.status_code == 401


def test_deactivated_user_token_is_rejected(
    db,
    accounts,
):
    admin = accounts["admin"]

    token = create_access_token(admin.id)

    admin.is_active = False
    db.flush()

    with pytest.raises(HTTPException) as exc:
        get_current_auth(db, token)

    assert exc.value.status_code == 401
