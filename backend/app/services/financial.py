from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Invoice, Load, Payment


def lock_load(db: Session, organization_id: UUID, load_id: UUID) -> Load:
    record = db.scalar(
        select(Load).where(Load.organization_id == organization_id, Load.id == load_id)
        .with_for_update().execution_options(populate_existing=True)
    )
    if record is None:
        raise HTTPException(status_code=404, detail="Load not found")
    return record


def lock_invoice(db: Session, organization_id: UUID, invoice_id: UUID) -> Invoice:
    record = db.scalar(
        select(Invoice).where(Invoice.organization_id == organization_id, Invoice.id == invoice_id)
        .with_for_update().execution_options(populate_existing=True)
    )
    if record is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return record


def payment_total(db: Session, organization_id: UUID, invoice_id: UUID) -> Decimal:
    return db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.organization_id == organization_id, Payment.invoice_id == invoice_id,
        )
    )
