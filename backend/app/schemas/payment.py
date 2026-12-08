from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from app.schemas.financial import PositiveMoney


PaymentMethod = Literal["ach", "wire", "check", "factoring", "cash", "other"]


class PaymentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: PositiveMoney
    payment_date: date
    payment_method: PaymentMethod
    transaction_reference: Annotated[str | None, Field(max_length=150)] = None
    idempotency_key: UUID
    notes: Annotated[str | None, Field(max_length=4000)] = None

    @field_validator("transaction_reference", "notes", mode="before")
    @classmethod
    def normalize_optional(cls, value):
        return (value.strip() or None) if isinstance(value, str) else value


class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    organization_id: UUID
    invoice_id: UUID
    recorded_by: UUID
    amount: Decimal
    payment_date: date
    payment_method: PaymentMethod
    transaction_reference: str | None
    idempotency_key: UUID
    notes: str | None
    created_at: datetime
    updated_at: datetime

    @field_serializer("amount")
    def serialize_money(self, value: Decimal) -> str:
        return format(value, ".2f")


class PaymentListResponse(BaseModel):
    items: list[PaymentResponse]
    total: int
    limit: int
    offset: int
