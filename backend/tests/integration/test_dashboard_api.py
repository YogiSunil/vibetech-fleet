from contextlib import ExitStack
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token
from app.db.session import engine
from app.main import app
from app.models import Customer, Expense, Invoice, Load, Organization, Payment, Truck, User
from app.services.dashboard_service import dashboard_snapshot, summary


@pytest.fixture
def dashboard_context():
    with Session(engine, expire_on_commit=False) as db:
        org = Organization(name="Synthetic dashboard", timezone="America/New_York", currency="USD")
        other = Organization(name="Synthetic other", timezone="UTC", currency="USD")
        db.add_all([org, other])
        db.flush()
        admin = User(organization_id=org.id, first_name="Test", last_name="Admin",
                     email=f"{uuid4().hex}@example.test", password_hash="test-only", role="admin", is_active=True)
        employee = User(organization_id=org.id, first_name="Test", last_name="Employee",
                        email=f"{uuid4().hex}@example.test", password_hash="test-only", role="employee", is_active=True)
        outsider = User(organization_id=other.id, first_name="Test", last_name="Other",
                        email=f"{uuid4().hex}@example.test", password_hash="test-only", role="admin", is_active=True)
        truck = Truck(organization_id=org.id, unit_number="SYNTH", make="Example", model="Example",
                      year=2024, equipment_type="other")
        foreign = Truck(organization_id=other.id, unit_number="OTHER", make="Example", model="Example",
                        year=2024, equipment_type="other")
        customer = Customer(organization_id=org.id, company_name="Synthetic", customer_type="broker")
        db.add_all([admin, employee, outsider, truck, foreign, customer])
        db.flush()
        def make_load(number, delivered, amount, **values):
            return Load(organization_id=org.id, customer_id=customer.id, truck_id=truck.id,
                        load_number=number, pickup_address="Origin", delivery_address="Destination",
                        status="delivered", actual_delivery_at=delivered, freight_rate=amount, **values)
        first = make_load("SYNTH1", datetime(2024, 3, 10, 5, tzinfo=timezone.utc), 1000,
                          loaded_miles=100, deadhead_miles=10, repositioning_miles=10)
        second = make_load("SYNTH2", datetime(2024, 3, 11, 3, 59, tzinfo=timezone.utc), 400,
                           loaded_miles=100, deadhead_miles=None, repositioning_miles=0)
        outside = make_load("SYNTH3", datetime(2024, 3, 11, 4, tzinfo=timezone.utc), 200)
        db.add_all([first, second, outside])
        db.flush()
        today = datetime.now(ZoneInfo("America/New_York")).date()
        inv1 = Invoice(organization_id=org.id, load_id=first.id, invoice_number="ONE",
                       issue_date=date(2024, 3, 10), due_date=date(2024, 3, 11),
                       amount=500, currency="USD", is_disputed=True)
        inv2 = Invoice(organization_id=org.id, load_id=first.id, invoice_number="TWO",
                       issue_date=date(2024, 3, 10), due_date=today, amount=400, currency="USD")
        void = Invoice(organization_id=org.id, load_id=second.id, invoice_number="VOID",
                       issue_date=date(2024, 3, 10), due_date=today, amount=100, currency="USD", is_void=True)
        db.add_all([inv1, inv2, void])
        db.flush()
        for amount, day in [(100, date(2024, 3, 10)), (50, date(2024, 3, 10)), (25, date(2024, 3, 9))]:
            db.add(Payment(organization_id=org.id, invoice_id=inv1.id, recorded_by=admin.id, amount=amount,
                           payment_date=day, payment_method="ach", idempotency_key=uuid4()))
        for amount, classification, load_id, truck_id in [
            (40, "operating", first.id, None), (60, "operating", first.id, truck.id),
            (50, "operating", None, None), (20, "financing_principal", None, None),
        ]:
            db.add(Expense(organization_id=org.id, recorded_by=admin.id, category="other",
                           financial_classification=classification, amount=amount,
                           expense_date=date(2024, 3, 10), load_id=load_id, truck_id=truck_id))
        db.commit()
        try:
            with ExitStack() as stack:
                clients = []
                origin = settings.allowed_origins_list[0]
                for user in (admin, employee, outsider):
                    client = stack.enter_context(TestClient(app, base_url=origin, headers={"Origin": origin}))
                    client.cookies.set("access_token", create_access_token(user.id))
                    clients.append(client)
                anonymous = stack.enter_context(TestClient(app, base_url=origin, headers={"Origin": origin}))
                yield clients, anonymous, org, truck, foreign, first, second
        finally:
            for model in (Payment, Expense, Invoice, Load, Customer, Truck, User):
                db.execute(delete(model).where(model.organization_id.in_([org.id, other.id])))
            db.execute(delete(Organization).where(Organization.id.in_([org.id, other.id])))
            db.commit()


RANGE = "?start_date=2024-03-10&end_date=2024-03-10"


def test_summary_and_chart_reconcile_across_dst(dashboard_context):
    clients, _, _, truck, _, _, _ = dashboard_context
    admin = clients[0]
    response = admin.get("/api/v1/dashboard/summary" + RANGE)
    assert response.status_code == 200
    financial = response.json()["financial"]
    assert Decimal(financial["earned_revenue"]) == 1400
    assert Decimal(financial["invoiced_revenue"]) == 900
    assert Decimal(financial["cash_collected"]) == 150
    assert Decimal(financial["operating_expenses"]) == 150
    assert Decimal(financial["financing_principal"]) == 20
    assert Decimal(financial["total_recorded_cash_outflows"]) == 170
    assert Decimal(financial["recorded_operating_surplus"]) == 1250
    assert Decimal(financial["recorded_cash_movement"]) == -20
    assert Decimal(financial["current_outstanding_receivables"]) == 725
    series = admin.get("/api/v1/dashboard/revenue-expenses" + RANGE)
    assert series.status_code == 200
    bucket = series.json()["buckets"][0]
    for key in ("earned_revenue", "invoiced_revenue", "cash_collected", "operating_expenses",
                "total_recorded_cash_outflows"):
        assert Decimal(bucket[key]) == Decimal(financial[key])
    filtered = admin.get("/api/v1/dashboard/summary" + RANGE + f"&truck_id={truck.id}").json()["financial"]
    assert Decimal(filtered["operating_expenses"]) == 100
    assert Decimal(filtered["total_recorded_cash_outflows"]) == 100


def test_receivables_and_truck_mileage(dashboard_context):
    admin = dashboard_context[0][0]
    snapshot = admin.get("/api/v1/dashboard/receivables").json()
    assert Decimal(snapshot["total_invoiced"]) == 900
    assert Decimal(snapshot["total_applied_payments"]) == 175
    assert Decimal(snapshot["outstanding_receivables"]) == 725
    assert Decimal(snapshot["overdue_receivables"]) == 325
    assert Decimal(snapshot["not_overdue_receivables"]) == 400
    assert Decimal(snapshot["disputed_outstanding_balance"]) == 325
    assert snapshot["partially_paid_invoice_count"] == 1
    assert snapshot["unpaid_invoice_count"] == 1
    assert snapshot["overdue_invoice_count"] == 1
    response = admin.get("/api/v1/dashboard/trucks" + RANGE)
    assert response.status_code == 200
    data = response.json()
    assert Decimal(data["unallocated_operating_expenses"]) == 50
    item = data["items"][0]
    assert item["delivered_load_count"] == 2 and item["incomplete_mileage_count"] == 1
    assert Decimal(item["known_complete_miles"]) == 120
    assert item["revenue_per_mile"] is None and item["operating_cost_per_mile"] is None
    assert Decimal(item["recorded_direct_contribution"]) == 1300


def test_dashboard_permissions_scope_and_range(dashboard_context):
    clients, anonymous, _, truck, foreign, _, _ = dashboard_context
    admin, employee, outsider = clients
    assert anonymous.get("/api/v1/dashboard/summary").status_code == 401
    response = employee.get("/api/v1/dashboard/summary" + RANGE)
    assert response.status_code == 200
    assert "financial" not in response.json() and "currency" not in response.json()
    for endpoint in ("trucks", "revenue-expenses", "receivables"):
        assert employee.get(f"/api/v1/dashboard/{endpoint}").status_code == 403
    assert admin.get(f"/api/v1/dashboard/summary?truck_id={foreign.id}").status_code == 404
    assert outsider.get(f"/api/v1/dashboard/receivables?truck_id={truck.id}").status_code == 404
    assert admin.get("/api/v1/dashboard/summary?start_date=2024-02-02&end_date=2024-02-01").status_code == 422
    assert admin.get("/api/v1/dashboard/summary?start_date=2020-01-01&end_date=2024-01-01").status_code == 422
    empty = outsider.get("/api/v1/dashboard/revenue-expenses?start_date=2024-03-09&end_date=2024-03-11").json()
    assert [b["date"] for b in empty["buckets"]] == ["2024-03-09", "2024-03-10", "2024-03-11"]
    assert all(Decimal(b["earned_revenue"]) == 0 for b in empty["buckets"])


def test_complete_and_zero_mileage(dashboard_context):
    admin = dashboard_context[0][0]
    first, second = dashboard_context[-2:]
    with Session(engine) as db:
        for load_id in (first.id, second.id):
            load = db.get(Load, load_id)
            load.loaded_miles = Decimal("100")
            load.deadhead_miles = Decimal("0")
            load.repositioning_miles = Decimal("0")
        db.commit()
    item = admin.get("/api/v1/dashboard/trucks" + RANGE).json()["items"][0]
    assert item["complete_mileage_count"] == 2 and item["incomplete_mileage_count"] == 0
    assert Decimal(item["revenue_per_mile"]) == Decimal("7")
    assert Decimal(item["operating_cost_per_mile"]) == Decimal("0.5")
    with Session(engine) as db:
        for load_id in (first.id, second.id):
            db.get(Load, load_id).loaded_miles = Decimal("0")
        db.commit()
    item = admin.get("/api/v1/dashboard/trucks" + RANGE).json()["items"][0]
    assert item["revenue_per_mile"] is None and item["operating_cost_per_mile"] is None


def test_other_expense_classifications_and_monthly_chart(dashboard_context):
    clients, _, org, _, _, _, _ = dashboard_context
    admin = clients[0]
    with Session(engine) as db:
        user_id = db.scalar(select(User.id).where(User.organization_id == org.id, User.role == "admin"))
        for classification, amount in [("financing_interest", 30), ("capital_expenditure", 40), ("other_cash_outflow", 50)]:
            db.add(Expense(organization_id=org.id, recorded_by=user_id, category="other",
                           financial_classification=classification, amount=amount, expense_date=date(2024, 3, 10)))
        db.commit()
    period = "?start_date=2024-01-01&end_date=2024-05-01"
    data = admin.get("/api/v1/dashboard/summary" + period).json()["financial"]
    assert Decimal(data["financing_interest"]) == 30
    assert Decimal(data["capital_expenditure"]) == 40
    assert Decimal(data["other_cash_outflow"]) == 50
    assert Decimal(data["total_recorded_cash_outflows"]) == 290
    series = admin.get("/api/v1/dashboard/revenue-expenses" + period).json()
    assert series["grouping"] == "month"
    assert [b["date"] for b in series["buckets"]] == ["2024-01-01", "2024-02-01", "2024-03-01", "2024-04-01", "2024-05-01"]
    for metric in ("earned_revenue", "invoiced_revenue", "cash_collected", "operating_expenses", "total_recorded_cash_outflows"):
        assert sum(Decimal(b[metric]) for b in series["buckets"]) == Decimal(data[metric])


def test_fall_dst_boundaries(dashboard_context):
    clients, _, org, truck, _, first, _ = dashboard_context
    with Session(engine) as db:
        for index, moment in enumerate([
            datetime(2024, 11, 3, 4, tzinfo=timezone.utc),
            datetime(2024, 11, 4, 4, 59, tzinfo=timezone.utc),
            datetime(2024, 11, 4, 5, tzinfo=timezone.utc),
        ]):
            db.add(Load(organization_id=org.id, customer_id=first.customer_id, truck_id=truck.id,
                        load_number=f"FALL{index}", pickup_address="Origin", delivery_address="Destination",
                        status="delivered", actual_delivery_at=moment, freight_rate=100))
        db.commit()
    data = clients[0].get("/api/v1/dashboard/summary?start_date=2024-11-03&end_date=2024-11-03").json()
    assert Decimal(data["financial"]["earned_revenue"]) == 200
    assert data["operational"]["completed_loads_in_period"] == 2


def test_snapshot_is_consistent_across_concurrent_commit(dashboard_context):
    clients, _, org, _, _, _, _ = dashboard_context
    with dashboard_snapshot() as snapshot:
        saved_org = snapshot.get(Organization, org.id)
        first = summary(snapshot, saved_org, "admin", date(2024, 3, 10), date(2024, 3, 10), None)
        with Session(engine) as writer:
            user_id = writer.scalar(select(User.id).where(User.organization_id == org.id, User.role == "admin"))
            writer.add(Expense(organization_id=org.id, recorded_by=user_id, category="other",
                               financial_classification="operating", amount=10, expense_date=date(2024, 3, 10)))
            writer.commit()
        second = summary(snapshot, saved_org, "admin", date(2024, 3, 10), date(2024, 3, 10), None)
        assert first.financial.operating_expenses == second.financial.operating_expenses == Decimal("150")
    current = clients[0].get("/api/v1/dashboard/summary" + RANGE).json()
    assert Decimal(current["financial"]["operating_expenses"]) == 160


def test_paid_receivable_and_operational_statuses(dashboard_context):
    clients, _, org, truck, _, first, _ = dashboard_context
    with Session(engine) as db:
        admin_id = db.scalar(select(User.id).where(User.organization_id == org.id, User.role == "admin"))
        invoice_id = db.scalar(select(Invoice.id).where(Invoice.organization_id == org.id, Invoice.invoice_number == "TWO"))
        db.add(Payment(organization_id=org.id, invoice_id=invoice_id, recorded_by=admin_id, amount=400,
                       payment_date=date(2024, 3, 10), payment_method="ach", idempotency_key=uuid4()))
        for status in ("booked", "in_transit", "cancelled"):
            db.add(Load(organization_id=org.id, customer_id=first.customer_id, truck_id=truck.id,
                        load_number=f"STATUS-{status}", pickup_address="Origin", delivery_address="Destination",
                        status=status, freight_rate=500))
        db.commit()
    snapshot = clients[0].get("/api/v1/dashboard/receivables").json()
    assert snapshot["paid_invoice_count"] == 1
    assert snapshot["unpaid_invoice_count"] == 0
    assert Decimal(snapshot["outstanding_receivables"]) == 325
    data = clients[0].get("/api/v1/dashboard/summary" + RANGE).json()
    assert Decimal(data["financial"]["earned_revenue"]) == 1400
    assert data["operational"]["booked_loads"] == 1
    assert data["operational"]["in_transit_loads"] == 1
    assert data["operational"]["cancelled_loads"] == 1


def test_invoice_and_payment_use_their_own_activity_dates(dashboard_context):
    clients, _, org, _, _, first, _ = dashboard_context
    with Session(engine) as db:
        admin_id = db.scalar(select(User.id).where(User.organization_id == org.id, User.role == "admin"))
        invoice = Invoice(organization_id=org.id, load_id=first.id, invoice_number="LATER",
                          issue_date=date(2024, 4, 1), due_date=date(2024, 4, 1), amount=100, currency="USD")
        db.add(invoice)
        db.flush()
        db.add(Payment(organization_id=org.id, invoice_id=invoice.id, recorded_by=admin_id, amount=100,
                       payment_date=date(2024, 4, 2), payment_method="ach", idempotency_key=uuid4()))
        db.commit()
    april1 = clients[0].get("/api/v1/dashboard/summary?start_date=2024-04-01&end_date=2024-04-01").json()["financial"]
    assert Decimal(april1["earned_revenue"]) == 0
    assert Decimal(april1["invoiced_revenue"]) == 100
    assert Decimal(april1["cash_collected"]) == 0
    april2 = clients[0].get("/api/v1/dashboard/summary?start_date=2024-04-02&end_date=2024-04-02").json()["financial"]
    assert Decimal(april2["invoiced_revenue"]) == 0
    assert Decimal(april2["cash_collected"]) == 100
