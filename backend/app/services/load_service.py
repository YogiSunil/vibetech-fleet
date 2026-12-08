from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import CheckConstraint, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.errors import database_operation
from app.models import Customer, Expense, Load
from app.schemas.load import LoadCreate, LoadData, LoadStatusUpdate, LoadUpdate
from app.services.customer_service import _get_customer
from app.services.truck_service import _get_truck


_LOAD_CHECKS = {c.name for c in Load.__table__.constraints if isinstance(c, CheckConstraint)}
_TRANSITIONS = {"booked": {"in_transit", "cancelled"}, "in_transit": {"delivered", "cancelled"}}


def _commit_load(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        diagnostic = getattr(exc.orig, "diag", None)
        table = getattr(diagnostic, "table_name", None)
        constraint = getattr(diagnostic, "constraint_name", None)
        if table == "loads" and constraint in {"uq_loads_organization_load_number", "uq_loads_active_truck"}:
            raise HTTPException(status_code=409, detail="Load conflicts with an existing load or active truck assignment") from None
        if table == "loads" and constraint in _LOAD_CHECKS:
            raise HTTPException(status_code=422, detail="Invalid load profile") from None
        raise


def _get_load(db: Session, organization_id: UUID, load_id: UUID, *, lock: bool = False) -> Load:
    query = select(Load).where(Load.organization_id == organization_id, Load.id == load_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    record = db.scalar(query)
    if record is None:
        raise HTTPException(status_code=404, detail="Load not found")
    return record


def _assignment(db: Session, organization_id: UUID, customer_id: UUID | None, truck_id: UUID | None) -> None:
    if customer_id is not None:
        customer = _get_customer(db, organization_id, customer_id, lock=True)
        if not customer.is_active:
            raise HTTPException(status_code=409, detail="Customer is inactive")
    if truck_id is not None:
        truck = _get_truck(db, organization_id, truck_id, for_update=True)
        if truck.status not in {"available", "dispatched"}:
            raise HTTPException(status_code=409, detail="Truck is unavailable")


@database_operation
def create_load(db: Session, organization_id: UUID, data: LoadCreate) -> Load:
    try:
        _assignment(db, organization_id, data.customer_id, data.truck_id)
        record = Load(organization_id=organization_id, **data.model_dump())
        db.add(record)
        _commit_load(db)
        db.refresh(record)
        return record
    except HTTPException:
        db.rollback()
        raise


@database_operation
def get_load(db: Session, organization_id: UUID, load_id: UUID) -> Load:
    return _get_load(db, organization_id, load_id)


@database_operation
def list_loads(db: Session, organization_id: UUID, *, limit: int, offset: int, search: str | None, load_status: str | None, customer_id: UUID | None, truck_id: UUID | None, pickup_from: date | None, pickup_to: date | None, delivered_from: date | None, delivered_to: date | None) -> tuple[list[Load], int]:
    filters = [Load.organization_id == organization_id]
    if search:
        term = "%" + search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        filters.append(or_(*(column.ilike(term, escape="\\") for column in (Load.load_number, Load.broker_load_number, Load.driver_name, Load.pickup_address, Load.delivery_address, Customer.company_name))))
    if load_status:
        filters.append(Load.status == load_status)
    if customer_id:
        filters.append(Load.customer_id == customer_id)
    if truck_id:
        filters.append(Load.truck_id == truck_id)
    for column, start, end in ((Load.pickup_at, pickup_from, pickup_to), (Load.actual_delivery_at, delivered_from, delivered_to)):
        if start:
            filters.append(column >= datetime.combine(start, time.min, tzinfo=timezone.utc))
        if end == date.max:
            filters.append(column <= datetime.max.replace(tzinfo=timezone.utc))
        elif end:
            filters.append(column < datetime.combine(end + timedelta(days=1), time.min, tzinfo=timezone.utc))
    base = select(Load).join(Customer, (Customer.id == Load.customer_id) & (Customer.organization_id == Load.organization_id)).where(*filters)
    count = db.scalar(select(func.count()).select_from(base.subquery()))
    records = list(db.scalars(base.order_by(Load.load_number, Load.id).limit(limit).offset(offset)))
    return records, int(count or 0)


@database_operation
def update_load(db: Session, organization_id: UUID, load_id: UUID, changes: LoadUpdate) -> Load:
    try:
        original = _get_load(db, organization_id, load_id)
        original_customer, original_truck = original.customer_id, original.truck_id
        updates = changes.model_dump(exclude_unset=True)
        customer = updates.get("customer_id") if updates.get("customer_id") != original_customer else None
        truck = updates.get("truck_id") if updates.get("truck_id") != original_truck else None
        _assignment(db, organization_id, customer, truck)
        record = _get_load(db, organization_id, load_id, lock=True)
        if (record.customer_id, record.truck_id) != (original_customer, original_truck):
            raise HTTPException(status_code=409, detail="Load assignment changed; retry")
        if record.status in {"delivered", "cancelled"} and {"customer_id", "truck_id"} & updates.keys():
            raise HTTPException(status_code=409, detail="Historical assignment cannot be changed")
        if record.status == "delivered" and {"freight_rate", "additional_charges", "actual_delivery_at"} & updates.keys():
            raise HTTPException(status_code=409, detail="Delivered load revenue or delivery time cannot be changed")
        if record.status == "in_transit" and "truck_id" in updates and updates["truck_id"] != record.truck_id:
            raise HTTPException(status_code=409, detail="Active truck assignment cannot be changed")
        if "truck_id" in updates and updates["truck_id"] != record.truck_id:
            explicit_truck = Expense.truck_id.is_not(None)
            mismatch = Expense.truck_id != updates["truck_id"] if updates["truck_id"] is not None else explicit_truck
            conflicting = db.scalar(select(Expense.id).where(
                Expense.organization_id == organization_id,
                Expense.load_id == load_id, explicit_truck, mismatch,
            ).limit(1))
            if conflicting is not None:
                raise HTTPException(status_code=409, detail="Load assignment conflicts with an expense")
        merged = {field: getattr(record, field) for field in LoadData.model_fields}
        merged.update(updates)
        try:
            validated = LoadData.model_validate(merged)
        except ValidationError:
            raise HTTPException(status_code=422, detail="Invalid load update") from None
        for field in updates:
            setattr(record, field, getattr(validated, field))
        _commit_load(db)
        db.refresh(record)
        return record
    except HTTPException:
        db.rollback()
        raise


@database_operation
def update_load_status(db: Session, organization_id: UUID, load_id: UUID, changes: LoadStatusUpdate) -> Load:
    try:
        original = _get_load(db, organization_id, load_id)
        truck_id = original.truck_id
        truck = None
        if truck_id is not None:
            truck = _get_truck(db, organization_id, truck_id, for_update=True)
        record = _get_load(db, organization_id, load_id, lock=True)
        if record.truck_id != truck_id:
            raise HTTPException(status_code=409, detail="Load assignment changed; retry")
        if changes.status == record.status:
            if changes.actual_delivery_at is not None and changes.actual_delivery_at != record.actual_delivery_at:
                raise HTTPException(status_code=409, detail="Cannot change delivery time with repeated status")
            db.rollback()
            return _get_load(db, organization_id, load_id)
        if changes.status not in _TRANSITIONS.get(record.status, set()):
            raise HTTPException(status_code=409, detail="Invalid load status transition")
        if changes.status != "delivered" and changes.actual_delivery_at is not None:
            raise HTTPException(status_code=422, detail="Delivery time is only accepted on delivery")
        if changes.status == "in_transit" and truck_id is None:
            raise HTTPException(status_code=409, detail="Truck required for dispatch")
        if changes.status == "in_transit" and truck is not None and truck.status != "available":
            raise HTTPException(status_code=409, detail="Truck is unavailable")
        if changes.status == "delivered":
            if truck_id is None:
                raise HTTPException(status_code=409, detail="Truck required for delivery")
        if record.status == "in_transit" and changes.status in {"delivered", "cancelled"}:
            other_active = db.scalar(
                select(Load.id).where(
                    Load.organization_id == organization_id,
                    Load.truck_id == truck_id,
                    Load.status == "in_transit",
                    Load.id != record.id,
                ).limit(1)
            )
            if other_active is None and truck is not None:
                truck.status = "available"
        if changes.status == "in_transit" and truck is not None:
            truck.status = "dispatched"
        if changes.status == "delivered":
            record.actual_delivery_at = changes.actual_delivery_at or datetime.now(timezone.utc)
        record.status = changes.status
        _commit_load(db)
        db.refresh(record)
        return record
    except HTTPException:
        db.rollback()
        raise
