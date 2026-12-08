from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


CustomerType = Literal["broker", "direct_shipper", "other"]


class CustomerCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_name: Annotated[str, Field(min_length=1, max_length=200)]
    customer_type: CustomerType
    mc_number: Annotated[str | None, Field(max_length=20)] = None
    usdot_number: Annotated[str | None, Field(max_length=20)] = None
    contact_name: Annotated[str | None, Field(max_length=150)] = None
    email: EmailStr | None = Field(default=None, max_length=255)
    phone: Annotated[str | None, Field(max_length=30)] = None
    billing_address: str | None = None
    payment_terms_days: int = Field(default=30, ge=0, le=2_147_483_647)
    notes: str | None = None
    is_active: bool = True

    @field_validator("company_name", mode="before")
    @classmethod
    def normalize_company_name(cls, value):
        if isinstance(value, str):
            value = " ".join(value.split())
            if not value:
                raise ValueError("company_name cannot be empty")
        return value

    @field_validator("mc_number", "usdot_number", "contact_name", "email", "phone", "billing_address", "notes", mode="before")
    @classmethod
    def normalize_optional_text(cls, value):
        if isinstance(value, str):
            return value.strip() or None
        return value


class CustomerUpdate(CustomerCreate):
    company_name: Annotated[str | None, Field(min_length=1, max_length=200)] = None
    customer_type: CustomerType | None = None
    payment_terms_days: int | None = Field(default=None, ge=0, le=2_147_483_647)
    is_active: bool | None = None


class CustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    company_name: str
    customer_type: str
    mc_number: str | None
    usdot_number: str | None
    contact_name: str | None
    email: str | None
    phone: str | None
    billing_address: str | None
    payment_terms_days: int
    notes: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CustomerListResponse(BaseModel):
    items: list[CustomerResponse]
    total: int
    limit: int
    offset: int
