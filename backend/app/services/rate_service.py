from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP, localcontext
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.db.errors import database_operation
from app.schemas.rate import EffectiveProfile, OfferResult, RateBreakdown, RateRequest, RateResponse
from app.services.truck_service import get_operating_profile


CENT = Decimal("0.01")
FOUR_PLACES = Decimal("0.0001")


def _display(value: Decimal, unit: Decimal = CENT) -> Decimal:
    return value.quantize(unit, rounding=ROUND_HALF_UP)


@database_operation
def calculate_rate(db: Session, organization_id: UUID, currency: str, request: RateRequest) -> RateResponse:
    profile = get_operating_profile(db, organization_id, request.truck_id)
    fields = ("average_mpg", "fixed_cost_per_day", "maintenance_cost_per_mile",
              "driver_pay_type", "driver_pay_rate")
    values = {}
    sources = {}
    for field in fields:
        supplied = field in request.model_fields_set
        values[field] = getattr(request, field) if supplied else getattr(profile, field)
        sources[field] = "request" if supplied else "truck_profile"

    for field in ("average_mpg", "maintenance_cost_per_mile", "driver_pay_type"):
        if values[field] is None:
            raise HTTPException(status_code=422, detail=f"Missing required operating assumption: {field}")
    if request.allocated_fixed_cost_override is None and values["fixed_cost_per_day"] is None:
        raise HTTPException(status_code=422, detail="Missing required operating assumption: fixed_cost_per_day")
    if values["driver_pay_type"] == "manual":
        if request.manual_driver_cost is None:
            raise HTTPException(status_code=422, detail="manual_driver_cost is required for manual compensation")
    elif values["driver_pay_rate"] is None:
        raise HTTPException(status_code=422, detail="Missing required operating assumption: driver_pay_rate")
    if values["driver_pay_type"] == "percentage" and values["driver_pay_rate"] > 100:
        raise HTTPException(status_code=422, detail="Percentage driver compensation cannot exceed 100")
    for field in ("fixed_cost_per_day", "driver_pay_rate"):
        if values[field] is None:
            sources[field] = "not_required"

    effective = EffectiveProfile(**values, sources=sources)
    with localcontext() as ctx:
        ctx.prec = 48
        miles = request.loaded_miles + request.deadhead_miles + request.repositioning_miles
        gallons = miles / effective.average_mpg
        fuel = gallons * request.fuel_price_per_gallon
        maintenance = miles * effective.maintenance_cost_per_mile
        fixed = request.allocated_fixed_cost_override
        if fixed is None:
            fixed = effective.fixed_cost_per_day * request.trip_days
        rate = effective.driver_pay_rate
        pay_type = effective.driver_pay_type
        driver = None
        percent = Decimal("0")
        if pay_type == "percentage":
            percent = rate / 100
        elif pay_type == "manual":
            driver = request.manual_driver_cost
        elif pay_type == "per_mile":
            driver = miles * rate
        elif pay_type == "per_day":
            driver = request.trip_days * rate
        else:
            driver = rate
        base = fuel + maintenance + fixed + request.reefer_fuel_cost + request.toll_cost + request.other_trip_cost + (driver or Decimal("0"))
        fee = request.factoring_fee_percent / 100
        margin = request.desired_margin_percent / 100
        denominator = Decimal("1") - fee - percent
        if denominator <= 0 or denominator - margin <= 0:
            raise HTTPException(status_code=422, detail="Combined percentages must leave a positive denominator")
        break_even = (base / denominator).quantize(CENT, rounding=ROUND_CEILING)
        target = (base / (denominator - margin)).quantize(CENT, rounding=ROUND_CEILING)
        offer_result = None
        if request.broker_offer is not None:
            offer = request.broker_offer
            driver_at_offer = offer * percent if pay_type == "percentage" else driver
            factoring = offer * fee
            total_cost = base + (driver_at_offer if pay_type == "percentage" else Decimal("0")) + factoring
            surplus = offer - total_cost
            evaluation = "meets_target" if offer >= target else "negotiate" if offer >= break_even else "below_break_even"
            offer_result = OfferResult(
                offered_freight_rate=_display(offer), offer_per_loaded_mile=_display(offer / request.loaded_miles, FOUR_PLACES),
                offer_per_total_mile=_display(offer / miles, FOUR_PLACES), factoring_cost=_display(factoring),
                driver_compensation=_display(driver_at_offer), total_estimated_cost=_display(total_cost),
                estimated_surplus=_display(surplus),
                estimated_margin_percent=_display(surplus / offer * 100, FOUR_PLACES) if offer else None,
                evaluation=evaluation,
            )
        return RateResponse(
            truck_id=profile.id, unit_number=profile.unit_number, currency=currency, effective_profile=effective,
            trip_days=request.trip_days, fuel_price_per_gallon=request.fuel_price_per_gallon,
            factoring_fee_percent=request.factoring_fee_percent, desired_margin_percent=request.desired_margin_percent,
            loaded_miles=request.loaded_miles, deadhead_miles=request.deadhead_miles,
            repositioning_miles=request.repositioning_miles, total_miles=miles,
            estimated_fuel_gallons=_display(gallons, FOUR_PLACES),
            breakdown=RateBreakdown(fuel_cost=_display(fuel), maintenance_reserve=_display(maintenance),
                driver_compensation=_display(driver) if driver is not None else None,
                allocated_fixed_cost=_display(fixed), reefer_fuel_cost=_display(request.reefer_fuel_cost),
                toll_cost=_display(request.toll_cost), other_trip_cost=_display(request.other_trip_cost), base_trip_cost=_display(base)),
            break_even_freight_rate=break_even, target_freight_rate=target,
            break_even_per_loaded_mile=_display(break_even / request.loaded_miles, FOUR_PLACES),
            break_even_per_total_mile=_display(break_even / miles, FOUR_PLACES),
            target_per_loaded_mile=_display(target / request.loaded_miles, FOUR_PLACES),
            target_per_total_mile=_display(target / miles, FOUR_PLACES), offer=offer_result,
        )
