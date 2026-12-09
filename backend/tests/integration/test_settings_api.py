from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from threading import Barrier
from uuid import UUID, uuid4

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_auth, get_db
from app.api.v1.endpoints import settings as endpoint
from app.core.config import settings
from app.core.rate_limit import LoginRateLimiter
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import engine
from app.main import app
from app.models import Organization, User
from app.schemas.settings import UserUpdate
from app.services.settings_service import update_user


PASSWORD = "Fictional-Password-123"
NEW_PASSWORD = "Another-Fictional-Password"


@pytest.fixture
def clients(monkeypatch):
    connection = engine.connect()
    transaction = connection.begin()
    db = Session(bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint")
    orgs = [Organization(name="Fictional A", timezone="UTC", currency="USD"), Organization(name="Fictional B", timezone="UTC", currency="USD")]
    db.add_all(orgs)
    db.flush()
    hashed = hash_password(PASSWORD)
    users = [User(organization_id=org.id, first_name="Fictional", last_name=role.title(),
                  email=f"{uuid4().hex}@example.test", role=role, password_hash=hashed, is_active=True)
             for org, role in [(orgs[0], "admin"), (orgs[0], "employee"), (orgs[1], "admin")]]
    db.add_all(users)
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    monkeypatch.setattr(endpoint, "password_rate_limiter", LoginRateLimiter())
    try:
        with ExitStack() as stack:
            result = []
            for user in users:
                client = stack.enter_context(TestClient(app, base_url=settings.allowed_origins_list[0],
                                                        headers={"Origin": settings.allowed_origins_list[0]}))
                client.cookies.set("access_token", create_access_token(user.id, user.auth_version))
                result.append(client)
            yield result, users, db
    finally:
        app.dependency_overrides.pop(get_db, None)
        db.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()


def test_organization_permissions_and_validation(clients):
    (admin, employee, _), _, _ = clients
    assert employee.get("/api/v1/organization").json()["name"] == "Fictional A"
    assert employee.patch("/api/v1/organization", json={"name": "No"}).status_code == 403
    for data in ({"timezone": "Not/AZone"}, {"phone": "not a phone"}, {"currency": "EUR"}, {"is_active": False}, {"id": str(uuid4())}):
        assert admin.patch("/api/v1/organization", json=data).status_code == 422
    changed = admin.patch("/api/v1/organization", json={"name": "Updated", "timezone": "America/Chicago", "usdot_number": "123", "phone": "+1 (555) 123-4567"})
    assert changed.status_code == 200 and changed.json()["currency"] == "USD"
    assert employee.get("/api/v1/organization").json()["name"] == "Updated"


def test_users_permissions_pagination_and_serialization(clients):
    (admin, employee, other), users, db = clients
    assert employee.get("/api/v1/users").status_code == 403
    assert other.get(f"/api/v1/users/{users[0].id}").status_code == 404
    assert other.patch(f"/api/v1/users/{users[0].id}", json={"role": "employee"}).status_code == 404
    payload = {"first_name": "New", "last_name": "Person", "email": f"{uuid4().hex}@example.com", "role": "employee", "password": PASSWORD}
    created = admin.post("/api/v1/users", json=payload)
    assert created.status_code == 201
    body = created.json()
    assert "password" not in body and "password_hash" not in body and "auth_version" not in body
    saved = db.get(User, UUID(body["id"]))
    assert saved.password_hash != PASSWORD and verify_password(PASSWORD, saved.password_hash)
    assert admin.post("/api/v1/users", json=payload).status_code == 409
    assert admin.post("/api/v1/users", json={**payload, "password": "short"}).status_code == 422
    assert admin.post("/api/v1/users", json={**payload, "organization_id": str(uuid4())}).status_code == 422
    page = admin.get("/api/v1/users?role=employee&limit=1&offset=1").json()
    assert page["total"] == 2 and len(page["items"]) == 1
    assert admin.patch(f"/api/v1/users/{body['id']}", json={"first_name": "Changed"}).json()["first_name"] == "Changed"


def test_self_protection_and_security_state_changes(clients):
    (admin, employee, _), users, _ = clients
    assert admin.patch(f"/api/v1/users/{users[0].id}", json={"role": "employee"}).status_code == 409
    assert admin.patch(f"/api/v1/users/{users[0].id}", json={"is_active": False}).status_code == 409
    assert admin.patch(f"/api/v1/users/{users[1].id}", json={"is_active": False}).status_code == 200
    assert employee.get("/api/v1/account").status_code == 401
    assert admin.patch(f"/api/v1/users/{users[1].id}", json={"is_active": True}).status_code == 200
    assert employee.get("/api/v1/account").status_code == 401
    assert admin.patch(f"/api/v1/users/{users[1].id}", json={"role": "admin"}).status_code == 200


def test_personal_profile_password_and_old_token(clients):
    (_, employee, _), users, db = clients
    assert employee.patch("/api/v1/account", json={"role": "admin"}).status_code == 422
    assert employee.patch("/api/v1/account", json={"email": "new@example.test"}).status_code == 422
    assert employee.patch("/api/v1/account", json={"first_name": "Updated"}).json()["first_name"] == "Updated"
    old = employee.cookies.get("access_token")
    assert employee.post("/api/v1/account/change-password", json={"current_password": "wrong", "new_password": NEW_PASSWORD}).status_code == 400
    assert employee.post("/api/v1/account/change-password", json={"current_password": PASSWORD, "new_password": PASSWORD}).status_code == 422
    assert employee.post("/api/v1/account/change-password", json={"current_password": PASSWORD, "new_password": "short"}).status_code == 422
    changed = employee.post("/api/v1/account/change-password", json={"current_password": PASSWORD, "new_password": NEW_PASSWORD})
    assert changed.status_code == 200 and "Max-Age=0" in changed.headers["set-cookie"]
    employee.cookies.set("access_token", old)
    assert employee.get("/api/v1/account").status_code == 401
    assert verify_password(NEW_PASSWORD, db.get(User, users[1].id).password_hash)


def test_admin_reset_reauth_and_password_rate_limit(clients, monkeypatch):
    (admin, employee, _), users, _ = clients
    target = f"/api/v1/users/{users[1].id}/reset-password"
    assert admin.post(target, json={"admin_password": "wrong", "new_password": NEW_PASSWORD}).status_code == 400
    assert admin.post(target, json={"admin_password": PASSWORD, "new_password": NEW_PASSWORD}).status_code == 200
    assert employee.get("/api/v1/account").status_code == 401
    monkeypatch.setattr(endpoint, "password_rate_limiter", LoginRateLimiter(ip_limit=2, email_limit=2))
    for _ in range(2):
        assert admin.post(target, json={"admin_password": "wrong", "new_password": PASSWORD}).status_code == 400
    assert admin.post(target, json={"admin_password": "wrong", "new_password": PASSWORD}).status_code == 429


def test_old_token_without_version_is_rejected(clients):
    (admin, _, _), users, _ = clients
    token = create_access_token(users[0].id)
    claims = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    del claims["ver"]
    admin.cookies.set("access_token", jwt.encode(claims, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM))
    assert admin.get("/api/v1/account").status_code == 401


@pytest.mark.parametrize("changes", [{"role": "employee"}, {"is_active": False}])
def test_concurrent_admin_changes_revalidate_acting_permission(changes):
    with Session(engine, expire_on_commit=False) as db:
        org = Organization(name="Fictional concurrency", timezone="UTC", currency="USD")
        db.add(org)
        db.flush()
        users = [User(organization_id=org.id, first_name="Concurrent", last_name="Admin",
                      email=f"{uuid4().hex}@example.test", password_hash=hash_password(PASSWORD), role="admin", is_active=True)
                 for _ in range(2)]
        db.add_all(users)
        db.commit()
        ids = [user.id for user in users]
        org_id = org.id
    barrier = Barrier(2)

    def modify(index):
        with Session(engine, expire_on_commit=False) as db:
            auth = get_current_auth(db, create_access_token(ids[index]))
            barrier.wait(timeout=10)
            try:
                update_user(db, auth, ids[1 - index], UserUpdate(**changes))
                return 200
            except HTTPException as error:
                return error.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(modify, [0, 1])) == [200, 401]
    with Session(engine) as db:
        active = list(db.scalars(select(User).where(User.organization_id == org_id, User.role == "admin", User.is_active.is_(True))))
        assert len(active) == 1
