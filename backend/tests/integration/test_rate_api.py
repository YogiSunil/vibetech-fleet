from decimal import Decimal

import pytest
from sqlalchemy.orm import object_session

from test_financial_api import financial_clients


@pytest.fixture
def rate_context(financial_clients):
    clients, anonymous, orgs, users, delivered, booked, truck, foreign_truck = financial_clients
    truck.average_mpg = Decimal("10")
    truck.fixed_cost_per_day = Decimal("100")
    truck.maintenance_cost_per_mile = Decimal("0.1")
    truck.driver_pay_type = "per_mile"
    truck.driver_pay_rate = Decimal("0.5")
    object_session(truck).flush()
    request = {
        "truck_id": str(truck.id), "loaded_miles": "800", "deadhead_miles": "100",
        "repositioning_miles": "100", "trip_days": "2", "fuel_price_per_gallon": "4",
        "factoring_fee_percent": "5", "desired_margin_percent": "15",
        "reefer_fuel_cost": "50", "toll_cost": "20", "other_trip_cost": "30",
    }
    return clients, anonymous, truck, foreign_truck, request


def calculate(client, request, **changes):
    return client.post("/api/v1/rate-calculator/calculate", json={**request, **changes})


def test_rate_basics_and_no_profile_write(rate_context):
    (admin, employee, _, _), anonymous, truck, foreign, request = rate_context
    assert calculate(anonymous, request).status_code == 401
    response = calculate(admin, request, broker_offer="1700")
    assert response.status_code == 200
    data = response.json()
    assert data["total_miles"] == "1000"
    assert data["estimated_fuel_gallons"] == "100.0000"
    assert data["breakdown"] == {
        "fuel_cost": "400.00", "maintenance_reserve": "100.00",
        "driver_compensation": "500.00", "allocated_fixed_cost": "200.00",
        "reefer_fuel_cost": "50.00", "toll_cost": "20.00",
        "other_trip_cost": "30.00", "base_trip_cost": "1300.00",
    }
    assert data["break_even_freight_rate"] == "1368.43"
    assert data["target_freight_rate"] == "1625.00"
    assert data["offer"]["factoring_cost"] == "85.00"
    assert data["offer"]["estimated_surplus"] == "315.00"
    assert data["offer"]["evaluation"] == "meets_target"
    assert calculate(employee, request, fixed_cost_per_day="0").status_code == 200
    assert calculate(admin, request, truck_id=str(foreign.id)).status_code == 404
    session = object_session(truck)
    session.expire(truck)
    assert truck.fixed_cost_per_day == Decimal("100")
    assert truck.driver_pay_rate == Decimal("0.5")


@pytest.mark.parametrize(("pay_type", "rate", "manual", "expected"), [
    ("per_mile", "0.5", None, "500.00"),
    ("per_day", "250", None, "500.00"),
    ("per_load", "600", None, "600.00"),
    ("manual", None, "700", "700.00"),
])
def test_driver_pay_methods(rate_context, pay_type, rate, manual, expected):
    admin = rate_context[0][0]
    request = rate_context[-1]
    changes = {"driver_pay_type": pay_type}
    if rate is not None:
        changes["driver_pay_rate"] = rate
    if manual is not None:
        changes["manual_driver_cost"] = manual
    response = calculate(admin, request, **changes)
    assert response.status_code == 200
    assert response.json()["breakdown"]["driver_compensation"] == expected


def test_percentage_compensation_and_offer_thresholds(rate_context):
    admin = rate_context[0][0]
    request = rate_context[-1]
    changes = {"driver_pay_type": "percentage", "driver_pay_rate": "20"}
    response = calculate(admin, request, **changes)
    assert response.status_code == 200
    data = response.json()
    assert data["breakdown"]["base_trip_cost"] == "800.00"
    assert data["breakdown"]["driver_compensation"] is None
    assert data["offer"] is None
    assert data["break_even_freight_rate"] == "1066.67"
    assert data["target_freight_rate"] == "1333.34"
    for offer, evaluation in [("1066.66", "below_break_even"), ("1066.67", "negotiate"),
                              ("1200", "negotiate"), ("1333.34", "meets_target")]:
        data = calculate(admin, request, broker_offer=offer, **changes).json()["offer"]
        assert data["evaluation"] == evaluation
    data = calculate(admin, request, broker_offer="1200", **changes).json()["offer"]
    assert data["driver_compensation"] == "240.00"
    assert data["factoring_cost"] == "60.00"
    assert data["estimated_surplus"] == "100.00"
    assert calculate(admin, request, broker_offer="0", **changes).json()["offer"]["estimated_margin_percent"] is None


@pytest.mark.parametrize("changes", [
    {"loaded_miles": "0"}, {"deadhead_miles": "-1"}, {"trip_days": "0"},
    {"average_mpg": "0"}, {"fuel_price_per_gallon": "-1"},
    {"broker_offer": "-1"}, {"broker_offer": "NaN"}, {"fuel_price_per_gallon": "Infinity"},
    {"driver_pay_type": "invalid"}, {"driver_pay_type": "manual"},
    {"driver_pay_type": "percentage", "driver_pay_rate": "101"},
    {"driver_pay_type": "percentage", "driver_pay_rate": "80"},
    {"factoring_fee_percent": "100"}, {"desired_margin_percent": "95"},
    {"loaded_miles": "1.001"}, {"average_mpg": None},
])
def test_invalid_rate_inputs(rate_context, changes):
    assert calculate(rate_context[0][0], rate_context[-1], **changes).status_code == 422


def test_missing_assumptions_and_explicit_zero(rate_context):
    admin, truck, request = rate_context[0][0], rate_context[2], rate_context[-1]
    truck.fixed_cost_per_day = None
    object_session(truck).flush()
    assert calculate(admin, request).status_code == 422
    data = calculate(admin, request, allocated_fixed_cost_override="0", driver_pay_rate="0").json()
    assert data["breakdown"]["allocated_fixed_cost"] == "0.00"
    assert data["breakdown"]["driver_compensation"] == "0.00"


def test_csrf_and_fixed_cost_override(rate_context):
    admin = rate_context[0][0]
    request = rate_context[-1]
    assert admin.post("/api/v1/rate-calculator/calculate", json=request,
                      headers={"Origin": "https://not-allowed.example"}).status_code == 403
    data = calculate(admin, request, allocated_fixed_cost_override="42.50").json()
    assert data["breakdown"]["allocated_fixed_cost"] == "42.50"
    assert data["effective_profile"]["sources"]["average_mpg"] == "truck_profile"
    data = calculate(admin, request, average_mpg="20").json()
    assert data["breakdown"]["fuel_cost"] == "200.00"
    assert data["effective_profile"]["sources"]["average_mpg"] == "request"
