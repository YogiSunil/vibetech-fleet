from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.truck import TruckCreate, TruckUpdate


def valid_truck(**overrides):
    payload = {
        "unit_number": " unit 01 ",
        "make": "Freightliner",
        "model": "M2",
        "year": 2024,
        "equipment_type": "straight_truck",
    }
    payload.update(overrides)
    return payload


def test_create_normalizes_vehicle_identifiers():
    truck = TruckCreate.model_validate(
        valid_truck(
            vin="1m8gdm9axkp042788",
            license_plate=" ab 123 ",
            registration_state=" ca ",
        )
    )

    assert truck.unit_number == "UNIT 01"
    assert truck.vin == "1M8GDM9AXKP042788"
    assert truck.license_plate == "AB 123"
    assert truck.registration_state == "CA"
    assert truck.status == "available"
    assert truck.fuel_type == "diesel"


@pytest.mark.parametrize(
    "values",
    [
        {"unit_number": " \t "},
        {"make": " "},
        {"model": "\n"},
        {"equipment_type": "box_truck"},
        {"status": "in_transit"},
        {"year": 1899},
        {"year": 2101},
        {"vin": "1M8GDM9AXKP04278I"},
        {"average_mpg": "0"},
        {"average_mpg": "-1"},
        {"average_mpg": "12345"},
        {"average_mpg": "12.345"},
        {"fixed_cost_per_day": "-0.01"},
        {"fixed_cost_per_day": "1.001"},
        {"maintenance_cost_per_mile": "-0.0001"},
        {"odometer_miles": -1},
        {"gvwr_lbs": 0},
        {"payload_capacity_lbs": 0},
        {"gvwr_lbs": 10000, "payload_capacity_lbs": 10001},
        {"driver_pay_type": "hourly"},
        {"driver_pay_type": "percentage", "driver_pay_rate": "100.0001"},
    ],
)
def test_invalid_truck_inputs_are_rejected(values):
    with pytest.raises(ValidationError):
        TruckCreate.model_validate(valid_truck(**values))


def test_valid_operating_costs_use_decimal_values():
    truck = TruckCreate.model_validate(
        valid_truck(
            average_mpg="7.25",
            fixed_cost_per_day="145.00",
            maintenance_cost_per_mile="0.1250",
            driver_pay_type="per_mile",
            driver_pay_rate="0.7200",
        )
    )

    assert truck.average_mpg == Decimal("7.25")
    assert truck.fixed_cost_per_day == Decimal("145.00")
    assert truck.maintenance_cost_per_mile == Decimal("0.1250")
    assert truck.driver_pay_rate == Decimal("0.7200")


def test_percentage_compensation_accepts_one_hundred():
    truck = TruckCreate.model_validate(
        valid_truck(driver_pay_type="percentage", driver_pay_rate="100.0000")
    )

    assert truck.driver_pay_rate == Decimal("100.0000")


def test_partial_patch_preserves_omitted_and_explicit_null_fields():
    omitted = TruckUpdate.model_validate({"unit_number": "new-1"})
    explicit_null = TruckUpdate.model_validate({"vin": None})

    assert omitted.model_dump(exclude_unset=True) == {
        "unit_number": "NEW-1"
    }
    assert explicit_null.model_fields_set == {"vin"}
    assert explicit_null.model_dump(exclude_unset=True) == {"vin": None}


@pytest.mark.parametrize(
    "values",
    [
        {"organization_id": "00000000-0000-0000-0000-000000000001"},
        {"id": "00000000-0000-0000-0000-000000000001"},
        {"created_at": "2026-01-01T00:00:00Z"},
        {"updated_at": "2026-01-01T00:00:00Z"},
        {"status": "inactive"},
        {"unexpected": True},
    ],
)
def test_update_rejects_fields_outside_detail_patch_contract(values):
    with pytest.raises(ValidationError):
        TruckUpdate.model_validate(values)


def test_create_rejects_client_supplied_identity_and_tenant_fields():
    with pytest.raises(ValidationError):
        TruckCreate.model_validate(
            valid_truck(
                organization_id="00000000-0000-0000-0000-000000000001"
            )
        )
