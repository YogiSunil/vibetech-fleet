
from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    APP_NAME: str = "VibeTech Fleet"

    APP_ENV: Literal[
        "development",
        "testing",
        "production",
    ] = "development"

    DATABASE_URL: str

    JWT_SECRET_KEY: str = Field(min_length=32)

    JWT_ALGORITHM: Literal["HS256"] = "HS256"

    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(
        default=30,
        ge=5,
        le=60,
    )

    COOKIE_SECURE: bool = False

    ALLOWED_ORIGINS: str = (
        "http://localhost:3000,"
        "http://localhost:5173,"
        "http://localhost:8000"
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        hide_input_in_errors=True,
    )

    @property
    def allowed_origins_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.ALLOWED_ORIGINS.split(",")
            if origin.strip()
        ]

    @model_validator(mode="after")
    def validate_security_settings(self):

        if self.JWT_SECRET_KEY in {
            "replace_with_secure_random_secret",
            "change_me",
        }:
            raise ValueError(
                "JWT secret must not use a placeholder."
            )

        if not self.allowed_origins_list:
            raise ValueError(
                "At least one allowed origin is required."
            )

        for origin in self.allowed_origins_list:

            parsed = urlsplit(origin)

            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path
                or parsed.query
                or parsed.fragment
                or "*" in origin
            ):
                raise ValueError(
                    "Invalid allowed origin configuration."
                )

        if self.APP_ENV == "production":

            if not self.COOKIE_SECURE:
                raise ValueError(
                    "Secure cookies are required in production."
                )

            for origin in self.allowed_origins_list:

                parsed = urlsplit(origin)

                if parsed.scheme != "https":
                    raise ValueError(
                        "Production origins must use HTTPS."
                    )

                if parsed.hostname in {
                    "localhost",
                    "127.0.0.1",
                    "0.0.0.0",
                    "::1",
                }:
                    raise ValueError(
                        "Local origins are not allowed in production."
                    )

        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
