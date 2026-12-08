from uuid import UUID

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.errors import database_operation
from app.models import Customer
from app.schemas.customer import CustomerCreate, CustomerUpdate


def _commit_customer(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        diagnostic = getattr(exc.orig, "diag", None)
        if getattr(diagnostic, "table_name", None) == "customers" and getattr(diagnostic, "constraint_name", None) in {"ck_customers_type", "ck_customers_payment_terms"}:
            raise HTTPException(status_code=422, detail="Invalid customer") from None
        raise


def _get_customer(db: Session, organization_id: UUID, customer_id: UUID, *, lock: bool = False) -> Customer:
    query = select(Customer).where(Customer.id == customer_id, Customer.organization_id == organization_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    customer = db.scalar(query)
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer


@database_operation
def create_customer(db: Session, organization_id: UUID, data: CustomerCreate) -> Customer:
    customer = Customer(organization_id=organization_id, **data.model_dump())
    db.add(customer)
    _commit_customer(db)
    db.refresh(customer)
    return customer


@database_operation
def get_customer(db: Session, organization_id: UUID, customer_id: UUID) -> Customer:
    return _get_customer(db, organization_id, customer_id)


@database_operation
def list_customers(db: Session, organization_id: UUID, *, limit: int, offset: int, search: str | None, customer_type: str | None, is_active: bool | None) -> tuple[list[Customer], int]:
    filters = [Customer.organization_id == organization_id]
    if search:
        term = "%" + search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        filters.append(or_(*(column.ilike(term, escape="\\") for column in (Customer.company_name, Customer.contact_name, Customer.mc_number, Customer.usdot_number, Customer.email))))
    if customer_type:
        filters.append(Customer.customer_type == customer_type)
    if is_active is not None:
        filters.append(Customer.is_active == is_active)
    total = db.scalar(select(func.count()).select_from(Customer).where(*filters))
    records = list(db.scalars(select(Customer).where(*filters).order_by(Customer.company_name, Customer.id).offset(offset).limit(limit)))
    return records, int(total or 0)


@database_operation
def update_customer(db: Session, organization_id: UUID, customer_id: UUID, changes: CustomerUpdate) -> Customer:
    customer = _get_customer(db, organization_id, customer_id, lock=True)
    updates = changes.model_dump(exclude_unset=True)
    merged = {field: getattr(customer, field) for field in CustomerCreate.model_fields}
    merged.update(updates)
    try:
        validated = CustomerCreate.model_validate(merged)
    except ValidationError:
        db.rollback()
        raise HTTPException(status_code=422, detail="Invalid customer update") from None
    for field in updates:
        setattr(customer, field, getattr(validated, field))
    _commit_customer(db)
    db.refresh(customer)
    return customer
