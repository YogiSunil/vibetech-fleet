from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator, model_validator


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Password = Annotated[str, Field(min_length=12, max_length=128)]
Role = Literal["admin", "employee"]


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OrganizationUpdate(StrictInput):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)] | None = None
    legal_name: Annotated[str, Field(max_length=255)] | None = None
    email: Annotated[EmailStr, Field(max_length=255)] | None = None
    phone: Annotated[str, Field(max_length=30, pattern=r"^[+0-9(). #xX-]*[0-9][+0-9(). #xX-]*$")] | None = None
    address: Annotated[str, Field(max_length=2000)] | None = None
    usdot_number: Annotated[str, Field(max_length=20, pattern=r"^\d+$")] | None = None
    mc_number: Annotated[str, Field(max_length=20, pattern=r"^[A-Za-z0-9-]+$")] | None = None
    timezone: Annotated[str, Field(min_length=1, max_length=50)] | None = None

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                ZoneInfo(value)
            except (ZoneInfoNotFoundError, ValueError):
                raise ValueError("Invalid IANA timezone") from None
        return value

    @model_validator(mode="after")
    def required_values(self):
        if any(field in self.model_fields_set and getattr(self, field) is None for field in ("name", "timezone")):
            raise ValueError("Name and timezone cannot be null")
        return self


class OrganizationDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    legal_name: str | None
    email: str | None
    phone: str | None
    address: str | None
    usdot_number: str | None
    mc_number: str | None
    timezone: str
    currency: str


class UserCreate(StrictInput):
    first_name: Name
    last_name: Name
    email: Annotated[EmailStr, Field(max_length=255)]
    role: Role
    password: Password

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserUpdate(StrictInput):
    first_name: Name | None = None
    last_name: Name | None = None
    email: Annotated[EmailStr, Field(max_length=255)] | None = None
    role: Role | None = None
    is_active: bool | None = None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        return value.strip().lower() if value is not None else None

    @model_validator(mode="after")
    def reject_nulls(self):
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("User fields cannot be null")
        return self


class AccountUpdate(StrictInput):
    first_name: Name | None = None
    last_name: Name | None = None

    @model_validator(mode="after")
    def reject_nulls(self):
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Account fields cannot be null")
        return self


class ChangePassword(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: Annotated[str, Field(min_length=1, max_length=128)]
    new_password: Password


class ResetPassword(BaseModel):
    model_config = ConfigDict(extra="forbid")
    admin_password: Annotated[str, Field(min_length=1, max_length=128)]
    new_password: Password


class UserDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    organization_id: UUID
    first_name: str
    last_name: str
    email: str
    role: Role
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None


class UserPage(BaseModel):
    items: list[UserDetail]
    total: int
    limit: int
    offset: int
