"""Explicit, isolated fictional demonstration dataset."""
from datetime import datetime, timedelta, timezone
from getpass import getpass
from uuid import NAMESPACE_URL, uuid4, uuid5

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import Customer, Expense, Invoice, Load, Organization, Payment, Truck, User
from app.schemas.customer import CustomerCreate
from app.schemas.expense import ExpenseCreate
from app.schemas.invoice import InvoiceCreate
from app.schemas.load import LoadData
from app.schemas.payment import PaymentCreate
from app.schemas.settings import UserCreate
from app.schemas.truck import TruckCreate
from app.services.invoice_pdf_service import create_billing_snapshot


ORGANIZATION_ID = uuid5(NAMESPACE_URL, "https://example.com/vibetech-fleet/showcase")
ADMIN_EMAIL = "fleet-demo-admin@example.com"
EMPLOYEE_EMAIL = "fleet-demo-employee@example.com"


def seed_showcase(db: Session, admin_password: str, employee_password: str) -> bool:
    if settings.APP_ENV != "development":
        raise ValueError("Showcase seeding is permitted only in development.")
    if not all(12 <= len(password) <= 128 for password in (admin_password, employee_password)):
        raise ValueError("Passwords must contain 12 to 128 characters.")
    db.execute(text("SELECT pg_advisory_xact_lock(721948310624)"))
    if db.get(Organization, ORGANIZATION_ID) is not None:
        db.rollback()
        return False
    if db.scalar(select(User.id).where(User.email.in_([ADMIN_EMAIL, EMPLOYEE_EMAIL])).limit(1)) is not None:
        raise ValueError("A showcase account email is already in use; no records were changed.")

    org = Organization(id=ORGANIZATION_ID, name="Fictional Showcase Fleet", timezone="UTC", currency="USD", is_active=True)
    db.add(org)
    db.flush()
    users = []
    for role, email, password in (("admin", ADMIN_EMAIL, admin_password), ("employee", EMPLOYEE_EMAIL, employee_password)):
        data = UserCreate(first_name="Fictional", last_name=role.title(), email=email, role=role, password=password)
        user = User(organization_id=org.id, first_name=data.first_name, last_name=data.last_name,
                    email=str(data.email), role=data.role, password_hash=hash_password(data.password), is_active=True)
        db.add(user)
        users.append(user)
    trucks = []
    for index in range(4):
        data = TruckCreate(unit_number=f"DEMO-{index + 1:03}", make="Example", model="Carrier",
                           year=2024, equipment_type="tractor", status="dispatched" if index < 2 else "available",
                           average_mpg="8", fixed_cost_per_day="150", maintenance_cost_per_mile="0.15",
                           driver_pay_type="per_mile", driver_pay_rate="0.55", has_reefer=index == 0)
        truck = Truck(organization_id=org.id, **data.model_dump())
        db.add(truck)
        trucks.append(truck)
    customers = []
    for index in range(6):
        data = CustomerCreate(company_name=f"Fictional Customer {index + 1}", customer_type="broker",
                              email=f"showcase-customer-{index + 1}@example.com")
        customer = Customer(organization_id=org.id, **data.model_dump())
        db.add(customer)
        customers.append(customer)
    db.flush()

    now = datetime.now(timezone.utc)
    today = now.date()
    loads = []
    for index in range(16):
        state = "delivered" if index < 10 else "in_transit" if index < 12 else "booked" if index < 15 else "cancelled"
        truck_index = index - 10 if 10 <= index < 12 else index % 4
        data = LoadData(customer_id=customers[index % 6].id, truck_id=trucks[truck_index].id,
                        load_number=f"DEMO-LOAD-{index + 1:03}", status=state,
                        pickup_address="Fictional Origin", delivery_address="Fictional Destination",
                        actual_delivery_at=now - timedelta(days=index % min(today.day, 6)) if state == "delivered" else None,
                        freight_rate="1000", additional_charges="50", loaded_miles="400",
                        deadhead_miles="50", repositioning_miles="25")
        load = Load(organization_id=org.id, **data.model_dump())
        db.add(load)
        loads.append(load)
    db.flush()
    for index in range(6):
        issue = today - timedelta(days=30) if index < 2 else today
        due = today - timedelta(days=1) if index < 2 else today + timedelta(days=30)
        data = InvoiceCreate(load_id=loads[index].id, invoice_number=f"DEMO-INV-{index + 1:03}",
                             issue_date=issue, due_date=due, amount="800", currency="USD")
        if data.amount > loads[index].freight_rate + loads[index].additional_charges:
            raise ValueError("Showcase invoice exceeds load revenue.")
        invoice = Invoice(
            organization_id=org.id,
            billing_snapshot=create_billing_snapshot(org, customers[index % 6], loads[index], trucks[index % 4]),
            **data.model_dump(),
        )
        db.add(invoice)
        db.flush()
        if index >= 2:
            payment = PaymentCreate(amount="250" if index < 4 else "800", payment_date=today,
                                    payment_method="ach", idempotency_key=uuid4())
            if payment.amount > invoice.amount:
                raise ValueError("Showcase payment exceeds invoice amount.")
            db.add(Payment(organization_id=org.id, invoice_id=invoice.id, recorded_by=users[0].id, **payment.model_dump()))
    for index, classification in enumerate(("operating", "operating", "operating", "financing_principal", "capital_expenditure")):
        data = ExpenseCreate(category="diesel" if index < 3 else "equipment_financing", financial_classification=classification,
                             amount=str(100 + index * 25), expense_date=today, vendor="Fictional Vendor",
                             truck_id=trucks[0].id if index == 0 else None, load_id=loads[1].id if index == 1 else None)
        db.add(Expense(organization_id=org.id, recorded_by=users[0].id, **data.model_dump()))
    db.commit()
    return True


def main() -> None:
    if settings.APP_ENV != "development":
        raise SystemExit("Showcase seeding is permitted only in development.")
    passwords = []
    for role in ("administrator", "employee"):
        password = getpass(f"Enter {role} showcase password: ")
        if password != getpass(f"Confirm {role} showcase password: "):
            raise SystemExit("Passwords do not match.")
        passwords.append(password)
    try:
        with SessionLocal() as db:
            created = seed_showcase(db, *passwords)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    except SQLAlchemyError:
        raise SystemExit("Showcase creation failed; the transaction was rolled back.") from None
    print("Fictional showcase created." if created else "Showcase already exists; no changes made.")
    print(f"Administrator: {ADMIN_EMAIL}; employee: {EMPLOYEE_EMAIL}")


if __name__ == "__main__":
    main()
