from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator


LoadStatus = Literal["booked", "in_transit", "delivered", "cancelled"]
Money = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2, allow_inf_nan=False)]
Mileage = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2, allow_inf_nan=False)]
Temperature = Annotated[Decimal, Field(max_digits=6, decimal_places=2, allow_inf_nan=False)]
Weight = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2, allow_inf_nan=False)]


class LoadData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: UUID
    truck_id: UUID | None = None
    load_number: Annotated[str, Field(min_length=1, max_length=50)]
    broker_load_number: Annotated[str | None, Field(max_length=100)] = None
    driver_name: Annotated[str | None, Field(max_length=150)] = None
    status: LoadStatus = "booked"
    pickup_address: Annotated[str, Field(min_length=1)]
    delivery_address: Annotated[str, Field(min_length=1)]
    pickup_at: AwareDatetime | None = None
    delivery_at: AwareDatetime | None = None
    actual_delivery_at: AwareDatetime | None = None
    commodity: Annotated[str | None, Field(max_length=150)] = None
    weight_lbs: Weight | None = None
    temperature_min_f: Temperature | None = None
    temperature_max_f: Temperature | None = None
    freight_rate: Money
    additional_charges: Money = Decimal("0")
    loaded_miles: Mileage | None = None
    deadhead_miles: Mileage | None = None
    repositioning_miles: Mileage | None = None
    rc_reference: str | None = None
    rc_received: bool = False
    bol_received: bool = False
    pod_received: bool = False
    notes: str | None = None

    @field_validator("load_number", "pickup_address", "delivery_address", mode="before")
    @classmethod
    def normalize_required(cls, value, info):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError(f"{info.field_name} cannot be empty")
            if info.field_name == "load_number":
                value = " ".join(value.split()).upper()
        return value

    @field_validator("broker_load_number", "driver_name", "commodity", "rc_reference", "notes", mode="before")
    @classmethod
    def normalize_optional(cls, value):
        return (value.strip() or None) if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_profile(self):
        if self.temperature_min_f is not None and self.temperature_max_f is not None and self.temperature_min_f > self.temperature_max_f:
            raise ValueError("minimum temperature exceeds maximum")
        if self.pickup_at is not None and self.delivery_at is not None and self.pickup_at > self.delivery_at:
            raise ValueError("delivery precedes pickup")
        if self.status == "delivered" and (self.truck_id is None or self.actual_delivery_at is None):
            raise ValueError("delivered load requires truck and actual delivery time")
        if self.status == "in_transit" and self.truck_id is None:
            raise ValueError("in-transit load requires truck")
        if self.status != "delivered" and self.actual_delivery_at is not None:
            raise ValueError("actual delivery time is only valid for delivered loads")
        return self


class LoadCreate(LoadData):
    status: Literal["booked"] = "booked"

    @model_validator(mode="after")
    def reject_delivery_time(self):
        if "actual_delivery_at" in self.model_fields_set:
            raise ValueError("delivery time must be set through the status endpoint")
        return self


class LoadUpdate(LoadData):
    customer_id: UUID | None = None
    load_number: Annotated[str | None, Field(min_length=1, max_length=50)] = None
    pickup_address: Annotated[str | None, Field(min_length=1)] = None
    delivery_address: Annotated[str | None, Field(min_length=1)] = None
    freight_rate: Money | None = None
    additional_charges: Money | None = None
    rc_received: bool | None = None
    bol_received: bool | None = None
    pod_received: bool | None = None

    @model_validator(mode="after")
    def reject_status_update(self):
        if {"status", "actual_delivery_at"} & self.model_fields_set:
            raise ValueError("status and delivery time must be changed through the status endpoint")
        return self


class LoadStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: LoadStatus
    actual_delivery_at: AwareDatetime | None = None

    @field_validator("actual_delivery_at")
    @classmethod
    def reject_future_delivery(cls, value: datetime | None) -> datetime | None:
        if value is not None and value > datetime.now(timezone.utc):
            raise ValueError("actual delivery time cannot be in the future")
        return value


class LoadResponse(LoadData):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    organization_id: UUID
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def total_revenue(self) -> Decimal:
        return self.freight_rate + self.additional_charges

    @computed_field
    @property
    def total_mileage(self) -> Decimal | None:
        if self.loaded_miles is None or self.deadhead_miles is None or self.repositioning_miles is None:
            return None
        return self.loaded_miles + self.deadhead_miles + self.repositioning_miles

    @computed_field
    @property
    def revenue_per_loaded_mile(self) -> Decimal | None:
        return self.total_revenue / self.loaded_miles if self.loaded_miles else None

    @computed_field
    @property
    def revenue_per_total_mile(self) -> Decimal | None:
        miles = self.total_mileage
        return self.total_revenue / miles if miles else None


class LoadListResponse(BaseModel):
    items: list[LoadResponse]
    total: int
    limit: int
    offset: int
