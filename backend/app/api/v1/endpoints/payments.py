from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.api.dependencies import AdminAuth, CurrentAuth, DatabaseSession
from app.schemas.payment import PaymentCreate, PaymentListResponse, PaymentResponse
from app.services.payment_service import list_payments, record_payment


router = APIRouter(prefix="/invoices/{invoice_id}/payments", tags=["Payments"])


@router.get("", response_model=PaymentListResponse)
def get_payments(
    invoice_id: UUID, auth: CurrentAuth, db: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaymentListResponse:
    rows, total = list_payments(db, auth.organization.id, invoice_id, limit=limit, offset=offset)
    return PaymentListResponse(items=[PaymentResponse.model_validate(row) for row in rows], total=total, limit=limit, offset=offset)


@router.post("", response_model=PaymentResponse, status_code=status.HTTP_201_CREATED)
def post_payment(invoice_id: UUID, data: PaymentCreate, response: Response, auth: AdminAuth, db: DatabaseSession) -> PaymentResponse:
    payment, created = record_payment(db, auth.organization, auth.user.id, invoice_id, data)
    if not created:
        response.status_code = status.HTTP_200_OK
    return PaymentResponse.model_validate(payment)
