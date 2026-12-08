from concurrent.futures import ThreadPoolExecutor, TimeoutError
from decimal import Decimal
from threading import Barrier, Event
from time import sleep
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import engine
from app.models import Organization, Truck
from app.schemas.truck import TruckCreate, TruckUpdate
from app.services.truck_service import (
    _get_truck,
    _commit_or_conflict,
    create_truck,
    get_truck,
    update_truck,
    update_truck_status,
)


@pytest.fixture
def committed_truck():
    with Session(engine, expire_on_commit=False) as db:
        org = Organization(name="Fictional concurrent fleet", timezone="UTC", currency="USD")
        db.add(org)
        db.commit()
        truck = create_truck(
            db, org.id,
            TruckCreate(
                unit_number=f"TEST-{uuid4().hex[:8]}",
                make="Example", model="Example", year=2024, equipment_type="other",
                gvwr_lbs=10000, payload_capacity_lbs=8000,
                driver_pay_type="per_mile", driver_pay_rate=Decimal("150"),
            ),
        )
        return org.id, truck.id


@pytest.mark.parametrize(
    "first,second,expected_field,expected",
    [
        ({"gvwr_lbs": 12000}, {"payload_capacity_lbs": 11000}, "payload_capacity_lbs", 11000),
        ({"driver_pay_rate": "90"}, {"driver_pay_type": "percentage"}, "driver_pay_type", "percentage"),
    ],
)
def test_locked_updates_validate_fresh_profile(committed_truck, first, second, expected_field, expected):
    org_id, truck_id = committed_truck
    started = Event()

    def concurrent_update():
        with Session(engine, expire_on_commit=False) as db:
            stale = get_truck(db, org_id, truck_id)
            started.set()
            result = update_truck(db, org_id, truck_id, TruckUpdate(**second))
            assert stale is result
            return result

    with Session(engine, expire_on_commit=False) as first_db, ThreadPoolExecutor(max_workers=1) as pool:
        _get_truck(first_db, org_id, truck_id, for_update=True)
        try:
            future = pool.submit(concurrent_update)
            assert started.wait(5)
            with pytest.raises(TimeoutError):
                future.result(timeout=0.2)
            update_truck(first_db, org_id, truck_id, TruckUpdate(**first))
            assert getattr(future.result(timeout=5), expected_field) == expected
        finally:
            first_db.rollback()

    with Session(engine) as verify:
        saved = get_truck(verify, org_id, truck_id)
        assert getattr(saved, expected_field) == expected


def test_status_update_waits_for_row_lock(committed_truck):
    org_id, truck_id = committed_truck
    started = Event()

    def change_status():
        with Session(engine, expire_on_commit=False) as db:
            started.set()
            return update_truck_status(db, org_id, truck_id, "maintenance").status

    with Session(engine) as first_db, ThreadPoolExecutor(max_workers=1) as pool:
        _get_truck(first_db, org_id, truck_id, for_update=True)
        try:
            future = pool.submit(change_status)
            assert started.wait(5)
            with pytest.raises(TimeoutError):
                future.result(timeout=0.2)
            first_db.rollback()
            assert future.result(timeout=5) == "maintenance"
        finally:
            first_db.rollback()


@pytest.mark.parametrize(
    "initial,first,second",
    [
        ({}, {"gvwr_lbs": 9000}, {"payload_capacity_lbs": 9500}),
        (
            {"driver_pay_rate": "90"},
            {"driver_pay_type": "percentage"},
            {"driver_pay_rate": "150"},
        ),
    ],
)
def test_locked_updates_reject_profile_made_invalid_by_prior_commit(
    committed_truck, initial, first, second
):
    org_id, truck_id = committed_truck
    with Session(engine, expire_on_commit=False) as setup:
        if initial:
            update_truck(setup, org_id, truck_id, TruckUpdate(**initial))
    started = Event()

    def concurrent_update():
        with Session(engine, expire_on_commit=False) as db:
            stale = get_truck(db, org_id, truck_id)
            started.set()
            with pytest.raises(HTTPException) as result:
                update_truck(db, org_id, truck_id, TruckUpdate(**second))
            assert result.value.status_code == 422
            assert db.scalar(select(Organization.id).where(Organization.id == org_id)) == org_id
            assert stale.id == truck_id

    with Session(engine, expire_on_commit=False) as first_db, ThreadPoolExecutor(max_workers=1) as pool:
        _get_truck(first_db, org_id, truck_id, for_update=True)
        try:
            future = pool.submit(concurrent_update)
            assert started.wait(5)
            with pytest.raises(TimeoutError):
                future.result(timeout=0.2)
            update_truck(first_db, org_id, truck_id, TruckUpdate(**first))
            future.result(timeout=5)
        finally:
            first_db.rollback()
    with Session(engine, expire_on_commit=False) as db:
        assert update_truck_status(db, org_id, truck_id, "maintenance").status == "maintenance"


def test_concurrent_duplicate_creation_returns_one_conflict(committed_truck):
    org_id, _ = committed_truck
    barrier = Barrier(2)
    unit_number = f"RACE-{uuid4().hex[:8]}"

    def create(_):
        with Session(engine, expire_on_commit=False) as db:
            barrier.wait(timeout=5)
            try:
                create_truck(
                    db, org_id,
                    TruckCreate(unit_number=unit_number, make="Example", model="Example", year=2024, equipment_type="other"),
                )
                return 201
            except HTTPException as error:
                assert db.scalar(select(Organization.id).where(Organization.id == org_id)) == org_id
                return error.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(create, range(2))) == [201, 409]


def test_committed_update_persists_and_changes_timestamp(committed_truck):
    org_id, truck_id = committed_truck
    with Session(engine) as db:
        before = get_truck(db, org_id, truck_id).updated_at
    sleep(0.05)
    with Session(engine, expire_on_commit=False) as db:
        update_truck(db, org_id, truck_id, TruckUpdate(notes="committed update"))
    with Session(engine) as db:
        reloaded = get_truck(db, org_id, truck_id)
        assert reloaded.notes == "committed update"
        assert reloaded.updated_at > before


def test_real_check_violation_maps_to_422_and_session_recovers(committed_truck):
    org_id, truck_id = committed_truck
    with Session(engine, expire_on_commit=False) as db:
        truck = get_truck(db, org_id, truck_id)
        truck.gvwr_lbs = 1
        with pytest.raises(HTTPException) as result:
            _commit_or_conflict(db)
        assert result.value.status_code == 422
        assert get_truck(db, org_id, truck_id).gvwr_lbs == 10000


def test_real_foreign_key_violation_is_safe_and_session_recovers(committed_truck, caplog):
    org_id, _ = committed_truck
    with Session(engine, expire_on_commit=False) as db:
        db.add(Truck(
            organization_id=uuid4(), unit_number="FK-TEST",
            make="Example", model="Example", year=2024, equipment_type="other",
        ))
        with pytest.raises(HTTPException) as result:
            _commit_or_conflict(db)
        assert result.value.status_code == 500
        assert "FOREIGN KEY" not in result.value.detail
        assert "FK-TEST" not in caplog.text
        assert db.scalar(select(Organization.id).where(Organization.id == org_id)) == org_id
