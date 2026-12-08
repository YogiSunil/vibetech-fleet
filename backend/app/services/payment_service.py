import logging
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.errors import database_operation
from app.models import Organization, Payment
from app.schemas.financial import business_date
from app.schemas.payment import PaymentCreate
from app.services.financial import lock_invoice, payment_total


logger = logging.getLogger(__name__)


def _existing(db: Session, organization_id: UUID, key: UUID) -> Payment | None:
    return db.scalar(select(Payment).where(Payment.organization_id == organization_id, Payment.idempotency_key == key))


def _retry(payment: Payment, invoice_id: UUID, data: PaymentCreate) -> Payment:
    if payment.invoice_id != invoice_id or any(
        getattr(payment, field) != value for field, value in data.model_dump().items()
    ):
        raise HTTPException(status_code=409, detail="Idempotency key already used for a different payment")
    return payment


@database_operation
def record_payment(db: Session, organization: Organization, user_id: UUID, invoice_id: UUID, data: PaymentCreate) -> tuple[Payment, bool]:
    try:
        invoice = lock_invoice(db, organization.id, invoice_id)
        existing = _existing(db, organization.id, data.idempotency_key)
        if existing is not None:
            result = _retry(existing, invoice_id, data)
            db.rollback()
            return result, False
        if data.payment_date > business_date(organization):
            raise HTTPException(status_code=422, detail="Payment date cannot be in the future")
        if invoice.is_void:
            raise HTTPException(status_code=409, detail="Void invoice cannot receive payments")
        paid = payment_total(db, organization.id, invoice_id)
        if paid > invoice.amount:
            logger.error("Invoice financial integrity violation: payments exceed amount")
            raise HTTPException(status_code=500, detail="Financial integrity error")
        if data.amount > invoice.amount - paid:
            raise HTTPException(status_code=409, detail="Payment exceeds outstanding balance")
        record = Payment(organization_id=organization.id, invoice_id=invoice_id, recorded_by=user_id, **data.model_dump())
        db.add(record)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
            if constraint != "uq_payments_organization_idempotency":
                raise
            existing = _existing(db, organization.id, data.idempotency_key)
            if existing is None:
                raise
            return _retry(existing, invoice_id, data), False
        db.refresh(record)
        return record, True
    except HTTPException:
        db.rollback()
        raise


@database_operation
def list_payments(db: Session, organization_id: UUID, invoice_id: UUID, *, limit: int, offset: int) -> tuple[list[Payment], int]:
    from app.models import Invoice

    exists = db.scalar(select(Invoice.id).where(Invoice.organization_id == organization_id, Invoice.id == invoice_id))
    if exists is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    filters = (Payment.organization_id == organization_id, Payment.invoice_id == invoice_id)
    total = db.scalar(select(func.count()).select_from(Payment).where(*filters))
    rows = db.scalars(select(Payment).where(*filters).order_by(Payment.payment_date.desc(), Payment.id).offset(offset).limit(limit)).all()
    return list(rows), int(total or 0)
