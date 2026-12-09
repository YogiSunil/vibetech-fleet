from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.api.dependencies import AdminAuth, CurrentAuth, DatabaseSession
from app.schemas.invoice import InvoiceCreate, InvoiceListResponse, InvoiceResponse, InvoiceUpdate
from app.services.invoice_pdf_service import InvoicePdfContentTooLarge, invoice_pdf_filename, render_invoice_pdf
from app.services.invoice_service import create_invoice, get_invoice, get_invoice_pdf_data, list_invoices, update_invoice, void_invoice


router = APIRouter(prefix="/invoices", tags=["Invoices"])


@router.get("", response_model=InvoiceListResponse)
def get_invoices(
    auth: CurrentAuth, db: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    search: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    payment_status: Literal["unpaid", "partially_paid", "paid"] | None = None,
    overdue: bool | None = None, disputed: bool | None = None, void: bool | None = None,
    customer_id: UUID | None = None, load_id: UUID | None = None,
    issue_from: date | None = None, issue_to: date | None = None,
    due_from: date | None = None, due_to: date | None = None,
) -> InvoiceListResponse:
    if (issue_from and issue_to and issue_from > issue_to) or (due_from and due_to and due_from > due_to):
        raise HTTPException(status_code=422, detail="Invalid date range")
    items, total = list_invoices(
        db, auth.organization, limit=limit, offset=offset, search=search, payment_status=payment_status,
        overdue=overdue, disputed=disputed, void=void, customer_id=customer_id, load_id=load_id,
        issue_from=issue_from, issue_to=issue_to, due_from=due_from, due_to=due_to,
    )
    return InvoiceListResponse(items=items, total=total, limit=limit, offset=offset)


@router.post("", response_model=InvoiceResponse, status_code=status.HTTP_201_CREATED)
def post_invoice(data: InvoiceCreate, auth: CurrentAuth, db: DatabaseSession) -> InvoiceResponse:
    return create_invoice(db, auth.organization, data)


@router.get("/{invoice_id}", response_model=InvoiceResponse)
def get_invoice_detail(invoice_id: UUID, auth: CurrentAuth, db: DatabaseSession) -> InvoiceResponse:
    return get_invoice(db, auth.organization, invoice_id)


@router.get("/{invoice_id}/pdf", response_class=Response)
def get_invoice_pdf(
    invoice_id: UUID,
    auth: CurrentAuth,
    db: DatabaseSession,
    disposition: Literal["inline", "attachment"] = "inline",
) -> Response:
    invoice, snapshot = get_invoice_pdf_data(db, auth.organization, invoice_id)
    try:
        content = render_invoice_pdf(invoice, snapshot)
    except InvoicePdfContentTooLarge:
        raise HTTPException(status_code=422, detail="Invoice text is too large to render") from None
    filename = invoice_pdf_filename(invoice.invoice_number)
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="{filename}"',
            "Cache-Control": "private, no-store, max-age=0",
            "Pragma": "no-cache",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "SAMEORIGIN",
            "Referrer-Policy": "no-referrer",
        },
    )


@router.patch("/{invoice_id}", response_model=InvoiceResponse)
def patch_invoice(invoice_id: UUID, data: InvoiceUpdate, auth: AdminAuth, db: DatabaseSession) -> InvoiceResponse:
    return update_invoice(db, auth.organization, invoice_id, data)


@router.post("/{invoice_id}/void", response_model=InvoiceResponse)
def post_void_invoice(invoice_id: UUID, auth: AdminAuth, db: DatabaseSession) -> InvoiceResponse:
    return void_invoice(db, auth.organization, invoice_id)
