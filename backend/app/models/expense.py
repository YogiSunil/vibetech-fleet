import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, ForeignKeyConstraint, Index, Numeric, String, Text, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Expense(Base):
    __tablename__ = "expenses"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_expenses_organization_id_id"),
        UniqueConstraint("organization_id", "idempotency_key", name="uq_expenses_organization_idempotency"),
        CheckConstraint("(idempotency_key IS NULL) = (idempotency_hash IS NULL)", name="ck_expenses_idempotency_pair"),
        ForeignKeyConstraint(["organization_id", "truck_id"], ["trucks.organization_id", "trucks.id"], name="fk_expenses_truck_tenant", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "load_id"], ["loads.organization_id", "loads.id"], name="fk_expenses_load_tenant", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "recorded_by"], ["users.organization_id", "users.id"], name="fk_expenses_user_tenant", ondelete="RESTRICT"),
        CheckConstraint("amount > 0 AND amount <> 'NaN'::numeric", name="ck_expenses_amount"),
        CheckConstraint("category IN ('diesel', 'reefer_fuel', 'def', 'driver_compensation', 'insurance', 'equipment_financing', 'maintenance', 'repairs', 'tires', 'tolls', 'parking', 'factoring', 'load_board', 'registration', 'office', 'other')", name="ck_expenses_category"),
        CheckConstraint("financial_classification IN ('operating', 'financing_principal', 'financing_interest', 'capital_expenditure', 'other_cash_outflow')", name="ck_expenses_classification"),
        Index("ix_expenses_organization_date", "organization_id", "expense_date"),
        Index("ix_expenses_organization_truck_date", "organization_id", "truck_id", "expense_date"),
        Index("ix_expenses_organization_load", "organization_id", "load_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    truck_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    load_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    recorded_by: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    financial_classification: Mapped[str] = mapped_column(String(30), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    expense_date: Mapped[date] = mapped_column(Date, nullable=False)
    vendor: Mapped[str | None] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    payment_method: Mapped[str | None] = mapped_column(String(30))
    reference_number: Mapped[str | None] = mapped_column(String(150))
    idempotency_key: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    idempotency_hash: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
