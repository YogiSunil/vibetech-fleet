from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.dependencies import AdminAuth, CurrentAuth, DatabaseSession
from app.schemas.truck import (
    EquipmentType,
    TruckCreate,
    TruckListResponse,
    TruckOperatingProfileResponse,
    TruckResponse,
    TruckStatus,
    TruckStatusUpdate,
    TruckUpdate,
)
from app.services.truck_service import (
    create_truck,
    get_operating_profile,
    get_truck,
    list_trucks,
    update_truck,
    update_truck_status,
)


router = APIRouter(prefix="/trucks", tags=["Fleet"])


@router.get("", response_model=TruckListResponse)
def get_trucks(
    auth: CurrentAuth,
    db: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    search: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    truck_status: Annotated[TruckStatus | None, Query(alias="status")] = None,
    equipment_type: EquipmentType | None = None,
) -> TruckListResponse:
    trucks, total = list_trucks(
        db,
        auth.organization.id,
        limit=limit,
        offset=offset,
        search=search,
        truck_status=truck_status,
        equipment_type=equipment_type,
    )
    return TruckListResponse(
        items=[TruckResponse.model_validate(truck) for truck in trucks],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "",
    response_model=TruckResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_truck(
    truck_data: TruckCreate,
    auth: AdminAuth,
    db: DatabaseSession,
) -> TruckResponse:
    truck = create_truck(db, auth.organization.id, truck_data)
    return TruckResponse.model_validate(truck)


@router.get("/{truck_id}", response_model=TruckResponse)
def get_truck_detail(
    truck_id: UUID,
    auth: CurrentAuth,
    db: DatabaseSession,
) -> TruckResponse:
    truck = get_truck(db, auth.organization.id, truck_id)
    return TruckResponse.model_validate(truck)


@router.patch("/{truck_id}", response_model=TruckResponse)
def patch_truck(
    truck_id: UUID,
    truck_changes: TruckUpdate,
    auth: AdminAuth,
    db: DatabaseSession,
) -> TruckResponse:
    truck = update_truck(
        db,
        auth.organization.id,
        truck_id,
        truck_changes,
    )
    return TruckResponse.model_validate(truck)


@router.patch("/{truck_id}/status", response_model=TruckResponse)
def patch_truck_status(
    truck_id: UUID,
    status_update: TruckStatusUpdate,
    auth: AdminAuth,
    db: DatabaseSession,
) -> TruckResponse:
    truck = update_truck_status(
        db,
        auth.organization.id,
        truck_id,
        status_update.status,
    )
    return TruckResponse.model_validate(truck)


@router.get(
    "/{truck_id}/operating-profile",
    response_model=TruckOperatingProfileResponse,
)
def get_truck_operating_profile(
    truck_id: UUID,
    auth: CurrentAuth,
    db: DatabaseSession,
) -> TruckOperatingProfileResponse:
    return get_operating_profile(
        db,
        auth.organization.id,
        truck_id,
    )
