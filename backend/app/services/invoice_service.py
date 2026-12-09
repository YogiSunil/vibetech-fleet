import logging
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import case, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.errors import database_operation
from app.models import Customer, Invoice, Load, Organization, Payment, Truck
from app.schemas.financial import business_date
from app.schemas.invoice import InvoiceCreate, InvoiceResponse, InvoiceUpdate
from app.schemas.invoice_pdf import InvoiceBillingSnapshot
from app.services.financial import lock_invoice, lock_load, payment_total
from app.services.invoice_pdf_service import create_billing_snapshot


logger = logging.getLogger(__name__)


def _commit_invoice(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        diag = getattr(exc.orig, "diag", None)
        constraint = getattr(diag, "constraint_name", None)
        if constraint == "uq_invoices_organization_number":
            raise HTTPException(status_code=409, detail="Invoice number already exists") from None
        if constraint in {"ck_invoices_amount", "ck_invoices_dates", "ck_invoices_currency"}:
            raise HTTPException(status_code=422, detail="Invalid invoice") from None
        raise


def _invoice_query(organization: Organization):
    payments = (
        select(Payment.organization_id, Payment.invoice_id, func.sum(Payment.amount).label("paid"))
        .where(Payment.organization_id == organization.id)
        .group_by(Payment.organization_id, Payment.invoice_id).subquery()
    )
    paid = func.coalesce(payments.c.paid, Decimal("0"))
    payment_status = case((paid == 0, "unpaid"), (paid < Invoice.amount, "partially_paid"), else_="paid")
    overdue = (~Invoice.is_void) & (paid < Invoice.amount) & (Invoice.due_date < business_date(organization))
    query = (
        select(Invoice, Load.load_number, Customer.id, Customer.company_name, paid, payment_status, overdue)
        .join(Load, (Load.organization_id == Invoice.organization_id) & (Load.id == Invoice.load_id))
        .join(Customer, (Customer.organization_id == Load.organization_id) & (Customer.id == Load.customer_id))
        .outerjoin(payments, (payments.c.organization_id == Invoice.organization_id) & (payments.c.invoice_id == Invoice.id))
        .where(Invoice.organization_id == organization.id)
    )
    return query, paid, payment_status, overdue


def _response(row) -> InvoiceResponse:
    invoice, load_number, customer_id, customer_name, paid, payment_status, overdue = row
    if paid > invoice.amount:
        logger.error("Invoice financial integrity violation: payments exceed amount")
        raise HTTPException(status_code=500, detail="Financial integrity error")
    values = {column.name: getattr(invoice, column.name) for column in Invoice.__table__.columns}
    return InvoiceResponse(
        **values, load_number=load_number, customer_id=customer_id, customer_name=customer_name,
        total_paid=paid, outstanding_balance=Decimal("0") if invoice.is_void else invoice.amount - paid,
        payment_status=payment_status, is_overdue=overdue,
    )


@database_operation
def get_invoice(db: Session, organization: Organization, invoice_id: UUID) -> InvoiceResponse:
    query, _, _, _ = _invoice_query(organization)
    row = db.execute(query.where(Invoice.id == invoice_id)).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return _response(row)


@database_operation
def get_invoice_pdf_data(
    db: Session,
    organization: Organization,
    invoice_id: UUID,
) -> tuple[InvoiceResponse, InvoiceBillingSnapshot]:
    query, _, _, _ = _invoice_query(organization)
    row = db.execute(query.where(Invoice.id == invoice_id)).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    try:
        snapshot = InvoiceBillingSnapshot.model_validate(row[0].billing_snapshot)
    except (ValidationError, TypeError):
        logger.error("Invoice PDF snapshot is missing or invalid")
        raise HTTPException(status_code=500, detail="Invoice document unavailable") from None
    return _response(row), snapshot


@database_operation
def list_invoices(db: Session, organization: Organization, *, limit: int, offset: int, search: str | None, payment_status: str | None, overdue: bool | None, disputed: bool | None, void: bool | None, customer_id: UUID | None, load_id: UUID | None, issue_from, issue_to, due_from, due_to) -> tuple[list[InvoiceResponse], int]:
    query, paid, status, is_overdue = _invoice_query(organization)
    if search:
        term = "%" + search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.where(or_(*(column.ilike(term, escape="\\") for column in (Invoice.invoice_number, Load.load_number, Customer.company_name))))
    if payment_status:
        query = query.where(status == payment_status)
        if void is None and payment_status in {"unpaid", "partially_paid"}:
            query = query.where(~Invoice.is_void)
    if overdue is not None:
        query = query.where(is_overdue == overdue)
    if disputed is not None:
        query = query.where(Invoice.is_disputed == disputed)
    if void is not None:
        query = query.where(Invoice.is_void == void)
    if customer_id:
        query = query.where(Customer.id == customer_id)
    if load_id:
        query = query.where(Invoice.load_id == load_id)
    for column, start, end in ((Invoice.issue_date, issue_from, issue_to), (Invoice.due_date, due_from, due_to)):
        if start:
            query = query.where(column >= start)
        if end:
            query = query.where(column <= end)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(Invoice.issue_date.desc(), Invoice.id).offset(offset).limit(limit)).all()
    return [_response(row) for row in rows], int(total or 0)


def _check_billable(db: Session, organization_id: UUID, load: Load, amount: Decimal, exclude: UUID | None = None) -> None:
    query = select(func.coalesce(func.sum(Invoice.amount), 0)).where(
        Invoice.organization_id == organization_id, Invoice.load_id == load.id, ~Invoice.is_void,
    )
    if exclude is not None:
        query = query.where(Invoice.id != exclude)
    billed = db.scalar(query)
    if billed + amount > load.freight_rate + load.additional_charges:
        raise HTTPException(status_code=409, detail="Invoice exceeds remaining load revenue")


@database_operation
def create_invoice(db: Session, organization: Organization, data: InvoiceCreate) -> InvoiceResponse:
    try:
        load = lock_load(db, organization.id, data.load_id)
        if load.status != "delivered":
            raise HTTPException(status_code=409, detail="Only delivered loads can be invoiced")
        snapshot_organization = db.scalar(
            select(Organization)
            .where(Organization.id == organization.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if snapshot_organization is None:
            raise HTTPException(status_code=409, detail="Invoice billing details are unavailable")
        currency = data.currency or snapshot_organization.currency
        if currency != snapshot_organization.currency:
            raise HTTPException(status_code=422, detail="Currency must match organization currency")
        _check_billable(db, organization.id, load, data.amount)
        customer = db.scalar(
            select(Customer)
            .where(Customer.organization_id == organization.id, Customer.id == load.customer_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        truck = db.scalar(
            select(Truck)
            .where(Truck.organization_id == organization.id, Truck.id == load.truck_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ) if load.truck_id else None
        if customer is None:
            raise HTTPException(status_code=409, detail="Invoice billing details are unavailable")
        record = Invoice(
            organization_id=organization.id,
            **data.model_dump(exclude={"currency"}),
            currency=currency,
            billing_snapshot=create_billing_snapshot(snapshot_organization, customer, load, truck),
        )
        db.add(record)
        _commit_invoice(db)
        return get_invoice(db, organization, record.id)
    except HTTPException:
        db.rollback()
        raise


@database_operation
def update_invoice(db: Session, organization: Organization, invoice_id: UUID, changes: InvoiceUpdate) -> InvoiceResponse:
    try:
        load_id = db.scalar(select(Invoice.load_id).where(Invoice.organization_id == organization.id, Invoice.id == invoice_id))
        if load_id is None:
            raise HTTPException(status_code=404, detail="Invoice not found")
        load = lock_load(db, organization.id, load_id)
        invoice = lock_invoice(db, organization.id, invoice_id)
        if invoice.is_void:
            raise HTTPException(status_code=409, detail="Void invoice cannot be modified")
        updates = changes.model_dump(exclude_unset=True)
        paid = payment_total(db, organization.id, invoice_id)
        if paid > invoice.amount:
            logger.error("Invoice financial integrity violation: payments exceed amount")
            raise HTTPException(status_code=500, detail="Financial integrity error")
        if paid > 0 and any(field in updates and updates[field] != getattr(invoice, field) for field in ("invoice_number", "amount", "currency", "issue_date")):
            raise HTTPException(status_code=409, detail="Paid invoice financial fields are immutable")
        if updates.get("currency", invoice.currency) != organization.currency:
            raise HTTPException(status_code=422, detail="Currency must match organization currency")
        if updates.get("due_date", invoice.due_date) < updates.get("issue_date", invoice.issue_date):
            raise HTTPException(status_code=422, detail="Due date cannot precede issue date")
        _check_billable(db, organization.id, load, updates.get("amount", invoice.amount), invoice.id)
        for field, value in updates.items():
            setattr(invoice, field, value)
        _commit_invoice(db)
        return get_invoice(db, organization, invoice_id)
    except HTTPException:
        db.rollback()
        raise


@database_operation
def void_invoice(db: Session, organization: Organization, invoice_id: UUID) -> InvoiceResponse:
    try:
        load_id = db.scalar(select(Invoice.load_id).where(Invoice.organization_id == organization.id, Invoice.id == invoice_id))
        if load_id is None:
            raise HTTPException(status_code=404, detail="Invoice not found")
        lock_load(db, organization.id, load_id)
        invoice = lock_invoice(db, organization.id, invoice_id)
        if payment_total(db, organization.id, invoice_id) > 0:
            raise HTTPException(status_code=409, detail="Invoice with payments cannot be voided")
        invoice.is_void = True
        _commit_invoice(db)
        return get_invoice(db, organization, invoice_id)
    except HTTPException:
        db.rollback()
        raise
