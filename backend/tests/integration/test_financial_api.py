from contextlib import ExitStack
from datetime import date, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, object_session

from app.api.dependencies import get_db
from app.core.config import settings
from app.core.security import create_access_token
from app.db.session import engine
from app.main import app
from app.models import Customer, Load, Organization, Truck, User


@pytest.fixture
def financial_clients():
    connection = engine.connect()
    transaction = connection.begin()
    db = Session(bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint")
    orgs = [Organization(name="Fictional finance A", timezone="UTC", currency="USD"), Organization(name="Fictional finance B", timezone="UTC", currency="USD")]
    db.add_all(orgs)
    db.flush()
    users = []
    for org, role in [(orgs[0], "admin"), (orgs[0], "employee"), (orgs[0], "employee"), (orgs[1], "admin")]:
        user = User(organization_id=org.id, first_name="Fictional", last_name="User", email=f"{uuid4().hex}@example.test", password_hash="test-only", role=role, is_active=True)
        db.add(user)
        users.append(user)
    db.flush()
    customer = Customer(organization_id=orgs[0].id, company_name="Fictional Broker", customer_type="broker")
    truck = Truck(organization_id=orgs[0].id, unit_number=uuid4().hex[:8], make="Example", model="Example", year=2024, equipment_type="other")
    foreign_truck = Truck(organization_id=orgs[1].id, unit_number=uuid4().hex[:8], make="Example", model="Example", year=2024, equipment_type="other")
    db.add_all([customer, truck, foreign_truck])
    db.flush()
    from datetime import datetime, timezone
    delivered = Load(organization_id=orgs[0].id, customer_id=customer.id, truck_id=truck.id, load_number=uuid4().hex, pickup_address="Origin", delivery_address="Destination", freight_rate=1400, status="delivered", actual_delivery_at=datetime.now(timezone.utc))
    booked = Load(organization_id=orgs[0].id, customer_id=customer.id, truck_id=truck.id, load_number=uuid4().hex, pickup_address="Origin", delivery_address="Destination", freight_rate=1400)
    db.add_all([delivered, booked])
    db.commit()
    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    try:
        with ExitStack() as stack:
            clients = []
            origin = settings.allowed_origins_list[0]
            for user in users:
                client = stack.enter_context(TestClient(app, base_url=origin, headers={"Origin": origin}))
                client.cookies.set("access_token", create_access_token(user.id))
                clients.append(client)
            anonymous = stack.enter_context(TestClient(app, base_url=origin, headers={"Origin": origin}))
            yield clients, anonymous, orgs, users, delivered, booked, truck, foreign_truck
    finally:
        app.dependency_overrides.pop(get_db, None)
        db.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()


def invoice(client, load_id, number=None, amount="1000", **values):
    payload = {"load_id": str(load_id), "invoice_number": number or uuid4().hex, "issue_date": "2026-01-01", "due_date": "2026-01-31", "amount": amount}
    payload.update(values)
    return client.post("/api/v1/invoices", json=payload)


def payment(client, invoice_id, amount="100", key=None, **values):
    payload = {"amount": amount, "payment_date": "2026-01-01", "payment_method": "ach", "idempotency_key": str(key or uuid4())}
    payload.update(values)
    return client.post(f"/api/v1/invoices/{invoice_id}/payments", json=payload)


def expense(client, **values):
    payload = {"category": "diesel", "financial_classification": "operating", "amount": "30.25", "expense_date": "2026-01-01"}
    payload.update(values)
    return client.post("/api/v1/expenses", json=payload)


def test_invoice_billing_payments_and_permissions(financial_clients):
    (admin, employee, _, other), anonymous, _, users, delivered, booked, _, _ = financial_clients
    assert anonymous.get("/api/v1/invoices").status_code == 401
    assert invoice(employee, booked.id).status_code == 409
    first = invoice(employee, delivered.id, number=" inv  1 ")
    assert first.status_code == 201
    record = first.json()
    assert record["invoice_number"] == "INV 1"
    assert record["amount"] == "1000.00" and record["total_paid"] == "0.00"
    assert record["payment_status"] == "unpaid" and record["is_overdue"] is True
    assert invoice(employee, delivered.id, number="inv 1", amount="100").status_code == 409
    second = invoice(employee, delivered.id, amount="400").json()
    assert invoice(employee, delivered.id, amount="0.01").status_code == 409
    assert employee.patch(f"/api/v1/invoices/{record['id']}", json={"notes": "x"}).status_code == 403
    assert other.get(f"/api/v1/invoices/{record['id']}").status_code == 404
    assert employee.post(f"/api/v1/invoices/{second['id']}/void").status_code == 403
    assert admin.post(f"/api/v1/invoices/{second['id']}/void").status_code == 200
    assert invoice(admin, delivered.id, amount="400").status_code == 201
    key = uuid4()
    assert payment(employee, record["id"], key=key).status_code == 403
    first_payment = payment(admin, record["id"], key=key)
    assert first_payment.status_code == 201 and first_payment.json()["recorded_by"] == str(users[0].id)
    assert payment(admin, record["id"], key=key).status_code == 200
    assert payment(admin, record["id"], key=key, amount="101").status_code == 409
    assert payment(admin, record["id"], amount="900").status_code == 201
    assert payment(admin, record["id"], amount="1").status_code == 409
    assert payment(admin, record["id"], key=key).status_code == 200
    detail = employee.get(f"/api/v1/invoices/{record['id']}").json()
    assert detail["payment_status"] == "paid" and detail["outstanding_balance"] == "0.00"
    assert admin.post(f"/api/v1/invoices/{record['id']}/void").status_code == 409
    assert admin.patch(f"/api/v1/invoices/{record['id']}", json={"amount": "900"}).status_code == 409
    assert admin.patch(f"/api/v1/invoices/{record['id']}", json={"notes": "allowed"}).status_code == 200
    assert employee.get(f"/api/v1/invoices/{record['id']}/payments").json()["total"] == 2
    assert employee.get("/api/v1/invoices?payment_status=paid&limit=1").json()["total"] == 1


@pytest.mark.parametrize("changes", [
    {"amount": "0"}, {"amount": "-1"}, {"amount": "1.001"}, {"currency": "EUR"},
    {"issue_date": "2026-02-01", "due_date": "2026-01-01"}, {"organization_id": str(uuid4())},
])
def test_invoice_validation(financial_clients, changes):
    (admin, _, _, _), _, _, _, delivered, _, _, _ = financial_clients
    assert invoice(admin, delivered.id, **changes).status_code == 422


def test_invoice_due_today_dispute_and_currency(financial_clients):
    (admin, _, _, _), _, _, _, delivered, _, _, _ = financial_clients
    today = date.today().isoformat()
    response = invoice(admin, delivered.id, amount="10", issue_date=today, due_date=today, is_disputed=True)
    assert response.status_code == 201
    assert response.json()["is_overdue"] is False
    assert response.json()["is_disputed"] is True and response.json()["currency"] == "USD"
    assert admin.get("/api/v1/invoices?disputed=true&overdue=false").json()["total"] == 1


def test_expense_scopes_permissions_and_attribution(financial_clients):
    (admin, employee, other_employee, other), _, _, users, delivered, booked, truck, foreign_truck = financial_clients
    company = expense(employee)
    assert company.status_code == 201
    load_only = expense(employee, load_id=str(delivered.id))
    assert load_only.status_code == 201 and load_only.json()["effective_truck_id"] == str(truck.id)
    both = expense(admin, truck_id=str(truck.id), load_id=str(delivered.id), category="factoring")
    assert both.status_code == 201
    assert expense(admin, truck_id=str(foreign_truck.id)).status_code == 404
    assert expense(other, load_id=str(delivered.id)).status_code == 404
    assert expense(admin, truck_id=str(truck.id), load_id=str(booked.id)).status_code == 201
    assert employee.get("/api/v1/expenses").json()["total"] == 2
    assert other_employee.get(f"/api/v1/expenses/{company.json()['id']}").status_code == 404
    assert admin.get(f"/api/v1/expenses?truck_id={truck.id}").json()["total"] == 3
    assert employee.patch(f"/api/v1/expenses/{company.json()['id']}", json={"amount": "40"}).status_code == 403
    changed = admin.patch(f"/api/v1/expenses/{company.json()['id']}", json={"vendor": "Fictional", "description": None})
    assert changed.status_code == 200 and changed.json()["recorded_by"] == str(users[1].id)
    assert admin.get("/api/v1/expenses?search=fictional").json()["total"] == 1
    assert admin.patch(f"/api/v1/loads/{booked.id}", json={"truck_id": None}).status_code == 409


def test_expense_idempotency_retries_conflicts_and_tenant_scope(financial_clients):
    (admin, employee, other_employee, other), _, _, _, _, _, _, _ = financial_clients
    key = str(uuid4())
    first = expense(employee, idempotency_key=key)
    assert first.status_code == 201
    assert "idempotency_key" not in first.json() and "idempotency_hash" not in first.json()
    retry = expense(employee, idempotency_key=key, amount="30.250")
    assert retry.status_code == 200 and retry.json()["id"] == first.json()["id"]
    assert expense(employee, idempotency_key=key, amount="31").status_code == 409
    assert expense(other_employee, idempotency_key=key).status_code == 409
    assert expense(other, idempotency_key=key).status_code == 201
    assert admin.patch(f"/api/v1/expenses/{first.json()['id']}", json={"amount": "40"}).status_code == 200
    replay_after_edit = expense(employee, idempotency_key=key)
    assert replay_after_edit.status_code == 200 and replay_after_edit.json()["id"] == first.json()["id"]
    assert employee.get("/api/v1/expenses").json()["total"] == 1


@pytest.mark.parametrize("changes", [
    {"amount": "0"}, {"amount": "-1"}, {"amount": "0.001"},
    {"payment_method": "crypto"}, {"payment_date": "9999-12-31"},
    {"organization_id": str(uuid4())}, {"recorded_by": str(uuid4())},
])
def test_payment_validation_and_mass_assignment(financial_clients, changes):
    (admin, _, _, _), _, _, _, delivered, _, _, _ = financial_clients
    invoice_id = invoice(admin, delivered.id).json()["id"]
    assert payment(admin, invoice_id, **changes).status_code == 422


@pytest.mark.parametrize("changes", [
    {"amount": "0"}, {"amount": "-1"}, {"amount": "1.001"}, {"category": "invalid"},
    {"financial_classification": "invalid"}, {"expense_date": "9999-12-31"},
    {"organization_id": str(uuid4())}, {"recorded_by": str(uuid4())},
])
def test_expense_validation_and_mass_assignment(financial_clients, changes):
    (_, employee, _, _), _, _, _, _, _, _, _ = financial_clients
    assert expense(employee, **changes).status_code == 422


def test_invoice_partial_billing_and_restricted_fields(financial_clients):
    (admin, employee, _, _), _, _, _, delivered, _, _, _ = financial_clients
    first = invoice(admin, delivered.id, amount="1000").json()
    second = invoice(admin, delivered.id, amount="400").json()
    path = f"/api/v1/invoices/{first['id']}"
    assert admin.patch(path, json={"amount": "1001"}).status_code == 409
    assert admin.patch(path, json={"amount": "800"}).status_code == 200
    assert admin.patch(path, json={"due_date": "2025-12-31"}).status_code == 422
    assert admin.patch(path, json={"load_id": str(delivered.id)}).status_code == 422
    assert admin.patch(path, json={"is_void": True}).status_code == 422
    assert payment(admin, first["id"], amount="100").status_code == 201
    assert employee.get(path).json()["payment_status"] == "partially_paid"
    assert admin.patch(path, json={"invoice_number": "NEW"}).status_code == 409
    assert admin.patch(path, json={"issue_date": "2025-12-01"}).status_code == 409
    assert admin.patch(path, json={"due_date": "2026-03-01", "is_disputed": True}).status_code == 200
    assert admin.post(path + "/void").status_code == 409
    assert admin.post(f"/api/v1/invoices/{second['id']}/void").status_code == 200
    assert payment(admin, second["id"]).status_code == 409
    assert admin.patch(f"/api/v1/invoices/{second['id']}", json={"notes": "x"}).status_code == 409


def test_expense_nullable_fields_filters_and_csrf(financial_clients):
    (admin, employee, _, _), _, _, _, delivered, _, truck, _ = financial_clients
    created = expense(employee, load_id=str(delivered.id), vendor="Fictional Vendor", description="initial", reference_number="REF-123").json()
    path = f"/api/v1/expenses/{created['id']}"
    assert employee.post("/api/v1/expenses", json={}, headers={"Origin": "https://untrusted.example"}).status_code == 403
    updated = admin.patch(path, json={"description": None})
    assert updated.status_code == 200 and updated.json()["description"] is None
    assert updated.json()["vendor"] == "Fictional Vendor"
    assert admin.patch(path, json={"amount": None}).status_code == 422
    filtered = admin.get(f"/api/v1/expenses?truck_id={truck.id}&category=diesel&financial_classification=operating&search=REF&limit=1")
    assert filtered.status_code == 200 and filtered.json()["total"] == 1
    assert admin.get("/api/v1/expenses?expense_from=2026-02-01&expense_to=2026-01-01").status_code == 422
    assert employee.get(f"/api/v1/expenses?recorded_by={uuid4()}").status_code == 403


def test_payment_key_across_invoices_is_rejected(financial_clients):
    (admin, _, _, _), _, _, _, delivered, _, _, _ = financial_clients
    first = invoice(admin, delivered.id, amount="500").json()
    second = invoice(admin, delivered.id, amount="500").json()
    key = uuid4()
    assert payment(admin, first["id"], key=key).status_code == 201
    assert payment(admin, second["id"], key=key).status_code == 409
    assert admin.get(f"/api/v1/invoices/{second['id']}/payments").json()["total"] == 0


def test_load_only_expense_follows_reassignment_and_inactive_truck(financial_clients):
    (admin, employee, _, _), _, _, _, _, booked, truck, _ = financial_clients
    item = expense(employee, load_id=str(booked.id)).json()
    created = admin.post("/api/v1/trucks", json={"unit_number": uuid4().hex[:8], "make": "Example", "model": "Example", "year": 2024, "equipment_type": "other"})
    assert created.status_code == 201
    replacement = created.json()["id"]
    assert employee.patch(f"/api/v1/loads/{booked.id}", json={"truck_id": replacement}).status_code == 200
    assert admin.get(f"/api/v1/expenses/{item['id']}").json()["effective_truck_id"] == replacement
    assert admin.patch(f"/api/v1/trucks/{truck.id}/status", json={"status": "inactive"}).status_code == 200
    historical = expense(employee, truck_id=str(truck.id), financial_classification="financing_principal")
    assert historical.status_code == 201
    assert admin.get("/api/v1/expenses?financial_classification=financing_principal").json()["total"] == 1


def test_financial_writes_enforce_csrf(financial_clients):
    (admin, employee, _, _), _, _, _, delivered, _, _, _ = financial_clients
    inv = invoice(admin, delivered.id).json()
    headers = {"Origin": "https://untrusted.example"}
    assert admin.post(f"/api/v1/invoices/{inv['id']}/payments", json={}, headers=headers).status_code == 403
    assert employee.post("/api/v1/invoices", json={}, headers=headers).status_code == 403


def test_invoice_uses_organization_currency(financial_clients):
    (admin, _, _, _), _, orgs, _, delivered, _, _, _ = financial_clients
    orgs[0].currency = "CAD"
    object_session(orgs[0]).commit()
    result = invoice(admin, delivered.id, amount="10")
    assert result.status_code == 201 and result.json()["currency"] == "CAD"
    assert invoice(admin, delivered.id, amount="10", currency="USD").status_code == 422


def test_expense_rejects_mismatched_truck_and_load(financial_clients):
    (admin, _, _, _), _, _, _, _, booked, _, _ = financial_clients
    created = admin.post("/api/v1/trucks", json={"unit_number": uuid4().hex[:8], "make": "Example", "model": "Example", "year": 2024, "equipment_type": "other"})
    assert created.status_code == 201
    assert expense(admin, truck_id=created.json()["id"], load_id=str(booked.id)).status_code == 409


def test_void_invoice_receivable_filters_and_rebilling(financial_clients):
    (admin, employee, _, other), _, _, _, delivered, _, _, _ = financial_clients
    first = invoice(admin, delivered.id, amount="400").json()
    second = invoice(admin, delivered.id, amount="200").json()
    for record in (first, second):
        response = admin.post(f"/api/v1/invoices/{record['id']}/void")
        assert response.status_code == 200
        voided = response.json()
        assert voided["amount"] == record["amount"]
        assert voided["outstanding_balance"] == "0.00"
        assert voided["is_void"] is True and voided["is_overdue"] is False
        assert voided["payment_status"] == "unpaid"
        assert admin.post(f"/api/v1/invoices/{record['id']}/void").json() == voided
        assert payment(admin, record["id"]).status_code == 409
        assert other.get(f"/api/v1/invoices/{record['id']}").status_code == 404
    unpaid = invoice(employee, delivered.id, amount="300")
    partial = invoice(employee, delivered.id, amount="400")
    paid = invoice(employee, delivered.id, amount="200")
    assert unpaid.status_code == partial.status_code == paid.status_code == 201
    assert payment(admin, partial.json()["id"], amount="100").status_code == 201
    assert payment(admin, paid.json()["id"], amount="200").status_code == 201
    assert employee.get("/api/v1/invoices").json()["total"] == 5
    assert employee.get("/api/v1/invoices?payment_status=unpaid").json()["total"] == 1
    assert employee.get("/api/v1/invoices?payment_status=partially_paid").json()["total"] == 1
    assert employee.get("/api/v1/invoices?payment_status=unpaid&void=true").json()["total"] == 2
    assert employee.get("/api/v1/invoices?void=false&limit=1").json()["total"] == 3
    page1 = employee.get("/api/v1/invoices?void=true&limit=1&offset=0").json()
    page2 = employee.get("/api/v1/invoices?void=true&limit=1&offset=1").json()
    assert page1["total"] == page2["total"] == 2
    assert {page1["items"][0]["id"], page2["items"][0]["id"]} == {first["id"], second["id"]}
    assert employee.get(f"/api/v1/invoices/{first['id']}").json()["outstanding_balance"] == "0.00"
    assert invoice(employee, delivered.id, amount="500").status_code == 201
    assert invoice(employee, delivered.id, amount="0.01").status_code == 409
