from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import engine
from app.models import Organization, Truck
from app.schemas.truck import TruckCreate


@pytest.fixture
def db():
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    try:
        yield session
    finally:
        session.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()


@pytest.fixture
def organizations(db):
    first = Organization(
        name="Fictional Fleet Alpha",
        timezone="America/Chicago",
        currency="USD",
    )
    second = Organization(
        name="Fictional Fleet Beta",
        timezone="America/Chicago",
        currency="USD",
    )
    db.add_all([first, second])
    db.flush()
    return first, second


def make_truck(db, organization_id, unit_number="UNIT-1", **values):
    data = TruckCreate.model_validate(
        {
            "unit_number": unit_number,
            "make": "Freightliner",
            "model": "M2",
            "year": 2024,
            "equipment_type": "straight_truck",
            **values,
        }
    )
    truck = Truck(organization_id=organization_id, **data.model_dump())
    db.add(truck)
    db.flush()
    return truck


def test_truck_persists_operating_profile_and_timezone_timestamps(
    db,
    organizations,
):
    organization, _ = organizations
    truck = make_truck(
        db,
        organization.id,
        average_mpg=Decimal("7.25"),
        fixed_cost_per_day=Decimal("125.50"),
        maintenance_cost_per_mile=Decimal("0.1250"),
        driver_pay_type="per_mile",
        driver_pay_rate=Decimal("0.7500"),
    )

    truck_id = truck.id
    db.expunge_all()
    loaded = db.scalar(select(Truck).where(Truck.id == truck_id))

    assert loaded is not None
    assert loaded.average_mpg == Decimal("7.25")
    assert loaded.fixed_cost_per_day == Decimal("125.50")
    assert loaded.maintenance_cost_per_mile == Decimal("0.1250")
    assert loaded.driver_pay_rate == Decimal("0.7500")
    assert loaded.created_at.tzinfo is not None
    assert loaded.updated_at.tzinfo is not None
    assert loaded.status == "available"
    assert loaded.fuel_type == "diesel"
    assert loaded.has_liftgate is False
    assert loaded.has_reefer is False


def test_unit_number_is_unique_per_organization_but_not_across_tenants(
    db,
    organizations,
):
    first, second = organizations
    make_truck(db, first.id, unit_number="SAME")
    make_truck(db, second.id, unit_number="SAME")
    savepoint = db.begin_nested()
    db.add(
        Truck(
            organization_id=first.id,
            unit_number="SAME",
            make="Freightliner",
            model="M2",
            year=2024,
            equipment_type="straight_truck",
        )
    )

    with pytest.raises(IntegrityError):
        db.flush()
    savepoint.rollback()


@pytest.mark.parametrize(
    "field,value",
    [
        ("equipment_type", "invalid"),
        ("status", "moving"),
        ("driver_pay_type", "hourly"),
        ("year", 1800),
        ("average_mpg", Decimal("0")),
        ("fixed_cost_per_day", Decimal("-1")),
        ("maintenance_cost_per_mile", Decimal("-0.0001")),
        ("driver_pay_rate", Decimal("-1")),
        ("odometer_miles", -1),
        ("gvwr_lbs", 0),
        ("payload_capacity_lbs", 0),
        ("driver_pay_rate", Decimal("100.0001")),
    ],
)
def test_database_check_constraints_reject_invalid_values(
    db,
    organizations,
    field,
    value,
):
    organization, _ = organizations
    values = {field: value}
    if field == "driver_pay_rate":
        values["driver_pay_type"] = "percentage"
    values = {
        "year": 2024,
        "equipment_type": "straight_truck",
        **values,
    }
    savepoint = db.begin_nested()
    db.add(
        Truck(
            organization_id=organization.id,
            unit_number=f"INVALID-{uuid4().hex[:8]}",
            make="Freightliner",
            model="M2",
            **values,
        )
    )

    with pytest.raises(IntegrityError):
        db.flush()
    savepoint.rollback()


def test_database_rejects_payload_greater_than_gvwr(db, organizations):
    organization, _ = organizations
    savepoint = db.begin_nested()
    db.add(
        Truck(
            organization_id=organization.id,
            unit_number="BAD-WEIGHT",
            make="Freightliner",
            model="M2",
            year=2024,
            equipment_type="straight_truck",
            gvwr_lbs=10000,
            payload_capacity_lbs=10001,
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()
    savepoint.rollback()


def test_database_rejects_missing_organization(db):
    savepoint = db.begin_nested()
    db.add(
        Truck(
            organization_id=uuid4(),
            unit_number="NO-ORG",
            make="Freightliner",
            model="M2",
            year=2024,
            equipment_type="straight_truck",
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()
    savepoint.rollback()


@pytest.mark.parametrize("field", [
    "average_mpg", "fixed_cost_per_day", "maintenance_cost_per_mile", "driver_pay_rate",
])
def test_database_rejects_nan_truck_operating_values(db, organizations, field):
    organization, _ = organizations
    savepoint = db.begin_nested()
    db.add(Truck(
        organization_id=organization.id, unit_number=f"NAN-{uuid4().hex[:8]}",
        make="Example", model="Example", year=2024, equipment_type="other",
        **{field: Decimal("NaN")},
    ))
    with pytest.raises(IntegrityError) as error:
        db.flush()
    assert error.value.orig.diag.constraint_name == "ck_trucks_finite_numeric"
    savepoint.rollback()


def test_database_accepts_zero_cost_and_null_truck_operating_values(db, organizations):
    organization, _ = organizations
    truck = make_truck(db, organization.id, fixed_cost_per_day=0, maintenance_cost_per_mile=0, driver_pay_rate=0)
    assert truck.average_mpg is None
