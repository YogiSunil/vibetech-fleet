import logging
from functools import wraps
from uuid import UUID

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy import CheckConstraint, func, or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import Truck
from app.schemas.truck import (
    TruckCreate,
    TruckOperatingProfileResponse,
    TruckUpdate,
)


_DUPLICATE_UNIT_CONSTRAINT = "uq_trucks_organization_unit_number"
_TRUCK_CHECK_CONSTRAINTS = {
    constraint.name
    for constraint in Truck.__table__.constraints
    if isinstance(constraint, CheckConstraint)
}
logger = logging.getLogger(__name__)


def _database_operation(function):
    @wraps(function)
    def wrapped(db: Session, *args, **kwargs):
        try:
            return function(db, *args, **kwargs)
        except SQLAlchemyError as exc:
            db.rollback()
            logger.error("Fleet database operation failed (%s)", type(exc).__name__)
            raise HTTPException(
                status_code=500, detail="Fleet database operation failed"
            ) from None

    return wrapped


def _commit_or_conflict(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        diagnostic = getattr(exc.orig, "diag", None)
        constraint = getattr(diagnostic, "constraint_name", None)
        table = getattr(diagnostic, "table_name", None)
        if table == "trucks" and constraint == _DUPLICATE_UNIT_CONSTRAINT:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A truck with this unit number already exists",
            ) from None
        if table == "trucks" and constraint in _TRUCK_CHECK_CONSTRAINTS:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Truck violates a profile validation rule",
            ) from None
        logger.error("Unexpected Fleet integrity error (%s)", type(exc.orig).__name__)
        raise HTTPException(
            status_code=500, detail="Fleet database operation failed"
        ) from None


@_database_operation
def create_truck(
    db: Session,
    organization_id: UUID,
    truck_data: TruckCreate,
) -> Truck:
    truck = Truck(
        organization_id=organization_id,
        **truck_data.model_dump(),
    )
    db.add(truck)
    _commit_or_conflict(db)
    db.refresh(truck)
    return truck


def _get_truck(
    db: Session,
    organization_id: UUID,
    truck_id: UUID,
    *,
    for_update: bool = False,
) -> Truck:
    query = select(Truck).where(
        Truck.id == truck_id,
        Truck.organization_id == organization_id,
    )
    if for_update:
        query = query.with_for_update().execution_options(populate_existing=True)
    truck = db.scalar(query)
    if truck is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Truck not found",
        )
    return truck


@_database_operation
def get_truck(db: Session, organization_id: UUID, truck_id: UUID) -> Truck:
    return _get_truck(db, organization_id, truck_id)


@_database_operation
def list_trucks(
    db: Session,
    organization_id: UUID,
    *,
    limit: int,
    offset: int,
    search: str | None,
    truck_status: str | None,
    equipment_type: str | None,
) -> tuple[list[Truck], int]:
    filters = [Truck.organization_id == organization_id]

    if search:
        escaped = (
            search.strip()
            .replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        term = f"%{escaped}%"
        filters.append(
            or_(
                Truck.unit_number.ilike(term, escape="\\"),
                Truck.make.ilike(term, escape="\\"),
                Truck.model.ilike(term, escape="\\"),
                Truck.vin.ilike(term, escape="\\"),
                Truck.license_plate.ilike(term, escape="\\"),
            )
        )

    if truck_status:
        filters.append(Truck.status == truck_status)
    if equipment_type:
        filters.append(Truck.equipment_type == equipment_type)

    total = db.scalar(
        select(func.count()).select_from(Truck).where(*filters)
    )
    trucks = list(
        db.scalars(
            select(Truck)
            .where(*filters)
            .order_by(Truck.unit_number.asc(), Truck.id.asc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return trucks, int(total or 0)


@_database_operation
def update_truck(
    db: Session,
    organization_id: UUID,
    truck_id: UUID,
    changes: TruckUpdate,
) -> Truck:
    truck = _get_truck(db, organization_id, truck_id, for_update=True)
    updates = changes.model_dump(exclude_unset=True)

    # Validate the full resulting record so cross-field rules remain true
    # when only one side of a relationship is included in a PATCH request.
    merged = {
        field: getattr(truck, field)
        for field in TruckCreate.model_fields
    }
    merged.update(updates)
    try:
        validated = TruckCreate.model_validate(merged)
    except ValidationError:
        db.rollback()
        raise HTTPException(
            status_code=422,
            detail="Truck update violates profile validation rules",
        ) from None

    for field in updates:
        setattr(truck, field, getattr(validated, field))

    _commit_or_conflict(db)
    db.refresh(truck)
    return truck


@_database_operation
def update_truck_status(
    db: Session,
    organization_id: UUID,
    truck_id: UUID,
    truck_status: str,
) -> Truck:
    truck = _get_truck(db, organization_id, truck_id, for_update=True)
    truck.status = truck_status
    _commit_or_conflict(db)
    db.refresh(truck)
    return truck


def get_operating_profile(
    db: Session,
    organization_id: UUID,
    truck_id: UUID,
) -> TruckOperatingProfileResponse:
    truck = get_truck(db, organization_id, truck_id)
    return TruckOperatingProfileResponse.model_validate(truck)
