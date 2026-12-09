
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient

from app.api.dependencies import get_db
from app.api.v1.endpoints import auth as auth_endpoint
from app.core.config import settings
from app.core.rate_limit import LoginRateLimiter
from app.core.security import create_access_token
from app.main import app
from app.models import Organization, User


ORIGIN = settings.allowed_origins_list[0]


@pytest.fixture
def demo_account():
    organization = Organization(
        id=uuid4(),
        name="Test Logistics",
        timezone="America/Chicago",
        currency="USD",
        is_active=True,
    )

    user = User(
        id=uuid4(),
        organization_id=organization.id,
        first_name="Test",
        last_name="Administrator",
        email="test@example.com",
        password_hash="not-a-real-password-hash",
        auth_version=0,
        role="admin",
        is_active=True,
    )

    return user, organization


@pytest.fixture
def client(monkeypatch, demo_account):

    user, organization = demo_account

    class FakeSession:
        def get(self, model, object_id):
            if model is User and object_id == user.id:
                return user

            if (
                model is Organization
                and object_id == organization.id
            ):
                return organization

            return None

    def override_get_db():
        yield FakeSession()

    def fake_login(db, email, password):
        if (
            email == user.email
            and password == "TestPassword123!"
        ):
            return (
                user,
                organization,
                create_access_token(user.id),
            )

        return None

    monkeypatch.setattr(
        auth_endpoint,
        "login_user",
        fake_login,
    )

    monkeypatch.setattr(
        "app.core.rate_limit.login_rate_limiter",
        LoginRateLimiter(),
    )

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(
            app,
            base_url=ORIGIN,
            headers={"Origin": ORIGIN},
        ) as test_client:
            yield test_client

    finally:
        app.dependency_overrides.pop(get_db, None)


def login(client):
    return client.post(
        "/api/v1/auth/login",
        json={
            "email": "test@example.com",
            "password": "TestPassword123!",
        },
    )


def test_health_endpoint(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_successful_login(client):
    response = login(client)

    assert response.status_code == 200
    assert response.json()["user"]["role"] == "admin"

    assert (
        response.json()["organization"]["name"]
        == "Test Logistics"
    )


def test_login_sets_secure_cookie_attributes(client):
    response = login(client)

    assert response.status_code == 200

    cookie = response.headers["set-cookie"].lower()

    assert "access_token=" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie

    if settings.COOKIE_SECURE:
        assert "secure" in cookie


def test_login_does_not_expose_sensitive_data(client):
    response = login(client)

    assert response.status_code == 200

    body = response.json()

    assert "password" not in body["user"]
    assert "password_hash" not in body["user"]
    assert "access_token" not in body

    assert response.headers["cache-control"] == "no-store"


def test_invalid_credentials_are_rejected(client):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "test@example.com",
            "password": "wrong-password",
        },
    )

    assert response.status_code == 401

    assert (
        response.json()["detail"]
        == "Invalid email or password"
    )


def test_current_user_requires_authentication(client):
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_authenticated_user_can_access_profile(client):
    assert login(client).status_code == 200

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 200

    assert (
        response.json()["user"]["email"]
        == "test@example.com"
    )


def test_logout_clears_authentication(client):
    assert login(client).status_code == 200

    response = client.post("/api/v1/auth/logout")

    assert response.status_code == 200
    assert "access_token" not in client.cookies

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_invalid_access_token_is_rejected(client):
    client.cookies.set(
        "access_token",
        "invalid-token",
    )

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_csrf_rejects_missing_origin(client):
    client.headers.pop("Origin", None)

    response = client.post("/api/v1/auth/logout")

    assert response.status_code == 403


def test_csrf_rejects_untrusted_origin(client):
    response = client.post(
        "/api/v1/auth/logout",
        headers={
            "Origin": "https://malicious.example"
        },
    )

    assert response.status_code == 403


def test_csrf_accepts_trusted_origin(client):
    response = client.post(
        "/api/v1/auth/logout",
        headers={"Origin": ORIGIN},
    )

    assert response.status_code == 200


def test_validation_does_not_expose_password(client):
    password = "sensitive-test-password-" * 10

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "test@example.com",
            "password": password,
        },
    )

    assert response.status_code == 422
    assert password not in response.text

    for error in response.json()["detail"]:
        assert "input" not in error
        assert "ctx" not in error

    assert response.headers["cache-control"] == "no-store"


def test_login_rate_limit_returns_429(client):
    for _ in range(5):
        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": "test@example.com",
                "password": "wrong-password",
            },
        )

        assert response.status_code == 401

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "test@example.com",
            "password": "wrong-password",
        },
    )

    assert response.status_code == 429
    assert "retry-after" in response.headers


def test_inactive_user_is_rejected(client, demo_account):
    user, _ = demo_account

    assert login(client).status_code == 200

    user.is_active = False

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_inactive_organization_is_rejected(
    client,
    demo_account,
):
    _, organization = demo_account

    assert login(client).status_code == 200

    organization.is_active = False

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401