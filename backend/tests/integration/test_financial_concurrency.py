from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import engine
from app.models import Customer, Expense, Invoice, Load, Organization, Payment, Truck, User
from app.schemas.expense import ExpenseCreate
from app.schemas.invoice import InvoiceCreate, InvoiceUpdate
from app.schemas.load import LoadUpdate
from app.schemas.payment import PaymentCreate
from app.services.expense_service import create_expense
from app.services.invoice_service import create_invoice, update_invoice, void_invoice
from app.services.load_service import update_load
from app.services.payment_service import record_payment


@pytest.fixture
def resources():
    with Session(engine, expire_on_commit=False) as db:
        org = Organization(name="Fictional concurrent finance", timezone="UTC", currency="USD")
        db.add(org)
        db.flush()
        user = User(organization_id=org.id, first_name="Fictional", last_name="Admin", email=f"{uuid4().hex}@example.test", password_hash="test-only", role="admin", is_active=True)
        customer = Customer(organization_id=org.id, company_name="Fictional", customer_type="broker")
        trucks = [Truck(organization_id=org.id, unit_number=uuid4().hex[:8], make="Example", model="Example", year=2024, equipment_type="other") for _ in range(2)]
        db.add_all([user, customer, *trucks])
        db.flush()
        load = Load(organization_id=org.id, customer_id=customer.id, truck_id=trucks[0].id, load_number=uuid4().hex, pickup_address="Origin", delivery_address="Destination", freight_rate=1000, status="delivered", actual_delivery_at=datetime.now(timezone.utc))
        booked = Load(organization_id=org.id, customer_id=customer.id, truck_id=trucks[0].id, load_number=uuid4().hex, pickup_address="Origin", delivery_address="Destination", freight_rate=1000)
        db.add_all([load, booked])
        db.commit()
        return org.id, user.id, load.id, booked.id, trucks[0].id, trucks[1].id


def create_invoice_data(load_id, amount="1000"):
    return InvoiceCreate(load_id=load_id, invoice_number=uuid4().hex, issue_date=date(2026, 1, 1), due_date=date(2026, 1, 31), amount=amount)


def make_invoice(resources, amount="1000"):
    org_id, _, load_id, _, _, _ = resources
    with Session(engine, expire_on_commit=False) as db:
        return create_invoice(db, db.get(Organization, org_id), create_invoice_data(load_id, amount)).id


def race(functions):
    barrier = Barrier(len(functions))
    def run(function):
        with Session(engine, expire_on_commit=False) as db:
            barrier.wait(timeout=5)
            try:
                return function(db)
            except HTTPException as error:
                return error.status_code
    with ThreadPoolExecutor(max_workers=len(functions)) as pool:
        return list(pool.map(run, functions))


def test_concurrent_invoice_creation_cannot_overbill(resources):
    org_id, _, load_id, _, _, _ = resources
    functions = [lambda db: (create_invoice(db, db.get(Organization, org_id), create_invoice_data(load_id, "600")), 201)[1] for _ in range(2)]
    assert sorted(race(functions)) == [201, 409]
    with Session(engine) as db:
        assert db.scalar(select(func.sum(Invoice.amount)).where(Invoice.organization_id == org_id, Invoice.load_id == load_id, ~Invoice.is_void)) == 600


@pytest.mark.parametrize("same_key", [True, False])
def test_concurrent_payments_serialize_and_are_idempotent(resources, same_key):
    org_id, user_id, _, _, _, _ = resources
    invoice_id = make_invoice(resources)
    key = uuid4()
    def pay(db, token):
        data = PaymentCreate(amount="700", payment_date=date(2026, 1, 1), payment_method="ach", idempotency_key=token)
        result, created = record_payment(db, db.get(Organization, org_id), user_id, invoice_id, data)
        return 201 if created else 200
    results = race([lambda db: pay(db, key), lambda db: pay(db, key if same_key else uuid4())])
    assert sorted(results) == ([200, 201] if same_key else [201, 409])
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Payment).where(Payment.invoice_id == invoice_id)) == 1
        assert db.scalar(select(func.sum(Payment.amount)).where(Payment.invoice_id == invoice_id)) == 700


def test_same_idempotency_key_on_different_invoices(resources):
    org_id, user_id, _, _, _, _ = resources
    first, second = make_invoice(resources, "500"), make_invoice(resources, "500")
    key = uuid4()
    def pay(db, invoice_id):
        data = PaymentCreate(amount="100", payment_date=date(2026, 1, 1), payment_method="ach", idempotency_key=key)
        _, created = record_payment(db, db.get(Organization, org_id), user_id, invoice_id, data)
        return 201 if created else 200
    assert sorted(race([lambda db: pay(db, first), lambda db: pay(db, second)])) == [201, 409]
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Payment).where(Payment.organization_id == org_id, Payment.idempotency_key == key)) == 1


@pytest.mark.parametrize("action", ["void", "reduce"])
def test_payment_competes_with_invoice_mutation(resources, action):
    org_id, user_id, _, _, _, _ = resources
    invoice_id = make_invoice(resources)
    def pay(db):
        data = PaymentCreate(amount="800", payment_date=date(2026, 1, 1), payment_method="ach", idempotency_key=uuid4())
        record_payment(db, db.get(Organization, org_id), user_id, invoice_id, data)
        return 201
    def mutate(db):
        org = db.get(Organization, org_id)
        if action == "void":
            void_invoice(db, org, invoice_id)
        else:
            update_invoice(db, org, invoice_id, InvoiceUpdate(amount="500"))
        return 200
    results = race([pay, mutate])
    assert 409 in results and (201 in results or 200 in results)
    with Session(engine) as db:
        invoice = db.get(Invoice, invoice_id)
        paid = db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.invoice_id == invoice_id))
        assert paid <= invoice.amount
        assert not invoice.is_void or paid == 0


def test_expense_creation_races_load_reassignment(resources):
    org_id, user_id, _, booked_id, first_truck, second_truck = resources
    def create(db):
        data = ExpenseCreate(truck_id=first_truck, load_id=booked_id, category="diesel", financial_classification="operating", amount="100", expense_date=date(2026, 1, 1))
        create_expense(db, db.get(Organization, org_id), user_id, data)
        return 201
    def reassign(db):
        update_load(db, org_id, booked_id, LoadUpdate(truck_id=second_truck))
        return 200
    results = race([create, reassign])
    assert 409 in results and (201 in results or 200 in results)
    with Session(engine) as db:
        saved = db.get(Load, booked_id)
        expenses = db.scalars(select(Expense).where(Expense.organization_id == org_id, Expense.load_id == booked_id)).all()
        assert all(expense.truck_id == saved.truck_id for expense in expenses)


@pytest.mark.parametrize("conflict", [False, True])
def test_concurrent_expense_idempotency(resources, conflict):
    org_id, user_id, _, _, _, _ = resources
    key = uuid4()
    def create(db, amount):
        data = ExpenseCreate(category="diesel", financial_classification="operating", amount=amount, expense_date=date(2026, 1, 1))
        _, created = create_expense(db, db.get(Organization, org_id), user_id, data, key)
        return 201 if created else 200
    result = race([lambda db: create(db, "100"), lambda db: create(db, "101" if conflict else "100")])
    assert sorted(result) == ([201, 409] if conflict else [200, 201])
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Expense).where(Expense.organization_id == org_id, Expense.idempotency_key == key)) == 1


def test_financial_tenant_foreign_keys_and_rollback(resources):
    org_id, user_id, load_id, _, truck_id, _ = resources
    invoice_id = make_invoice(resources)
    with Session(engine, expire_on_commit=False) as db:
        other = Organization(name="Fictional other finance", timezone="UTC", currency="USD")
        db.add(other)
        db.commit()
        invalid = [
            Invoice(organization_id=other.id, load_id=load_id, invoice_number=uuid4().hex, issue_date=date(2026, 1, 1), due_date=date(2026, 2, 1), amount=1, currency="USD"),
            Payment(organization_id=other.id, invoice_id=invoice_id, recorded_by=user_id, amount=1, payment_date=date(2026, 1, 1), payment_method="cash", idempotency_key=uuid4()),
            Expense(organization_id=other.id, truck_id=truck_id, recorded_by=user_id, category="diesel", financial_classification="operating", amount=1, expense_date=date(2026, 1, 1)),
        ]
        for record in invalid:
            db.add(record)
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()
            assert db.scalar(select(Organization.id).where(Organization.id == org_id)) == org_id


def test_invoice_number_and_payment_key_can_repeat_in_another_tenant(resources):
    org_id, user_id, load_id, _, _, _ = resources
    key = uuid4()
    number = uuid4().hex
    with Session(engine, expire_on_commit=False) as db:
        other = Organization(name="Fictional second finance", timezone="UTC", currency="USD")
        db.add(other)
        db.flush()
        user = User(organization_id=other.id, first_name="Fictional", last_name="Admin", email=f"{uuid4().hex}@example.test", password_hash="test-only", role="admin", is_active=True)
        customer = Customer(organization_id=other.id, company_name="Fictional", customer_type="broker")
        truck = Truck(organization_id=other.id, unit_number=uuid4().hex[:8], make="Example", model="Example", year=2024, equipment_type="other")
        db.add_all([user, customer, truck])
        db.flush()
        load = Load(organization_id=other.id, customer_id=customer.id, truck_id=truck.id, load_number=uuid4().hex, pickup_address="Origin", delivery_address="Destination", freight_rate=1000, status="delivered", actual_delivery_at=datetime.now(timezone.utc))
        db.add(load)
        db.commit()
        for org, actor, current_load in [(db.get(Organization, org_id), user_id, load_id), (other, user.id, load.id)]:
            data = create_invoice_data(current_load, "100")
            data.invoice_number = number
            inv = create_invoice(db, org, data)
            pay = PaymentCreate(amount="100", payment_date=date(2026, 1, 1), payment_method="cash", idempotency_key=key)
            _, created = record_payment(db, org, actor, inv.id, pay)
            assert created
        assert db.scalar(select(func.count()).select_from(Payment).where(Payment.idempotency_key == key)) == 2


def test_each_financial_tenant_foreign_key_is_enforced(resources):
    org_id, user_id, load_id, _, truck_id, _ = resources
    invoice_id = make_invoice(resources)
    with Session(engine, expire_on_commit=False) as db:
        other = Organization(name="Fictional FK tenant", timezone="UTC", currency="USD")
        db.add(other)
        db.flush()
        foreign_user = User(organization_id=other.id, first_name="Fictional", last_name="Admin", email=f"{uuid4().hex}@example.test", password_hash="test-only", role="admin", is_active=True)
        foreign_customer = Customer(organization_id=other.id, company_name="Fictional", customer_type="broker")
        foreign_truck = Truck(organization_id=other.id, unit_number=uuid4().hex[:8], make="Example", model="Example", year=2024, equipment_type="other")
        db.add_all([foreign_user, foreign_customer, foreign_truck])
        db.flush()
        foreign_load = Load(organization_id=other.id, customer_id=foreign_customer.id, truck_id=foreign_truck.id, load_number=uuid4().hex, pickup_address="Origin", delivery_address="Destination", freight_rate=1000, status="delivered", actual_delivery_at=datetime.now(timezone.utc))
        db.add(foreign_load)
        db.commit()
        foreign_invoice = create_invoice(db, other, create_invoice_data(foreign_load.id)).id
        payments = {"organization_id": org_id, "invoice_id": invoice_id, "recorded_by": user_id, "amount": 1, "payment_date": date(2026, 1, 1), "payment_method": "cash"}
        expenses = {"organization_id": org_id, "recorded_by": user_id, "category": "diesel", "financial_classification": "operating", "amount": 1, "expense_date": date(2026, 1, 1)}
        invalid = [
            ("fk_invoices_load_tenant", Invoice(organization_id=org_id, load_id=foreign_load.id, invoice_number=uuid4().hex, issue_date=date(2026, 1, 1), due_date=date(2026, 2, 1), amount=1, currency="USD")),
            ("fk_payments_invoice_tenant", Payment(**{**payments, "invoice_id": foreign_invoice}, idempotency_key=uuid4())),
            ("fk_payments_user_tenant", Payment(**{**payments, "recorded_by": foreign_user.id}, idempotency_key=uuid4())),
            ("fk_expenses_truck_tenant", Expense(**expenses, truck_id=foreign_truck.id)),
            ("fk_expenses_load_tenant", Expense(**expenses, load_id=foreign_load.id)),
            ("fk_expenses_user_tenant", Expense(**{**expenses, "recorded_by": foreign_user.id}, truck_id=truck_id)),
        ]
        for constraint, record in invalid:
            db.add(record)
            with pytest.raises(IntegrityError) as error:
                db.commit()
            assert error.value.orig.diag.constraint_name == constraint
            db.rollback()


@pytest.mark.parametrize("kind", ["invoice", "payment", "expense"])
def test_database_rejects_nonfinite_financial_amount(resources, kind):
    org_id, user_id, load_id, _, _, _ = resources
    invoice_id = make_invoice(resources)
    with Session(engine) as db:
        if kind == "invoice":
            record = Invoice(organization_id=org_id, load_id=load_id, invoice_number=uuid4().hex, issue_date=date(2026, 1, 1), due_date=date(2026, 2, 1), amount=Decimal("NaN"), currency="USD")
        elif kind == "payment":
            record = Payment(organization_id=org_id, invoice_id=invoice_id, recorded_by=user_id, amount=Decimal("NaN"), payment_date=date(2026, 1, 1), payment_method="cash", idempotency_key=uuid4())
        else:
            record = Expense(organization_id=org_id, recorded_by=user_id, amount=Decimal("NaN"), category="diesel", financial_classification="operating", expense_date=date(2026, 1, 1))
        db.add(record)
        with pytest.raises(IntegrityError) as error:
            db.commit()
        assert error.value.orig.diag.constraint_name == f"ck_{kind}s_amount"
        db.rollback()
        assert db.scalar(select(Organization.id).where(Organization.id == org_id)) == org_id
