from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.dependencies import CurrentAuth, DatabaseSession
from app.schemas.customer import (
    CustomerCreate,
    CustomerListResponse,
    CustomerResponse,
    CustomerType,
    CustomerUpdate,
)
from app.services.customer_service import (
    create_customer,
    get_customer,
    list_customers,
    update_customer,
)


router = APIRouter(prefix="/customers", tags=["Customers"])


@router.get("", response_model=CustomerListResponse)
def get_customers(
    auth: CurrentAuth,
    db: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    search: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    customer_type: CustomerType | None = None,
    is_active: bool | None = None,
) -> CustomerListResponse:
    customers, total = list_customers(
        db, auth.organization.id, limit=limit, offset=offset, search=search,
        customer_type=customer_type, is_active=is_active,
    )
    return CustomerListResponse(
        items=[CustomerResponse.model_validate(customer) for customer in customers],
        total=total, limit=limit, offset=offset,
    )


@router.post("", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
def post_customer(
    data: CustomerCreate, auth: CurrentAuth, db: DatabaseSession,
) -> CustomerResponse:
    return CustomerResponse.model_validate(create_customer(db, auth.organization.id, data))


@router.get("/{customer_id}", response_model=CustomerResponse)
def get_customer_detail(
    customer_id: UUID, auth: CurrentAuth, db: DatabaseSession,
) -> CustomerResponse:
    return CustomerResponse.model_validate(get_customer(db, auth.organization.id, customer_id))


@router.patch("/{customer_id}", response_model=CustomerResponse)
def patch_customer(
    customer_id: UUID, changes: CustomerUpdate, auth: CurrentAuth,
    db: DatabaseSession,
) -> CustomerResponse:
    return CustomerResponse.model_validate(
        update_customer(db, auth.organization.id, customer_id, changes)
    )
