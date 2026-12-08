from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator, model_validator

from app.schemas.financial import PositiveMoney


class InvoiceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    load_id: UUID
    invoice_number: Annotated[str, Field(min_length=1, max_length=50)]
    issue_date: date
    due_date: date
    amount: PositiveMoney
    currency: Annotated[str | None, Field(pattern=r"^[A-Z]{3}$")] = None
    is_disputed: bool = False
    notes: str | None = None

    @field_validator("invoice_number", mode="before")
    @classmethod
    def normalize_number(cls, value):
        return " ".join(value.split()).upper() if isinstance(value, str) else value

    @model_validator(mode="after")
    def dates_valid(self):
        if self.due_date < self.issue_date:
            raise ValueError("due date cannot precede issue date")
        return self


class InvoiceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    invoice_number: Annotated[str | None, Field(min_length=1, max_length=50)] = None
    issue_date: date | None = None
    due_date: date | None = None
    amount: PositiveMoney | None = None
    currency: Annotated[str | None, Field(pattern=r"^[A-Z]{3}$")] = None
    is_disputed: bool | None = None
    notes: str | None = None

    @field_validator("invoice_number", mode="before")
    @classmethod
    def normalize_number(cls, value):
        return " ".join(value.split()).upper() if isinstance(value, str) else value

    @model_validator(mode="after")
    def required_fields_cannot_be_null(self):
        for field in self.model_fields_set - {"notes"}:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class InvoiceResponse(BaseModel):
    id: UUID
    organization_id: UUID
    load_id: UUID
    load_number: str
    customer_id: UUID
    customer_name: str
    invoice_number: str
    issue_date: date
    due_date: date
    amount: Decimal
    currency: str
    is_disputed: bool
    is_void: bool
    notes: str | None
    created_at: datetime
    updated_at: datetime
    total_paid: Decimal
    outstanding_balance: Decimal
    payment_status: Literal["unpaid", "partially_paid", "paid"]
    is_overdue: bool

    @field_serializer("amount", "total_paid", "outstanding_balance")
    def serialize_money(self, value: Decimal) -> str:
        return format(value, ".2f")


class InvoiceListResponse(BaseModel):
    items: list[InvoiceResponse]
    total: int
    limit: int
    offset: int
