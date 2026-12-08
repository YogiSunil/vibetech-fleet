from contextlib import ExitStack
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.core.config import settings
from app.core.security import create_access_token
from app.db.session import engine
from app.main import app
from app.models import Organization, User


ORIGIN = settings.allowed_origins_list[0]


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
def fleet(db):
    org_a = Organization(
        name="Fictional Fleet Alpha",
        timezone="America/Chicago",
        currency="USD",
    )
    org_b = Organization(
        name="Fictional Fleet Beta",
        timezone="America/Chicago",
        currency="USD",
    )
    db.add_all([org_a, org_b])
    db.flush()

    users = {}
    for organization, role, label in [
        (org_a, "admin", "alpha-admin"),
        (org_a, "employee", "alpha-employee"),
        (org_b, "admin", "beta-admin"),
        (org_b, "employee", "beta-employee"),
    ]:
        user = User(
            organization_id=organization.id,
            first_name="Fictional",
            last_name=label,
            email=f"{label}-{uuid4().hex}@example.test",
            password_hash="test-only-not-a-real-password-hash",
            role=role,
            is_active=True,
        )
        db.add(user)
        users[label] = user
    db.flush()

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        with ExitStack() as stack:
            def new_client():
                return stack.enter_context(TestClient(
                    app,
                    base_url=ORIGIN,
                    headers={"Origin": ORIGIN},
                ))

            client = new_client()
            clients = {}
            for label, user in users.items():
                authenticated = new_client()
                authenticated.cookies.set(
                    "access_token", create_access_token(user.id)
                )
                clients[label] = authenticated
            yield {
                "client": client,
                "clients": clients,
                "organizations": {"alpha": org_a, "beta": org_b},
                "users": users,
            }
    finally:
        app.dependency_overrides.pop(get_db, None)


def use_user(fleet, label):
    return fleet["clients"][label]


def create_payload(**overrides):
    payload = {
        "unit_number": "VTF-001",
        "make": "Freightliner",
        "model": "M2",
        "year": 2024,
        "equipment_type": "straight_truck",
        "average_mpg": "7.25",
        "fixed_cost_per_day": "125.50",
        "maintenance_cost_per_mile": "0.1250",
        "driver_pay_type": "per_mile",
        "driver_pay_rate": "0.7500",
    }
    payload.update(overrides)
    return payload


def create_truck(fleet, owner="alpha-admin", **overrides):
    client = use_user(fleet, owner)
    return client.post("/api/v1/trucks", json=create_payload(**overrides))


def test_truck_endpoints_require_authentication(fleet):
    client = fleet["client"]
    client.cookies.clear()

    assert client.get("/api/v1/trucks").status_code == 401
    assert client.post(
        "/api/v1/trucks",
        json=create_payload(),
    ).status_code == 401
    truck_id = uuid4()
    assert client.get(f"/api/v1/trucks/{truck_id}").status_code == 401
    assert client.patch(
        f"/api/v1/trucks/{truck_id}",
        json={"notes": "unauthorized"},
    ).status_code == 401
    assert client.patch(
        f"/api/v1/trucks/{truck_id}/status",
        json={"status": "inactive"},
    ).status_code == 401
    assert client.get(
        f"/api/v1/trucks/{truck_id}/operating-profile"
    ).status_code == 401


def test_admin_can_create_update_and_deactivate_truck(fleet):
    client = use_user(fleet, "alpha-admin")
    created = client.post("/api/v1/trucks", json=create_payload())

    assert created.status_code == 201
    truck = created.json()
    assert truck["organization_id"] == str(
        fleet["organizations"]["alpha"].id
    )
    assert truck["fixed_cost_per_day"] == "125.50"

    updated = client.patch(
        f"/api/v1/trucks/{truck['id']}",
        json={"notes": "Fictional unit", "odometer_miles": 1000},
    )
    assert updated.status_code == 200
    assert updated.json()["notes"] == "Fictional unit"

    deactivated = client.patch(
        f"/api/v1/trucks/{truck['id']}/status",
        json={"status": "inactive"},
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["status"] == "inactive"
    assert client.get(f"/api/v1/trucks/{truck['id']}").status_code == 200


def test_employee_can_read_but_cannot_write_trucks(fleet):
    truck = create_truck(fleet).json()
    client = use_user(fleet, "alpha-employee")

    assert client.get("/api/v1/trucks").status_code == 200
    assert client.get(f"/api/v1/trucks/{truck['id']}").status_code == 200
    assert client.get(
        f"/api/v1/trucks/{truck['id']}/operating-profile"
    ).status_code == 200
    assert client.post(
        "/api/v1/trucks",
        json=create_payload(unit_number="EMPLOYEE-UNIT"),
    ).status_code == 403
    assert client.patch(
        f"/api/v1/trucks/{truck['id']}",
        json={"notes": "not permitted"},
    ).status_code == 403
    assert client.patch(
        f"/api/v1/trucks/{truck['id']}/status",
        json={"status": "inactive"},
    ).status_code == 403


def test_duplicate_unit_number_returns_conflict(fleet):
    assert create_truck(fleet).status_code == 201

    duplicate = create_truck(
        fleet,
        unit_number=" vtf-001 ",
    )

    assert duplicate.status_code == 409
    assert duplicate.json()["detail"] == (
        "A truck with this unit number already exists"
    )


def test_input_validation_and_tenant_mass_assignment_are_rejected(fleet):
    client = use_user(fleet, "alpha-admin")
    invalid = client.post(
        "/api/v1/trucks",
        json=create_payload(equipment_type="unknown"),
    )
    assert invalid.status_code == 422

    mass_assignment = client.post(
        "/api/v1/trucks",
        json=create_payload(
            organization_id=str(fleet["organizations"]["beta"].id)
        ),
    )
    assert mass_assignment.status_code == 422


def test_patch_validates_merged_profile_and_allows_explicit_null(fleet):
    client = use_user(fleet, "alpha-admin")
    created = client.post(
        "/api/v1/trucks",
        json=create_payload(
            gvwr_lbs=10000,
            payload_capacity_lbs=8000,
            vin="1M8GDM9AXKP042788",
        ),
    )
    truck_id = created.json()["id"]

    invalid = client.patch(
        f"/api/v1/trucks/{truck_id}",
        json={"gvwr_lbs": 7000},
    )
    assert invalid.status_code == 422

    cleared = client.patch(
        f"/api/v1/trucks/{truck_id}",
        json={"vin": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["vin"] is None
    assert cleared.json()["gvwr_lbs"] == 10000
    assert cleared.json()["payload_capacity_lbs"] == 8000
    assert cleared.json()["unit_number"] == "VTF-001"


def test_listing_pagination_search_and_filters(fleet):
    create_truck(fleet, unit_number="ALPHA-1")
    create_truck(fleet, unit_number="ALPHA-2", equipment_type="tractor")
    client = use_user(fleet, "alpha-employee")
    admin = use_user(fleet, "alpha-admin")
    status_update = admin.patch(
        "/api/v1/trucks/"
        + client.get("/api/v1/trucks").json()["items"][0]["id"]
        + "/status",
        json={"status": "maintenance"},
    )
    assert status_update.status_code == 200

    page = client.get("/api/v1/trucks?limit=1&offset=0")
    assert page.status_code == 200
    assert page.json()["total"] == 2
    assert len(page.json()["items"]) == 1
    assert page.json()["items"][0]["unit_number"] == "ALPHA-1"

    searched = client.get("/api/v1/trucks?search=alpha-2")
    assert searched.json()["total"] == 1
    assert searched.json()["items"][0]["unit_number"] == "ALPHA-2"

    by_equipment = client.get(
        "/api/v1/trucks?equipment_type=tractor"
    )
    assert by_equipment.json()["total"] == 1

    by_status = client.get("/api/v1/trucks?status=maintenance")
    assert by_status.json()["total"] == 1


def test_operating_profile_is_limited_to_profile_and_identity_fields(fleet):
    truck = create_truck(fleet).json()
    profile = use_user(fleet, "alpha-employee").get(
        f"/api/v1/trucks/{truck['id']}/operating-profile"
    )

    assert profile.status_code == 200
    assert profile.json()["fixed_cost_per_day"] == "125.50"
    assert "organization_id" not in profile.json()
    assert "notes" not in profile.json()
    assert "status" not in profile.json()


def test_tenant_isolation_applies_to_lists_details_updates_and_profiles(fleet):
    first = create_truck(fleet, unit_number="SHARED-UNIT").json()
    second = create_truck(
        fleet,
        owner="beta-admin",
        unit_number="SHARED-UNIT",
    ).json()

    alpha = use_user(fleet, "alpha-admin")
    beta = use_user(fleet, "beta-admin")
    assert alpha.get("/api/v1/trucks").json()["total"] == 1
    assert beta.get("/api/v1/trucks").json()["total"] == 1

    for path in [
        f"/api/v1/trucks/{second['id']}",
        f"/api/v1/trucks/{second['id']}/operating-profile",
    ]:
        assert alpha.get(path).status_code == 404

    assert alpha.patch(
        f"/api/v1/trucks/{second['id']}",
        json={"notes": "unauthorized cross-tenant update"},
    ).status_code == 404
    assert alpha.patch(
        f"/api/v1/trucks/{second['id']}/status",
        json={"status": "inactive"},
    ).status_code == 404
    assert beta.get(f"/api/v1/trucks/{first['id']}").status_code == 404
    assert beta.patch(
        f"/api/v1/trucks/{first['id']}/status",
        json={"status": "inactive"},
    ).status_code == 404


def test_cross_organization_unit_numbers_are_independent(fleet):
    assert create_truck(fleet, unit_number="SAME").status_code == 201
    assert create_truck(
        fleet,
        owner="beta-admin",
        unit_number="SAME",
    ).status_code == 201


def test_csrf_blocks_write_requests_without_trusted_origin(fleet):
    client = use_user(fleet, "alpha-admin")
    response = client.post(
        "/api/v1/trucks",
        json=create_payload(),
        headers={"Origin": "https://untrusted.example"},
    )
    assert response.status_code == 403
    missing_origin = client.patch(
        "/api/v1/trucks/" + str(uuid4()),
        json={"notes": "blocked"},
        headers={"Origin": ""},
    )
    assert missing_origin.status_code == 403


def test_missing_truck_returns_not_found(fleet):
    client = use_user(fleet, "alpha-admin")
    missing_id = uuid4()

    assert client.get(f"/api/v1/trucks/{missing_id}").status_code == 404
    assert client.patch(
        f"/api/v1/trucks/{missing_id}",
        json={"notes": "no record"},
    ).status_code == 404
