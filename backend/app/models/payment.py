import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, ForeignKeyConstraint, Index, Numeric, String, Text, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_payments_organization_id_id"),
        UniqueConstraint("organization_id", "idempotency_key", name="uq_payments_organization_idempotency"),
        ForeignKeyConstraint(["organization_id", "invoice_id"], ["invoices.organization_id", "invoices.id"], name="fk_payments_invoice_tenant", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "recorded_by"], ["users.organization_id", "users.id"], name="fk_payments_user_tenant", ondelete="RESTRICT"),
        CheckConstraint("amount > 0 AND amount <> 'NaN'::numeric", name="ck_payments_amount"),
        CheckConstraint("payment_method IN ('ach', 'wire', 'check', 'factoring', 'cash', 'other')", name="ck_payments_method"),
        Index("ix_payments_organization_invoice", "organization_id", "invoice_id"),
        Index("ix_payments_organization_date", "organization_id", "payment_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    invoice_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    recorded_by: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    payment_date: Mapped[date] = mapped_column(Date, nullable=False)
    payment_method: Mapped[str] = mapped_column(String(30), nullable=False)
    transaction_reference: Mapped[str | None] = mapped_column(String(150))
    idempotency_key: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
