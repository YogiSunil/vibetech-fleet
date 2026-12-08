import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


EquipmentType = Literal["straight_truck", "tractor", "cargo_van", "other"]
TruckStatus = Literal["available", "dispatched", "maintenance", "inactive"]
DriverPayType = Literal["per_mile", "per_day", "per_load", "percentage", "manual"]

_VIN_PATTERN = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")


def _normalize_required_text(value: str, field_name: str) -> str:
    normalized = " ".join(value.split())
    if not normalized:
        raise ValueError(f"{field_name} cannot be empty")
    return normalized


def _validate_decimal(
    value: Decimal | None,
    *,
    field_name: str,
    precision: int,
    scale: int,
    positive: bool = False,
) -> Decimal | None:
    if value is None:
        return value

    if not value.is_finite():
        raise ValueError(f"{field_name} must be a finite decimal")
    if positive and value <= 0:
        raise ValueError(f"{field_name} must be greater than zero")
    if not positive and value < 0:
        raise ValueError(f"{field_name} cannot be negative")

    try:
        quantized = value.quantize(Decimal(1).scaleb(-scale))
    except InvalidOperation as exc:
        raise ValueError(f"{field_name} exceeds supported precision") from exc

    if quantized != value:
        raise ValueError(f"{field_name} supports at most {scale} decimal places")

    integer_digits = max(value.copy_abs().adjusted() + 1, 0) if value else 0
    if integer_digits > precision - scale:
        raise ValueError(f"{field_name} exceeds supported precision")
    return value


class TruckCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    unit_number: Annotated[str, Field(min_length=1, max_length=30)]
    make: Annotated[str, Field(min_length=1, max_length=100)]
    model: Annotated[str, Field(min_length=1, max_length=100)]
    year: int = Field(ge=1900, le=min(date.today().year + 2, 2100))
    vin: Annotated[str | None, Field(max_length=17)] = None
    license_plate: Annotated[str | None, Field(max_length=20)] = None
    registration_state: Annotated[str | None, Field(max_length=10)] = None
    equipment_type: EquipmentType
    ownership_type: Annotated[str | None, Field(max_length=20)] = None
    fuel_type: Annotated[str, Field(min_length=1, max_length=20)] = "diesel"
    gvwr_lbs: int | None = Field(default=None, gt=0, le=2_147_483_647)
    payload_capacity_lbs: int | None = Field(
        default=None,
        gt=0,
        le=2_147_483_647,
    )
    odometer_miles: int | None = Field(default=None, ge=0, le=9_223_372_036_854_775_807)
    status: TruckStatus = "available"
    has_liftgate: bool = False
    has_reefer: bool = False
    average_mpg: Decimal | None = None
    fixed_cost_per_day: Decimal | None = None
    maintenance_cost_per_mile: Decimal | None = None
    driver_pay_type: DriverPayType | None = None
    driver_pay_rate: Decimal | None = None
    notes: str | None = None

    @field_validator("unit_number", mode="before")
    @classmethod
    def normalize_unit_number(cls, value: object) -> object:
        if isinstance(value, str):
            return _normalize_required_text(value, "unit_number").upper()
        return value

    @field_validator("make", "model", mode="before")
    @classmethod
    def normalize_required_names(cls, value: object, info) -> object:
        if isinstance(value, str):
            return _normalize_required_text(value, info.field_name)
        return value

    @field_validator("vin", mode="before")
    @classmethod
    def normalize_vin(cls, value: object) -> object:
        if value is None:
            return value
        if not isinstance(value, str):
            return value
        value = value.strip().upper()
        if not value:
            return None
        if not _VIN_PATTERN.fullmatch(value):
            raise ValueError("vin must be a valid 17-character VIN")
        return value

    @field_validator("license_plate", "registration_state", mode="before")
    @classmethod
    def normalize_identifiers(cls, value: object) -> object:
        if value is None:
            return value
        if isinstance(value, str):
            value = value.strip().upper()
            return value or None
        return value

    @field_validator("fuel_type", mode="before")
    @classmethod
    def normalize_fuel_type(cls, value: object) -> object:
        if isinstance(value, str):
            return _normalize_required_text(value, "fuel_type").lower()
        return value

    @field_validator("ownership_type", mode="before")
    @classmethod
    def normalize_ownership_type(cls, value: object) -> object:
        if value is None:
            return value
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @field_validator("notes", mode="before")
    @classmethod
    def normalize_notes(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("average_mpg")
    @classmethod
    def validate_average_mpg(cls, value: Decimal | None) -> Decimal | None:
        return _validate_decimal(
            value,
            field_name="average_mpg",
            precision=6,
            scale=2,
            positive=True,
        )

    @field_validator("fixed_cost_per_day")
    @classmethod
    def validate_fixed_cost(cls, value: Decimal | None) -> Decimal | None:
        return _validate_decimal(
            value,
            field_name="fixed_cost_per_day",
            precision=12,
            scale=2,
        )

    @field_validator("maintenance_cost_per_mile")
    @classmethod
    def validate_maintenance_cost(cls, value: Decimal | None) -> Decimal | None:
        return _validate_decimal(
            value,
            field_name="maintenance_cost_per_mile",
            precision=8,
            scale=4,
        )

    @field_validator("driver_pay_rate")
    @classmethod
    def validate_driver_pay_rate(cls, value: Decimal | None) -> Decimal | None:
        return _validate_decimal(
            value,
            field_name="driver_pay_rate",
            precision=12,
            scale=4,
        )

    @model_validator(mode="after")
    def validate_vehicle_profile(self):
        if (
            self.gvwr_lbs is not None
            and self.payload_capacity_lbs is not None
            and self.payload_capacity_lbs > self.gvwr_lbs
        ):
            raise ValueError("payload_capacity_lbs cannot exceed gvwr_lbs")
        if (
            self.driver_pay_type == "percentage"
            and self.driver_pay_rate is not None
            and self.driver_pay_rate > Decimal("100")
        ):
            raise ValueError("percentage driver_pay_rate cannot exceed 100")
        return self


class TruckUpdate(TruckCreate):
    unit_number: Annotated[str | None, Field(min_length=1, max_length=30)] = None
    make: Annotated[str | None, Field(min_length=1, max_length=100)] = None
    model: Annotated[str | None, Field(min_length=1, max_length=100)] = None
    year: int | None = Field(default=None, ge=1900, le=min(date.today().year + 2, 2100))
    equipment_type: EquipmentType | None = None
    fuel_type: Annotated[str | None, Field(min_length=1, max_length=20)] = None
    status: TruckStatus | None = None
    has_liftgate: bool | None = None
    has_reefer: bool | None = None

    @model_validator(mode="after")
    def status_is_not_updated_here(self):
        if "status" in self.model_fields_set:
            raise ValueError("status must be changed through the status endpoint")
        return self


class TruckStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: TruckStatus


class TruckResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    unit_number: str
    make: str
    model: str
    year: int
    vin: str | None
    license_plate: str | None
    registration_state: str | None
    equipment_type: str
    ownership_type: str | None
    fuel_type: str
    gvwr_lbs: int | None
    payload_capacity_lbs: int | None
    odometer_miles: int | None
    status: str
    has_liftgate: bool
    has_reefer: bool
    average_mpg: Decimal | None
    fixed_cost_per_day: Decimal | None
    maintenance_cost_per_mile: Decimal | None
    driver_pay_type: str | None
    driver_pay_rate: Decimal | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class TruckListResponse(BaseModel):
    items: list[TruckResponse]
    total: int
    limit: int
    offset: int


class TruckOperatingProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    unit_number: str
    make: str
    model: str
    year: int
    fuel_type: str
    average_mpg: Decimal | None
    fixed_cost_per_day: Decimal | None
    maintenance_cost_per_mile: Decimal | None
    driver_pay_type: str | None
    driver_pay_rate: Decimal | None
