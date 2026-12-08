from concurrent.futures import ThreadPoolExecutor, TimeoutError
from datetime import datetime, timezone
from decimal import Decimal
from threading import Barrier, Event
from uuid import uuid4
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import engine
from app.models import Customer, Load, Organization, Truck
from app.schemas.load import LoadCreate, LoadStatusUpdate, LoadUpdate
from app.services.load_service import _get_load, create_load, get_load, update_load, update_load_status
from app.services.truck_service import _get_truck, update_truck_status


@pytest.fixture
def resources():
    with Session(engine, expire_on_commit=False) as db:
        org = Organization(name="Fictional concurrent load fleet", timezone="UTC", currency="USD")
        db.add(org)
        db.commit()
        customer = Customer(organization_id=org.id, company_name="Fictional", customer_type="broker")
        truck = Truck(organization_id=org.id, unit_number=f"TEST-{uuid4().hex[:8]}", make="Example", model="Example", year=2024, equipment_type="other")
        db.add_all([customer, truck])
        db.commit()
        return org.id, customer.id, truck.id


def new_load(db, resources, number=None):
    org_id, customer_id, truck_id = resources
    data = LoadCreate(customer_id=customer_id, truck_id=truck_id, load_number=number or uuid4().hex, pickup_address="Origin", delivery_address="Destination", freight_rate="100")
    return create_load(db, org_id, data)


def test_concurrent_duplicate_load_creation(resources):
    org_id, _, _ = resources
    barrier = Barrier(2)
    number = uuid4().hex

    def create(_):
        with Session(engine, expire_on_commit=False) as db:
            barrier.wait(timeout=5)
            try:
                new_load(db, resources, number)
                return 201
            except HTTPException as error:
                assert db.scalar(select(Organization.id).where(Organization.id == org_id)) == org_id
                return error.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(create, range(2))) == [201, 409]
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Load).where(Load.organization_id == org_id, Load.load_number == number.upper())) == 1


def test_two_loads_cannot_dispatch_same_truck(resources):
    org_id, _, truck_id = resources
    with Session(engine, expire_on_commit=False) as db:
        ids = [new_load(db, resources).id, new_load(db, resources).id]
    barrier = Barrier(2)

    def dispatch(load_id):
        with Session(engine, expire_on_commit=False) as db:
            barrier.wait(timeout=5)
            try:
                update_load_status(db, org_id, load_id, LoadStatusUpdate(status="in_transit"))
                return 200
            except HTTPException as error:
                return error.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(dispatch, ids)) == [200, 409]
    with Session(engine) as db:
        states = list(db.scalars(select(Load.status).where(Load.id.in_(ids))))
        assert sorted(states) == ["booked", "in_transit"]
        assert db.scalar(select(func.count()).select_from(Load).where(Load.organization_id == org_id, Load.truck_id == truck_id, Load.status == "in_transit")) == 1
        assert _get_truck(db, org_id, truck_id).status == "dispatched"


def test_concurrent_terminal_transitions_serialize(resources):
    org_id, _, truck_id = resources
    with Session(engine, expire_on_commit=False) as db:
        load_id = new_load(db, resources).id
        update_load_status(db, org_id, load_id, LoadStatusUpdate(status="in_transit"))
    barrier = Barrier(2)

    def transition(target):
        with Session(engine, expire_on_commit=False) as db:
            barrier.wait(timeout=5)
            try:
                update_load_status(db, org_id, load_id, LoadStatusUpdate(status=target))
                return 200
            except HTTPException as error:
                return error.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(transition, ["delivered", "cancelled"])) == [200, 409]
    with Session(engine) as db:
        saved = get_load(db, org_id, load_id)
        assert saved.status in {"delivered", "cancelled"}
        assert saved.status != "delivered" or saved.actual_delivery_at is not None
        assert _get_truck(db, org_id, truck_id).status == "available"


def test_truck_deactivation_races_dispatch(resources):
    org_id, _, truck_id = resources
    with Session(engine, expire_on_commit=False) as db:
        load_id = new_load(db, resources).id
    started = Event()

    def dispatch():
        with Session(engine, expire_on_commit=False) as db:
            started.set()
            with pytest.raises(HTTPException) as result:
                update_load_status(db, org_id, load_id, LoadStatusUpdate(status="in_transit"))
            return result.value.status_code

    with Session(engine, expire_on_commit=False) as db, ThreadPoolExecutor(max_workers=1) as pool:
        _get_truck(db, org_id, truck_id, for_update=True)
        try:
            future = pool.submit(dispatch)
            assert started.wait(5)
            with pytest.raises(TimeoutError):
                future.result(timeout=0.2)
            update_truck_status(db, org_id, truck_id, "maintenance")
            assert future.result(timeout=5) == 409
        finally:
            db.rollback()
    with Session(engine) as db:
        assert get_load(db, org_id, load_id).status == "booked"
        assert _get_truck(db, org_id, truck_id).status == "maintenance"


def test_concurrent_load_updates_validate_locked_profile(resources):
    org_id, _, _ = resources
    with Session(engine, expire_on_commit=False) as db:
        load_id = new_load(db, resources).id
        update_load(db, org_id, load_id, LoadUpdate(delivery_at="2026-02-05T00:00:00Z"))
    started = Event()

    def update():
        with Session(engine, expire_on_commit=False) as db:
            stale = get_load(db, org_id, load_id)
            started.set()
            result = update_load(db, org_id, load_id, LoadUpdate(pickup_at="2026-02-06T00:00:00Z"))
            assert result is stale
            return result.pickup_at

    with Session(engine, expire_on_commit=False) as db, ThreadPoolExecutor(max_workers=1) as pool:
        _get_load(db, org_id, load_id, lock=True)
        try:
            future = pool.submit(update)
            assert started.wait(5)
            with pytest.raises(TimeoutError):
                future.result(timeout=0.2)
            update_load(db, org_id, load_id, LoadUpdate(delivery_at="2026-02-07T00:00:00Z"))
            assert future.result(timeout=5).day == 6
        finally:
            db.rollback()
    with Session(engine) as db:
        saved = get_load(db, org_id, load_id)
        assert saved.pickup_at.day == 6 and saved.delivery_at.day == 7


def test_cross_tenant_foreign_keys_are_enforced(resources):
    org_id, customer_id, truck_id = resources
    with Session(engine, expire_on_commit=False) as db:
        other = Organization(name="Fictional different org", timezone="UTC", currency="USD")
        db.add(other)
        db.commit()
        other_customer = Customer(organization_id=other.id, company_name="Fictional", customer_type="broker")
        db.add(other_customer)
        db.commit()
        for values in [
            {"organization_id": other.id, "customer_id": customer_id, "truck_id": None},
            {"organization_id": other.id, "customer_id": other_customer.id, "truck_id": truck_id},
        ]:
            db.add(Load(**values, load_number=uuid4().hex, pickup_address="Origin", delivery_address="Destination", freight_rate=100))
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()
            assert db.scalar(select(Organization.id).where(Organization.id == org_id)) == org_id


@pytest.mark.parametrize(
    "values",
    [
        {"freight_rate": -1},
        {"loaded_miles": -1},
        {"weight_lbs": 0},
        {"temperature_min_f": 10, "temperature_max_f": 9},
        {"status": "delivered"},
        {"status": "in_transit", "truck_id": None},
    ],
)
def test_load_database_checks_reject_invalid_values_and_recover(resources, values):
    org_id, customer_id, truck_id = resources
    fields = {
        "organization_id": org_id, "customer_id": customer_id, "truck_id": truck_id,
        "load_number": uuid4().hex, "pickup_address": "Origin",
        "delivery_address": "Destination", "freight_rate": 100,
    }
    fields.update(values)
    with Session(engine) as db:
        db.add(Load(**fields))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        assert db.scalar(select(Organization.id).where(Organization.id == org_id)) == org_id


@pytest.mark.parametrize("status", ["booked", "in_transit", "cancelled"])
def test_database_rejects_timestamp_for_non_delivered_status(resources, status):
    org_id, customer_id, truck_id = resources
    with Session(engine) as db:
        db.add(Load(
            organization_id=org_id, customer_id=customer_id, truck_id=truck_id,
            load_number=uuid4().hex, pickup_address="Origin", delivery_address="Destination",
            freight_rate=100, status=status, actual_delivery_at=datetime.now(timezone.utc),
        ))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        assert db.scalar(select(Organization.id).where(Organization.id == org_id)) == org_id


def test_failed_dispatch_rolls_back_both_records(resources):
    org_id, _, truck_id = resources
    with Session(engine, expire_on_commit=False) as db:
        load_id = new_load(db, resources).id
        def fail_after_flush(session):
            session.flush()
            raise IntegrityError("sql", {}, Exception())

        with patch("app.services.load_service._commit_load", side_effect=fail_after_flush):
            with pytest.raises(HTTPException) as result:
                update_load_status(db, org_id, load_id, LoadStatusUpdate(status="in_transit"))
        assert result.value.status_code == 500
    with Session(engine) as db:
        assert get_load(db, org_id, load_id).status == "booked"
        assert _get_truck(db, org_id, truck_id).status == "available"


def test_delivery_races_manual_status_change(resources):
    org_id, _, truck_id = resources
    with Session(engine, expire_on_commit=False) as db:
        load_id = new_load(db, resources).id
        update_load_status(db, org_id, load_id, LoadStatusUpdate(status="in_transit"))
    barrier = Barrier(2)

    def transition(which):
        with Session(engine, expire_on_commit=False) as db:
            barrier.wait(timeout=5)
            try:
                if which == "deliver":
                    update_load_status(db, org_id, load_id, LoadStatusUpdate(status="delivered"))
                else:
                    update_truck_status(db, org_id, truck_id, "maintenance")
                return 200
            except HTTPException as error:
                return error.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(transition, ["deliver", "maintenance"]))
    assert results[0] == 200 and results[1] in (200, 409)
    with Session(engine) as db:
        assert get_load(db, org_id, load_id).status == "delivered"
        assert _get_truck(db, org_id, truck_id).status == ("maintenance" if results[1] == 200 else "available")


def test_booked_cancellation_does_not_release_dispatched_truck(resources):
    org_id, _, truck_id = resources
    with Session(engine, expire_on_commit=False) as db:
        active_id = new_load(db, resources).id
        booked_id = new_load(db, resources).id
        update_load_status(db, org_id, active_id, LoadStatusUpdate(status="in_transit"))
        update_load_status(db, org_id, booked_id, LoadStatusUpdate(status="cancelled"))
    with Session(engine) as db:
        assert get_load(db, org_id, active_id).status == "in_transit"
        assert get_load(db, org_id, booked_id).status == "cancelled"
        assert _get_truck(db, org_id, truck_id).status == "dispatched"


@pytest.mark.parametrize("terminal", ["delivered", "cancelled"])
def test_repeated_terminal_status_does_not_release_new_assignment(resources, terminal):
    org_id, _, truck_id = resources
    with Session(engine, expire_on_commit=False) as db:
        first = new_load(db, resources).id
        second = new_load(db, resources).id
        update_load_status(db, org_id, first, LoadStatusUpdate(status="in_transit"))
        update_load_status(db, org_id, first, LoadStatusUpdate(status=terminal))
        update_load_status(db, org_id, second, LoadStatusUpdate(status="in_transit"))
        update_load_status(db, org_id, first, LoadStatusUpdate(status=terminal))
    with Session(engine) as db:
        assert get_load(db, org_id, second).status == "in_transit"
        assert _get_truck(db, org_id, truck_id).status == "dispatched"


@pytest.mark.parametrize("field", [
    "freight_rate", "additional_charges", "loaded_miles", "deadhead_miles",
    "repositioning_miles", "weight_lbs", "temperature_min_f", "temperature_max_f",
])
def test_load_database_rejects_nan(resources, field):
    org_id, customer_id, truck_id = resources
    values = {
        "organization_id": org_id, "customer_id": customer_id, "truck_id": truck_id,
        "load_number": uuid4().hex, "pickup_address": "Origin",
        "delivery_address": "Destination", "freight_rate": 100,
    }
    values[field] = Decimal("NaN")
    with Session(engine) as db:
        db.add(Load(**values))
        with pytest.raises(IntegrityError) as error:
            db.commit()
        assert error.value.orig.diag.constraint_name == "ck_loads_finite_numeric"
        db.rollback()
        assert db.scalar(select(Organization.id).where(Organization.id == org_id)) == org_id


def test_load_database_allows_nulls_zeros_and_negative_temperatures(resources):
    org_id, customer_id, truck_id = resources
    with Session(engine) as db:
        db.add(Load(
            organization_id=org_id, customer_id=customer_id, truck_id=truck_id,
            load_number=uuid4().hex, pickup_address="Origin", delivery_address="Destination",
            freight_rate=0, additional_charges=0, loaded_miles=0, deadhead_miles=0,
            repositioning_miles=0, temperature_min_f=-10, temperature_max_f=0,
        ))
        db.commit()
