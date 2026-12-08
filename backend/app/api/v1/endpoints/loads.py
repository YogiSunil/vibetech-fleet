from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status

from app.api.dependencies import CurrentAuth, DatabaseSession
from app.schemas.load import (
    LoadCreate, LoadListResponse, LoadResponse, LoadStatus, LoadStatusUpdate,
    LoadUpdate,
)
from app.services.load_service import (
    create_load, get_load, list_loads, update_load, update_load_status,
)


router = APIRouter(prefix="/loads", tags=["Loads"])


@router.get("", response_model=LoadListResponse)
def get_loads(
    auth: CurrentAuth,
    db: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    search: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    load_status: Annotated[LoadStatus | None, Query(alias="status")] = None,
    customer_id: UUID | None = None,
    truck_id: UUID | None = None,
    pickup_from: date | None = None,
    pickup_to: date | None = None,
    delivered_from: date | None = None,
    delivered_to: date | None = None,
) -> LoadListResponse:
    if (
        pickup_from and pickup_to and pickup_from > pickup_to
    ) or (
        delivered_from and delivered_to and delivered_from > delivered_to
    ):
        raise HTTPException(status_code=422, detail="Invalid date range")
    loads, total = list_loads(
        db, auth.organization.id, limit=limit, offset=offset, search=search,
        load_status=load_status, customer_id=customer_id, truck_id=truck_id,
        pickup_from=pickup_from, pickup_to=pickup_to,
        delivered_from=delivered_from, delivered_to=delivered_to,
    )
    return LoadListResponse(
        items=[LoadResponse.model_validate(load) for load in loads],
        total=total, limit=limit, offset=offset,
    )


@router.post("", response_model=LoadResponse, status_code=status.HTTP_201_CREATED)
def post_load(data: LoadCreate, auth: CurrentAuth, db: DatabaseSession) -> LoadResponse:
    return LoadResponse.model_validate(create_load(db, auth.organization.id, data))


@router.get("/{load_id}", response_model=LoadResponse)
def get_load_detail(
    load_id: UUID, auth: CurrentAuth, db: DatabaseSession,
) -> LoadResponse:
    return LoadResponse.model_validate(get_load(db, auth.organization.id, load_id))


@router.patch("/{load_id}", response_model=LoadResponse)
def patch_load(
    load_id: UUID, changes: LoadUpdate, auth: CurrentAuth, db: DatabaseSession,
) -> LoadResponse:
    return LoadResponse.model_validate(update_load(db, auth.organization.id, load_id, changes))


@router.patch("/{load_id}/status", response_model=LoadResponse)
def patch_load_status(
    load_id: UUID, changes: LoadStatusUpdate, auth: CurrentAuth,
    db: DatabaseSession,
) -> LoadResponse:
    return LoadResponse.model_validate(
        update_load_status(db, auth.organization.id, load_id, changes)
    )
