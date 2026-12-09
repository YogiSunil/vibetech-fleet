import hashlib
import json
from uuid import UUID

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.errors import database_operation
from app.models import Expense, Load, Organization, Truck
from app.schemas.expense import ExpenseCreate, ExpenseResponse, ExpenseUpdate
from app.schemas.financial import business_date
from app.services.financial import lock_load


def _response(expense: Expense, effective_truck_id: UUID | None) -> ExpenseResponse:
    values = {column.name: getattr(expense, column.name) for column in Expense.__table__.columns}
    return ExpenseResponse(**values, effective_truck_id=effective_truck_id)


def _query(organization_id: UUID, user_id: UUID, is_admin: bool):
    query = select(Expense, func.coalesce(Expense.truck_id, Load.truck_id)).outerjoin(
        Load, (Expense.organization_id == Load.organization_id) & (Expense.load_id == Load.id)
    ).where(Expense.organization_id == organization_id)
    if not is_admin:
        query = query.where(Expense.recorded_by == user_id)
    return query


@database_operation
def get_expense(db: Session, organization_id: UUID, user_id: UUID, is_admin: bool, expense_id: UUID) -> ExpenseResponse:
    row = db.execute(_query(organization_id, user_id, is_admin).where(Expense.id == expense_id)).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Expense not found")
    return _response(*row)


@database_operation
def list_expenses(db: Session, organization_id: UUID, user_id: UUID, is_admin: bool, *, limit: int, offset: int, search: str | None, category: str | None, classification: str | None, truck_id: UUID | None, load_id: UUID | None, date_from, date_to, recorded_by: UUID | None) -> tuple[list[ExpenseResponse], int]:
    if recorded_by is not None and not is_admin and recorded_by != user_id:
        raise HTTPException(status_code=403, detail="Administrator access required")
    query = _query(organization_id, user_id, is_admin)
    if search:
        term = "%" + search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.where(or_(*(column.ilike(term, escape="\\") for column in (Expense.vendor, Expense.description, Expense.reference_number))))
    if category:
        query = query.where(Expense.category == category)
    if classification:
        query = query.where(Expense.financial_classification == classification)
    if truck_id:
        query = query.where(func.coalesce(Expense.truck_id, Load.truck_id) == truck_id)
    if load_id:
        query = query.where(Expense.load_id == load_id)
    if date_from:
        query = query.where(Expense.expense_date >= date_from)
    if date_to:
        query = query.where(Expense.expense_date <= date_to)
    if recorded_by:
        query = query.where(Expense.recorded_by == recorded_by)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(Expense.expense_date.desc(), Expense.id).offset(offset).limit(limit)).all()
    return [_response(*row) for row in rows], int(total or 0)


def _validate_attribution(db: Session, organization_id: UUID, truck_id: UUID | None, load: Load | None) -> None:
    if truck_id is not None:
        truck = db.scalar(select(Truck.id).where(Truck.organization_id == organization_id, Truck.id == truck_id))
        if truck is None:
            raise HTTPException(status_code=404, detail="Truck not found")
    if load is not None and truck_id is not None and load.truck_id != truck_id:
        raise HTTPException(status_code=409, detail="Truck does not match load assignment")


def _expense_hash(user_id: UUID, data: ExpenseCreate) -> str:
    values = data.model_dump(mode="json")
    values["amount"] = format(data.amount, ".2f")
    payload = json.dumps({"actor": str(user_id), "expense": values}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def _retry_expense(db: Session, organization_id: UUID, user_id: UUID, key: UUID, digest: str) -> ExpenseResponse | None:
    existing = db.scalar(select(Expense).where(Expense.organization_id == organization_id, Expense.idempotency_key == key))
    if existing is None:
        return None
    if existing.idempotency_hash != digest:
        raise HTTPException(status_code=409, detail="Idempotency key already used for a different expense")
    return get_expense(db, organization_id, user_id, True, existing.id)


@database_operation
def create_expense(db: Session, organization: Organization, user_id: UUID, data: ExpenseCreate, idempotency_key: UUID | None = None) -> tuple[ExpenseResponse, bool]:
    try:
        organization_id = organization.id
        digest = _expense_hash(user_id, data)
        if idempotency_key is not None:
            existing = _retry_expense(db, organization_id, user_id, idempotency_key, digest)
            if existing is not None:
                db.rollback()
                return existing, False
        if data.expense_date > business_date(organization):
            raise HTTPException(status_code=422, detail="Expense date cannot be in the future")
        load = lock_load(db, organization.id, data.load_id) if data.load_id else None
        _validate_attribution(db, organization.id, data.truck_id, load)
        expense = Expense(organization_id=organization_id, recorded_by=user_id,
                          idempotency_key=idempotency_key, idempotency_hash=digest if idempotency_key is not None else None, **data.model_dump())
        db.add(expense)
        try:
            db.commit()
        except IntegrityError as error:
            db.rollback()
            constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
            if constraint != "uq_expenses_organization_idempotency" or idempotency_key is None:
                raise
            existing = _retry_expense(db, organization_id, user_id, idempotency_key, digest)
            if existing is None:
                raise
            db.rollback()
            return existing, False
        return get_expense(db, organization_id, user_id, True, expense.id), True
    except HTTPException:
        db.rollback()
        raise


@database_operation
def update_expense(db: Session, organization: Organization, user_id: UUID, expense_id: UUID, changes: ExpenseUpdate) -> ExpenseResponse:
    try:
        original = db.execute(select(Expense.load_id).where(Expense.organization_id == organization.id, Expense.id == expense_id)).one_or_none()
        if original is None:
            raise HTTPException(status_code=404, detail="Expense not found")
        updates = changes.model_dump(exclude_unset=True)
        target_load = updates.get("load_id", original.load_id)
        loads = {}
        for load_id in sorted({value for value in (original.load_id, target_load) if value is not None}, key=str):
            loads[load_id] = lock_load(db, organization.id, load_id)
        expense = db.scalar(select(Expense).where(Expense.organization_id == organization.id, Expense.id == expense_id).with_for_update().execution_options(populate_existing=True))
        if expense is None:
            raise HTTPException(status_code=404, detail="Expense not found")
        if expense.load_id != original.load_id:
            raise HTTPException(status_code=409, detail="Expense attribution changed; retry")
        merged = {field: getattr(expense, field) for field in ExpenseCreate.model_fields}
        merged.update(updates)
        try:
            validated = ExpenseCreate.model_validate(merged)
        except ValidationError:
            raise HTTPException(status_code=422, detail="Invalid expense update") from None
        if validated.expense_date > business_date(organization):
            raise HTTPException(status_code=422, detail="Expense date cannot be in the future")
        _validate_attribution(db, organization.id, validated.truck_id, loads.get(validated.load_id))
        for field in updates:
            setattr(expense, field, getattr(validated, field))
        db.commit()
        return get_expense(db, organization.id, user_id, True, expense_id)
    except HTTPException:
        db.rollback()
        raise
