from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.truck import DriverPayType


Mileage = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2, allow_inf_nan=False)]
Cost = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2, allow_inf_nan=False)]
Rate = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=4, allow_inf_nan=False)]
Percent = Annotated[Decimal, Field(ge=0, le=100, max_digits=7, decimal_places=4, allow_inf_nan=False)]


class RateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    truck_id: UUID
    loaded_miles: Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2, allow_inf_nan=False)]
    deadhead_miles: Mileage = Decimal("0")
    repositioning_miles: Mileage = Decimal("0")
    trip_days: Annotated[Decimal, Field(gt=0, le=365, max_digits=7, decimal_places=2, allow_inf_nan=False)]
    fuel_price_per_gallon: Rate
    average_mpg: Annotated[Decimal, Field(gt=0, max_digits=6, decimal_places=2, allow_inf_nan=False)] | None = None
    driver_pay_type: DriverPayType | None = None
    driver_pay_rate: Rate | None = None
    manual_driver_cost: Cost | None = None
    fixed_cost_per_day: Cost | None = None
    allocated_fixed_cost_override: Cost | None = None
    maintenance_cost_per_mile: Rate | None = None
    reefer_fuel_cost: Cost = Decimal("0")
    toll_cost: Cost = Decimal("0")
    other_trip_cost: Cost = Decimal("0")
    factoring_fee_percent: Percent = Decimal("0")
    desired_margin_percent: Percent = Decimal("0")
    broker_offer: Cost | None = None

    @model_validator(mode="after")
    def reject_null_overrides(self):
        for field in ("average_mpg", "driver_pay_type", "driver_pay_rate", "manual_driver_cost",
                      "fixed_cost_per_day", "allocated_fixed_cost_override",
                      "maintenance_cost_per_mile", "broker_offer"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null when supplied")
        return self


class EffectiveProfile(BaseModel):
    average_mpg: Decimal
    fixed_cost_per_day: Decimal | None
    maintenance_cost_per_mile: Decimal
    driver_pay_type: DriverPayType
    driver_pay_rate: Decimal | None
    sources: dict[str, Literal["request", "truck_profile", "not_required"]]


class RateBreakdown(BaseModel):
    fuel_cost: Decimal
    maintenance_reserve: Decimal
    driver_compensation: Decimal | None
    allocated_fixed_cost: Decimal
    reefer_fuel_cost: Decimal
    toll_cost: Decimal
    other_trip_cost: Decimal
    base_trip_cost: Decimal


class OfferResult(BaseModel):
    offered_freight_rate: Decimal
    offer_per_loaded_mile: Decimal
    offer_per_total_mile: Decimal
    factoring_cost: Decimal
    driver_compensation: Decimal
    total_estimated_cost: Decimal
    estimated_surplus: Decimal
    estimated_margin_percent: Decimal | None
    evaluation: Literal["meets_target", "negotiate", "below_break_even"]


class RateResponse(BaseModel):
    truck_id: UUID
    unit_number: str
    currency: str
    effective_profile: EffectiveProfile
    trip_days: Decimal
    fuel_price_per_gallon: Decimal
    factoring_fee_percent: Decimal
    desired_margin_percent: Decimal
    loaded_miles: Decimal
    deadhead_miles: Decimal
    repositioning_miles: Decimal
    total_miles: Decimal
    estimated_fuel_gallons: Decimal
    breakdown: RateBreakdown
    break_even_freight_rate: Decimal
    target_freight_rate: Decimal
    break_even_per_loaded_mile: Decimal
    break_even_per_total_mile: Decimal
    target_per_loaded_mile: Decimal
    target_per_total_mile: Decimal
    offer: OfferResult | None
