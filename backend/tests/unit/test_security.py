
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock
from uuid import uuid4

import jwt
import pytest
from fastapi import HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.api.v1.endpoints import auth
from app.core.config import settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.schemas.auth import LoginRequest


def test_failed_login_is_logged_without_credentials(monkeypatch, caplog):
    monkeypatch.setattr(auth, "enforce_login_rate_limit", lambda *args: None)
    monkeypatch.setattr(auth, "login_user", lambda *args: None)
    credentials = LoginRequest(email="person@example.com", password="private-password")
    request = Request({"type": "http", "method": "POST", "path": "/api/v1/auth/login", "headers": []})

    with caplog.at_level("WARNING"), pytest.raises(HTTPException) as exc:
        auth.login(credentials, request, Response(), MagicMock(spec=Session))

    assert exc.value.status_code == 401
    assert "Authentication failed" in caplog.text
    assert credentials.email not in caplog.text
    assert credentials.password not in caplog.text


def test_password_hash_is_not_plaintext():
    password = "ExamplePassword123!"
    hashed = hash_password(password)

    assert hashed != password


def test_password_uses_argon2id():
    hashed = hash_password("ExamplePassword123!")

    assert hashed.startswith("$argon2id$")


def test_correct_password_is_accepted():
    password = "ExamplePassword123!"
    hashed = hash_password(password)

    assert verify_password(password, hashed) is True


def test_incorrect_password_is_rejected():
    hashed = hash_password("ExamplePassword123!")

    assert verify_password(
        "incorrect-password",
        hashed,
    ) is False


def test_password_hashes_use_unique_salts():
    password = "ExamplePassword123!"

    first_hash = hash_password(password)
    second_hash = hash_password(password)

    assert first_hash != second_hash
    assert verify_password(password, first_hash)
    assert verify_password(password, second_hash)


def test_access_token_round_trip():
    user_id = uuid4()

    token = create_access_token(user_id)

    assert decode_access_token(token) == user_id


def test_invalid_token_is_rejected():
    assert decode_access_token("invalid-token") is None


def test_tampered_token_is_rejected():
    token = create_access_token(uuid4())

    header, payload, signature = token.split(".")

    replacement = "A" if signature[0] != "A" else "B"

    tampered_token = (
        f"{header}.{payload}."
        f"{replacement}{signature[1:]}"
    )

    assert decode_access_token(tampered_token) is None


def test_expired_token_is_rejected():
    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(uuid4()),
        "iat": now - timedelta(minutes=10),
        "exp": now - timedelta(minutes=5),
        "jti": str(uuid4()),
        "type": "access",
    }

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    assert decode_access_token(token) is None


def test_wrong_token_type_is_rejected():
    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(uuid4()),
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "jti": str(uuid4()),
        "type": "refresh",
    }

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    assert decode_access_token(token) is None


def test_invalid_user_id_is_rejected():
    now = datetime.now(timezone.utc)

    payload = {
        "sub": "not-a-valid-uuid",
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "jti": str(uuid4()),
        "type": "access",
    }

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    assert decode_access_token(token) is None


def test_token_missing_required_claims_is_rejected():
    token = jwt.encode(
        {"sub": str(uuid4())},
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    assert decode_access_token(token) is None
