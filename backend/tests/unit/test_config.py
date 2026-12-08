
import pytest

from pydantic import ValidationError

from app.core.config import Settings


@pytest.fixture
def valid_settings():
    return {
        "APP_ENV": "testing",
        "DATABASE_URL": (
            "postgresql+psycopg://"
            "test:test@localhost:5432/test"
        ),
        "JWT_SECRET_KEY": "a" * 64,
        "JWT_ALGORITHM": "HS256",
        "ACCESS_TOKEN_EXPIRE_MINUTES": 30,
        "COOKIE_SECURE": False,
        "ALLOWED_ORIGINS": "http://localhost:3000",
    }


def test_valid_development_settings(valid_settings):
    valid_settings["APP_ENV"] = "development"

    config = Settings(**valid_settings)

    assert config.APP_ENV == "development"


@pytest.mark.parametrize(
    "field,value",
    [
        ("JWT_SECRET_KEY", "short"),
        (
            "JWT_SECRET_KEY",
            "replace_with_secure_random_secret",
        ),
        ("JWT_ALGORITHM", "none"),
        ("ACCESS_TOKEN_EXPIRE_MINUTES", 1440),
        ("ACCESS_TOKEN_EXPIRE_MINUTES", 1),
        ("ALLOWED_ORIGINS", "*"),
        ("ALLOWED_ORIGINS", ""),
        ("ALLOWED_ORIGINS", "https://example.com/path"),
        ("APP_ENV", "invalid"),
    ],
)
def test_invalid_settings_are_rejected(
    valid_settings,
    field,
    value,
):
    valid_settings[field] = value

    with pytest.raises(ValidationError):
        Settings(**valid_settings)


def test_production_requires_secure_cookies(
    valid_settings,
):
    valid_settings.update(
        APP_ENV="production",
        COOKIE_SECURE=False,
        ALLOWED_ORIGINS="https://fleet.myvibetech.com",
    )

    with pytest.raises(ValidationError):
        Settings(**valid_settings)


def test_production_requires_https(valid_settings):
    valid_settings.update(
        APP_ENV="production",
        COOKIE_SECURE=True,
        ALLOWED_ORIGINS="http://fleet.myvibetech.com",
    )

    with pytest.raises(ValidationError):
        Settings(**valid_settings)


def test_production_rejects_localhost(valid_settings):
    valid_settings.update(
        APP_ENV="production",
        COOKIE_SECURE=True,
        ALLOWED_ORIGINS="https://localhost",
    )

    with pytest.raises(ValidationError):
        Settings(**valid_settings)


def test_valid_production_settings(valid_settings):
    valid_settings.update(
        APP_ENV="production",
        COOKIE_SECURE=True,
        ALLOWED_ORIGINS="https://fleet.myvibetech.com",
    )

    config = Settings(**valid_settings)

    assert config.APP_ENV == "production"
    assert config.COOKIE_SECURE is True


def test_allowed_origins_are_parsed(valid_settings):
    valid_settings["ALLOWED_ORIGINS"] = (
        "http://localhost:3000, "
        "http://localhost:5173, "
        "http://localhost:8000"
    )

    config = Settings(**valid_settings)

    assert config.allowed_origins_list == [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://localhost:8000",
    ]
