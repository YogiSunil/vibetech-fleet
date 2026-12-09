import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, CHAR, CheckConstraint, Date, DateTime, ForeignKey, ForeignKeyConstraint, Index, Numeric, String, Text, UniqueConstraint, Uuid, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_invoices_organization_id_id"),
        UniqueConstraint("organization_id", "invoice_number", name="uq_invoices_organization_number"),
        ForeignKeyConstraint(["organization_id", "load_id"], ["loads.organization_id", "loads.id"], name="fk_invoices_load_tenant", ondelete="RESTRICT"),
        CheckConstraint("amount > 0 AND amount <> 'NaN'::numeric", name="ck_invoices_amount"),
        CheckConstraint("due_date >= issue_date", name="ck_invoices_dates"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="ck_invoices_currency"),
        Index("ix_invoices_organization_due", "organization_id", "due_date"),
        Index("ix_invoices_organization_load", "organization_id", "load_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    load_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    invoice_number: Mapped[str] = mapped_column(String(50), nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False, server_default=text("'USD'"))
    is_disputed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    is_void: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    notes: Mapped[str | None] = mapped_column(Text)
    billing_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
