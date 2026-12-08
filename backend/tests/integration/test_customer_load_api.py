from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.core.config import settings
from app.core.security import create_access_token
from app.db.session import engine
from app.main import app
from app.models import Organization, Truck, User


@pytest.fixture
def clients():
    connection = engine.connect()
    transaction = connection.begin()
    db = Session(bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint")
    orgs = [Organization(name="Fictional A", timezone="UTC", currency="USD"), Organization(name="Fictional B", timezone="UTC", currency="USD")]
    db.add_all(orgs)
    db.flush()
    users = []
    for org, role in [(orgs[0], "admin"), (orgs[0], "employee"), (orgs[1], "admin")]:
        user = User(organization_id=org.id, first_name="Fictional", last_name="User", email=f"{uuid4().hex}@example.test", password_hash="test-only", role=role, is_active=True)
        db.add(user)
        users.append(user)
    db.flush()
    origin = settings.allowed_origins_list[0]
    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    try:
        with ExitStack() as stack:
            result = []
            for user in users:
                client = stack.enter_context(TestClient(app, base_url=origin, headers={"Origin": origin}))
                client.cookies.set("access_token", create_access_token(user.id))
                result.append(client)
            anonymous = stack.enter_context(TestClient(app, base_url=origin, headers={"Origin": origin}))
            yield result, anonymous, orgs, db
    finally:
        app.dependency_overrides.pop(get_db, None)
        db.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()


def customer(client, **changes):
    values = {"company_name": "Fictional Broker", "customer_type": "broker"}
    values.update(changes)
    return client.post("/api/v1/customers", json=values)


def truck(db, organization, status="available"):
    record = Truck(organization_id=organization.id, unit_number=f"TEST-{uuid4().hex[:8]}", make="Example", model="Example", year=2024, equipment_type="other", status=status)
    db.add(record)
    db.flush()
    return record


def load(client, customer_id, **changes):
    values = {"customer_id": str(customer_id), "load_number": f"LOAD-{uuid4().hex[:8]}", "pickup_address": "Origin", "delivery_address": "Destination", "freight_rate": "100.00"}
    values.update(changes)
    return client.post("/api/v1/loads", json=values)


def test_customer_permissions_filters_updates_and_isolation(clients):
    (admin, employee, other), anonymous, orgs, db = clients
    assert anonymous.get("/api/v1/customers").status_code == 401
    created = customer(employee, email="fictional@example.com", phone="+1 (555) 010-0000")
    assert created.status_code == 201
    record = created.json()
    assert customer(employee, company_name="Another", customer_type="other").status_code == 201
    assert admin.get("/api/v1/customers?search=fictional&customer_type=broker&is_active=true&limit=1").json()["total"] == 1
    updated = employee.patch(f"/api/v1/customers/{record['id']}", json={"email": None, "is_active": False})
    assert updated.status_code == 200
    assert updated.json()["email"] is None and updated.json()["phone"] == "+1 (555) 010-0000"
    assert admin.get("/api/v1/customers?is_active=false").json()["total"] == 1
    assert employee.patch(f"/api/v1/customers/{record['id']}", json={"company_name": None}).status_code == 422
    assert other.get(f"/api/v1/customers/{record['id']}").status_code == 404
    assert other.patch(f"/api/v1/customers/{record['id']}", json={"notes": "x"}).status_code == 404
    assert customer(employee, organization_id=str(orgs[1].id)).status_code == 422
    db.expunge_all()
    assert admin.get(f"/api/v1/customers/{record['id']}").json()["is_active"] is False


def test_load_lifecycle_financial_semantics_and_history(clients):
    (admin, employee, other), anonymous, orgs, db = clients
    client_customer = customer(employee).json()
    vehicle = truck(db, orgs[0])
    assert anonymous.get("/api/v1/loads").status_code == 401
    created = load(employee, client_customer["id"], truck_id=str(vehicle.id), loaded_miles="10.00", additional_charges="20.00", rc_received=True)
    assert created.status_code == 201
    record = created.json()
    assert record["total_revenue"] == "120.00"
    assert record["total_mileage"] is None
    assert record["revenue_per_loaded_mile"] == "12"
    assert record["revenue_per_total_mile"] is None
    assert record["rc_received"] is True and record["bol_received"] is False
    base = f"/api/v1/loads/{record['id']}"
    assert employee.patch(base + "/status", json={"status": "delivered"}).status_code == 409
    assert employee.patch(base, json={"status": "in_transit"}).status_code == 422
    assert employee.patch(base + "/status", json={"status": "in_transit"}).status_code == 200
    assert admin.patch(f"/api/v1/trucks/{vehicle.id}/status", json={"status": "inactive"}).status_code == 409
    delivered = employee.patch(base + "/status", json={"status": "delivered"})
    assert delivered.status_code == 200 and delivered.json()["actual_delivery_at"]
    assert employee.patch(base + "/status", json={"status": "booked"}).status_code == 409
    assert employee.patch(base, json={"truck_id": None}).status_code == 409
    assert employee.patch(base, json={"freight_rate": "1"}).status_code == 409
    assert other.get(base).status_code == 404
    assert other.patch(base, json={"notes": "not allowed"}).status_code == 404
    assert other.patch(base + "/status", json={"status": "cancelled"}).status_code == 404
    assert admin.patch(f"/api/v1/trucks/{vehicle.id}/status", json={"status": "inactive"}).status_code == 200
    assert employee.get(base).json()["truck_id"] == str(vehicle.id)


def test_load_assignments_tenant_and_status_filters(clients):
    (admin, employee, other), anonymous, orgs, db = clients
    owned = customer(employee).json()
    foreign = customer(other).json()
    vehicle = truck(db, orgs[0])
    foreign_vehicle = truck(db, orgs[1])
    inactive = truck(db, orgs[0], "inactive")
    maintenance = truck(db, orgs[0], "maintenance")
    db.commit()
    assert load(employee, foreign["id"]).status_code == 404
    assert load(employee, owned["id"], truck_id=str(foreign_vehicle.id)).status_code == 404
    assert load(employee, owned["id"], truck_id=str(inactive.id)).status_code == 409
    assert load(employee, owned["id"], truck_id=str(maintenance.id)).status_code == 409
    first = load(employee, owned["id"], truck_id=str(vehicle.id), load_number="same", pickup_at="2026-02-01T23:30:00-05:00").json()
    assert load(employee, owned["id"], load_number=" SAME ").status_code == 409
    assert load(other, foreign["id"], load_number="same").status_code == 201
    assert employee.get(f"/api/v1/loads?search=fictional&customer_id={owned['id']}&truck_id={vehicle.id}&status=booked&pickup_from=2026-02-02&pickup_to=2026-02-02").json()["total"] == 1
    assert employee.get("/api/v1/loads?pickup_from=2026-03-01&pickup_to=2026-02-01").status_code == 422
    assert employee.patch(f"/api/v1/customers/{owned['id']}", json={"is_active": False}).status_code == 200
    assert load(employee, owned["id"]).status_code == 409
    assert employee.get(f"/api/v1/loads/{first['id']}").status_code == 200
    assert employee.patch(f"/api/v1/loads/{first['id']}", json={"notes": "retained association"}).status_code == 200


def test_load_csrf_nulls_and_validation(clients):
    (_, employee, _), _, _, _ = clients
    c = customer(employee).json()
    assert load(employee, c["id"], freight_rate="-1").status_code == 422
    assert load(employee, c["id"], organization_id=str(uuid4())).status_code == 422
    created = load(employee, c["id"], notes="initial", loaded_miles="0.00").json()
    assert created["revenue_per_loaded_mile"] is None
    base = f"/api/v1/loads/{created['id']}"
    response = employee.patch(base, json={"notes": None})
    assert response.status_code == 200 and response.json()["notes"] is None
    assert response.json()["pickup_address"] == "Origin"
    assert employee.patch(base, json={"freight_rate": None}).status_code == 422
    assert employee.patch(base, json={"notes": "blocked"}, headers={"Origin": "https://untrusted.example"}).status_code == 403


def test_load_revenue_mileage_dates_and_repeat_status(clients):
    (_, employee, _), anonymous, orgs, db = clients
    c = customer(employee).json()
    vehicle = truck(db, orgs[0])
    db.commit()
    assert anonymous.post("/api/v1/loads", json={}).status_code == 401
    created = load(
        employee, c["id"], truck_id=str(vehicle.id),
        loaded_miles="100", deadhead_miles="10", repositioning_miles="10",
        additional_charges="20", load_number="DATE-1",
    ).json()
    assert created["total_mileage"] == "120.00"
    assert created["revenue_per_loaded_mile"] == "1.2"
    assert created["revenue_per_total_mile"] == "1"
    path = f"/api/v1/loads/{created['id']}"
    assert employee.patch(path + "/status", json={"status": "in_transit"}).status_code == 200
    assert employee.patch(path + "/status", json={"status": "in_transit"}).status_code == 200
    delivered = employee.patch(path + "/status", json={
        "status": "delivered", "actual_delivery_at": "2026-03-01T22:00:00-05:00",
    })
    assert delivered.status_code == 200
    assert employee.get("/api/v1/loads?status=delivered&delivered_from=2026-03-02&delivered_to=2026-03-02&limit=1").json()["total"] == 1
    assert employee.get("/api/v1/loads?delivered_to=2026-03-01").json()["total"] == 0
    assert employee.patch(path + "/status", json={"status": "delivered", "actual_delivery_at": "2026-03-03T00:00:00Z"}).status_code == 409
    assert employee.patch(path, json={"actual_delivery_at": None}).status_code == 422


def test_cancellation_and_customer_activation(clients):
    (_, employee, _), _, orgs, db = clients
    c = customer(employee).json()
    vehicle = truck(db, orgs[0])
    db.commit()
    created = load(employee, c["id"], truck_id=str(vehicle.id)).json()
    path = f"/api/v1/loads/{created['id']}"
    assert employee.patch(path + "/status", json={"status": "cancelled"}).status_code == 200
    assert employee.patch(path + "/status", json={"status": "cancelled"}).status_code == 200
    assert employee.patch(path + "/status", json={"status": "in_transit"}).status_code == 409
    assert employee.patch(path, json={"customer_id": str(uuid4())}).status_code in {404, 409}
    customer_path = f"/api/v1/customers/{c['id']}"
    assert employee.patch(customer_path, json={"is_active": False}).status_code == 200
    assert load(employee, c["id"]).status_code == 409
    assert employee.patch(customer_path, json={"is_active": True}).status_code == 200
    assert load(employee, c["id"]).status_code == 201


@pytest.mark.parametrize("terminal", ["delivered", "cancelled"])
def test_status_transition_synchronizes_truck_and_is_idempotent(clients, terminal):
    (admin, employee, _), _, orgs, db = clients
    c = customer(employee).json()
    vehicle = truck(db, orgs[0])
    record = load(employee, c["id"], truck_id=str(vehicle.id)).json()
    path = f"/api/v1/loads/{record['id']}"
    truck_path = f"/api/v1/trucks/{vehicle.id}"
    assert admin.get(truck_path).json()["status"] == "available"
    assert employee.patch(path + "/status", json={"status": "in_transit"}).status_code == 200
    assert admin.get(truck_path).json()["status"] == "dispatched"
    assert employee.patch(path + "/status", json={"status": "in_transit"}).status_code == 200
    for status in ("available", "maintenance", "inactive"):
        assert admin.patch(truck_path + "/status", json={"status": status}).status_code == 409
    before = datetime.now(timezone.utc)
    result = employee.patch(path + "/status", json={"status": terminal})
    after = datetime.now(timezone.utc)
    assert result.status_code == 200
    assert (result.json()["actual_delivery_at"] is not None) == (terminal == "delivered")
    if terminal == "delivered":
        assert before <= datetime.fromisoformat(result.json()["actual_delivery_at"]) <= after
    assert admin.get(truck_path).json()["status"] == "available"
    assert employee.patch(path + "/status", json={"status": terminal}).status_code == 200
    assert admin.get(truck_path).json()["status"] == "available"


def test_delivery_timestamp_is_only_set_by_delivery_transition(clients):
    (_, employee, _), _, orgs, db = clients
    c = customer(employee).json()
    vehicle = truck(db, orgs[0])
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    assert load(employee, c["id"], actual_delivery_at=past).status_code == 422
    assert load(employee, c["id"], actual_delivery_at=None).status_code == 422
    record = load(employee, c["id"], truck_id=str(vehicle.id)).json()
    path = f"/api/v1/loads/{record['id']}"
    assert employee.patch(path, json={"actual_delivery_at": past}).status_code == 422
    assert employee.patch(path + "/status", json={"status": "in_transit", "actual_delivery_at": past}).status_code == 422
    assert employee.patch(path + "/status", json={"status": "in_transit"}).status_code == 200
    assert employee.patch(path + "/status", json={"status": "delivered", "actual_delivery_at": future}).status_code == 422
    assert employee.patch(path + "/status", json={"status": "delivered", "actual_delivery_at": "2026-01-01T00:00:00"}).status_code == 422
    assert employee.get(path).json()["status"] == "in_transit"
    delivered = employee.patch(path + "/status", json={"status": "delivered", "actual_delivery_at": past})
    assert delivered.status_code == 200
    assert datetime.fromisoformat(delivered.json()["actual_delivery_at"]) == datetime.fromisoformat(past)
    assert employee.patch(path + "/status", json={"status": "delivered", "actual_delivery_at": past}).status_code == 200
    assert employee.patch(path, json={"actual_delivery_at": None}).status_code == 422
