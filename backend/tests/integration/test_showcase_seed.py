import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import verify_password
from app.db.session import engine
from app.models import Customer, Expense, Invoice, Load, Organization, Payment, Truck, User
from app.scripts.seed_showcase import ADMIN_EMAIL, ORGANIZATION_ID, seed_showcase


def test_showcase_is_isolated_repeatable_and_financially_consistent(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "development")
    with Session(engine, expire_on_commit=False) as db:
        other = Organization(name="Fictional unrelated organization", timezone="UTC", currency="USD")
        db.add(other)
        db.commit()
        other_id = other.id
        assert seed_showcase(db, "fictional-admin-123", "fictional-employee-123")
        assert not seed_showcase(db, "different-admin-123", "different-employee-123")
        counts = {}
        for model in (User, Truck, Customer, Load, Invoice, Payment, Expense):
            counts[model.__name__] = db.scalar(select(func.count()).select_from(model).where(model.organization_id == ORGANIZATION_ID))
            assert db.scalar(select(func.count()).select_from(model).where(model.organization_id == other_id)) == 0
        assert counts == {"User": 2, "Truck": 4, "Customer": 6, "Load": 16, "Invoice": 6, "Payment": 4, "Expense": 5}
        admin = db.scalar(select(User).where(User.email == ADMIN_EMAIL))
        assert verify_password("fictional-admin-123", admin.password_hash)
        assert not verify_password("different-admin-123", admin.password_hash)
        in_transit = db.scalars(select(Load).where(Load.organization_id == ORGANIZATION_ID, Load.status == "in_transit")).all()
        assert len(in_transit) == 2 and all(db.get(Truck, load.truck_id).status == "dispatched" for load in in_transit)
        for invoice in db.scalars(select(Invoice).where(Invoice.organization_id == ORGANIZATION_ID)):
            load = db.get(Load, invoice.load_id)
            paid = db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.invoice_id == invoice.id))
            assert load.status == "delivered" and invoice.amount <= load.freight_rate + load.additional_charges
            assert paid <= invoice.amount
            assert invoice.billing_snapshot["source"] == "invoice_created"
            assert invoice.billing_snapshot["shipment"]["load_number"] == load.load_number


def test_showcase_rejects_production(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    with Session(engine) as db:
        with pytest.raises(ValueError, match="only in development"):
            seed_showcase(db, "fictional-admin-123", "fictional-employee-123")
