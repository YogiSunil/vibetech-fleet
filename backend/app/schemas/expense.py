from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator, model_validator

from app.schemas.financial import PositiveMoney


ExpenseCategory = Literal["diesel", "reefer_fuel", "def", "driver_compensation", "insurance", "equipment_financing", "maintenance", "repairs", "tires", "tolls", "parking", "factoring", "load_board", "registration", "office", "other"]
FinancialClassification = Literal["operating", "financing_principal", "financing_interest", "capital_expenditure", "other_cash_outflow"]


class ExpenseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    truck_id: UUID | None = None
    load_id: UUID | None = None
    category: ExpenseCategory
    financial_classification: FinancialClassification
    amount: PositiveMoney
    expense_date: date
    vendor: Annotated[str | None, Field(max_length=200)] = None
    description: Annotated[str | None, Field(max_length=4000)] = None
    payment_method: Annotated[str | None, Field(max_length=30)] = None
    reference_number: Annotated[str | None, Field(max_length=150)] = None

    @field_validator("vendor", "description", "payment_method", "reference_number", mode="before")
    @classmethod
    def normalize_optional(cls, value):
        return (value.strip() or None) if isinstance(value, str) else value


class ExpenseCreateRequest(ExpenseCreate):
    idempotency_key: UUID | None = None


class ExpenseUpdate(ExpenseCreate):
    category: ExpenseCategory | None = None
    financial_classification: FinancialClassification | None = None
    amount: PositiveMoney | None = None
    expense_date: date | None = None

    @model_validator(mode="after")
    def required_fields_cannot_be_null(self):
        for field in self.model_fields_set & {"category", "financial_classification", "amount", "expense_date"}:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class ExpenseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    organization_id: UUID
    truck_id: UUID | None
    load_id: UUID | None
    effective_truck_id: UUID | None
    recorded_by: UUID
    category: ExpenseCategory
    financial_classification: FinancialClassification
    amount: Decimal
    expense_date: date
    vendor: str | None
    description: str | None
    payment_method: str | None
    reference_number: str | None
    created_at: datetime
    updated_at: datetime

    @field_serializer("amount")
    def serialize_money(self, value: Decimal) -> str:
        return format(value, ".2f")


class ExpenseListResponse(BaseModel):
    items: list[ExpenseResponse]
    total: int
    limit: int
    offset: int
