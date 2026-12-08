from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Cookie, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies import ACCESS_TOKEN_COOKIE, AuthContext, get_current_auth, require_admin
from app.schemas.dashboard import (
    ActivitySeries, FinancialSummary, OperationalSummary, ReceivablesSnapshot, TruckPerformanceResponse,
)
from app.services.dashboard_service import activity_series, dashboard_snapshot, receivables, summary, truck_performance


router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


def get_dashboard_db():
    with dashboard_snapshot() as db:
        yield db


DashboardDb = Annotated[Session, Depends(get_dashboard_db)]


def get_dashboard_auth(
    db: DashboardDb,
    access_token: Annotated[str | None, Cookie(alias=ACCESS_TOKEN_COOKIE)] = None,
) -> AuthContext:
    return get_current_auth(db, access_token)


DashboardAuth = Annotated[AuthContext, Depends(get_dashboard_auth)]


def get_dashboard_admin(auth: DashboardAuth) -> AuthContext:
    return require_admin(auth)


DashboardAdmin = Annotated[AuthContext, Depends(get_dashboard_admin)]


@router.get("/summary", response_model=FinancialSummary | OperationalSummary)
def get_summary(auth: DashboardAuth, db: DashboardDb, start_date: date | None = None, end_date: date | None = None,
                truck_id: UUID | None = None):
    return summary(db, auth.organization, auth.user.role, start_date, end_date, truck_id)


@router.get("/trucks", response_model=TruckPerformanceResponse)
def get_trucks(auth: DashboardAdmin, db: DashboardDb, start_date: date | None = None, end_date: date | None = None,
               truck_id: UUID | None = None, limit: Annotated[int, Query(ge=1, le=100)] = 20,
               offset: Annotated[int, Query(ge=0)] = 0):
    return truck_performance(db, auth.organization, start_date, end_date, truck_id, limit, offset)


@router.get("/revenue-expenses", response_model=ActivitySeries)
def get_revenue_expenses(auth: DashboardAdmin, db: DashboardDb, start_date: date | None = None, end_date: date | None = None,
                         truck_id: UUID | None = None):
    return activity_series(db, auth.organization, start_date, end_date, truck_id)


@router.get("/receivables", response_model=ReceivablesSnapshot)
def get_receivables(auth: DashboardAdmin, db: DashboardDb, truck_id: UUID | None = None):
    return receivables(db, auth.organization, truck_id)
