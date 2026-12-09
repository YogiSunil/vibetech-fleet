from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.api.dependencies import AdminAuth, CurrentAuth, DatabaseSession
from app.schemas.expense import ExpenseCategory, ExpenseCreate, ExpenseCreateRequest, ExpenseListResponse, ExpenseResponse, ExpenseUpdate, FinancialClassification
from app.services.expense_service import create_expense, get_expense, list_expenses, update_expense


router = APIRouter(prefix="/expenses", tags=["Expenses"])


@router.get("", response_model=ExpenseListResponse)
def get_expenses(
    auth: CurrentAuth, db: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    search: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    category: ExpenseCategory | None = None,
    financial_classification: FinancialClassification | None = None,
    truck_id: UUID | None = None, load_id: UUID | None = None,
    expense_from: date | None = None, expense_to: date | None = None,
    recorded_by: UUID | None = None,
) -> ExpenseListResponse:
    if expense_from and expense_to and expense_from > expense_to:
        raise HTTPException(status_code=422, detail="Invalid date range")
    items, total = list_expenses(
        db, auth.organization.id, auth.user.id, auth.user.role == "admin",
        limit=limit, offset=offset, search=search, category=category,
        classification=financial_classification, truck_id=truck_id, load_id=load_id,
        date_from=expense_from, date_to=expense_to, recorded_by=recorded_by,
    )
    return ExpenseListResponse(items=items, total=total, limit=limit, offset=offset)


@router.post("", response_model=ExpenseResponse, status_code=status.HTTP_201_CREATED)
def post_expense(data: ExpenseCreateRequest, response: Response, auth: CurrentAuth, db: DatabaseSession) -> ExpenseResponse:
    payload = ExpenseCreate.model_validate(data.model_dump(exclude={"idempotency_key"}))
    result, created = create_expense(db, auth.organization, auth.user.id, payload, data.idempotency_key)
    if not created:
        response.status_code = status.HTTP_200_OK
    return result


@router.get("/{expense_id}", response_model=ExpenseResponse)
def get_expense_detail(expense_id: UUID, auth: CurrentAuth, db: DatabaseSession) -> ExpenseResponse:
    return get_expense(db, auth.organization.id, auth.user.id, auth.user.role == "admin", expense_id)


@router.patch("/{expense_id}", response_model=ExpenseResponse)
def patch_expense(expense_id: UUID, data: ExpenseUpdate, auth: AdminAuth, db: DatabaseSession) -> ExpenseResponse:
    return update_expense(db, auth.organization, auth.user.id, expense_id, data)
