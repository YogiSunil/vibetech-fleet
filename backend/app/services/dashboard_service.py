import logging
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterator
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException
from sqlalchemy import Date, and_, case, cast, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import engine
from app.models import Expense, Invoice, Load, Organization, Payment, Truck
from app.schemas.dashboard import (
    ActivityBucket, ActivitySeries, FinancialMetrics, FinancialSummary,
    OperationalMetrics, OperationalSummary, ReceivablesSnapshot,
    TruckPerformance, TruckPerformanceResponse,
)
from app.schemas.financial import business_date


logger = logging.getLogger(__name__)
ZERO = Decimal("0")
@contextmanager
def dashboard_snapshot() -> Iterator[Session]:
    try:
        with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection:
            with connection.begin():
                connection.execute(text("SET TRANSACTION READ ONLY"))
                with Session(bind=connection) as db:
                    yield db
    except SQLAlchemyError as exc:
        logger.error("Dashboard database operation failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Database operation failed") from None


def _zone(organization: Organization):
    try:
        return ZoneInfo(organization.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        logger.warning("Invalid organization timezone; using UTC")
        return timezone.utc


def date_range(organization: Organization, start: date | None, end: date | None) -> tuple[date, date, datetime, datetime]:
    today = business_date(organization)
    end = end or today
    start = start or today.replace(day=1)
    if start < date(1900, 1, 1) or end > date(9998, 12, 31) or start > end or (end - start).days > 365:
        raise HTTPException(status_code=422, detail="Invalid reporting date range; maximum is 366 days")
    zone = _zone(organization)
    lower = datetime.combine(start, time.min, tzinfo=zone).astimezone(timezone.utc)
    upper = datetime.combine(end + timedelta(days=1), time.min, tzinfo=zone).astimezone(timezone.utc)
    return start, end, lower, upper


def _verify_truck(db: Session, organization_id: UUID, truck_id: UUID | None) -> None:
    if truck_id is not None and db.scalar(select(Truck.id).where(
        Truck.organization_id == organization_id, Truck.id == truck_id,
    )) is None:
        raise HTTPException(status_code=404, detail="Truck not found")


def _sum(column):
    return func.coalesce(func.sum(column), 0)


def _expense_query(org_id, start, end, truck_id):
    query = select(Expense.financial_classification, _sum(Expense.amount)).outerjoin(
        Load, and_(Load.id == Expense.load_id, Load.organization_id == Expense.organization_id)
    ).where(
        Expense.organization_id == org_id, Expense.expense_date >= start, Expense.expense_date <= end,
    )
    if truck_id is not None:
        query = query.where(func.coalesce(Expense.truck_id, Load.truck_id) == truck_id)
    return query.group_by(Expense.financial_classification)


def _activity(db, org_id, start, end, lower, upper, truck_id):
    loads = select(_sum(Load.freight_rate + Load.additional_charges)).where(
        Load.organization_id == org_id, Load.status == "delivered",
        Load.actual_delivery_at >= lower, Load.actual_delivery_at < upper,
    )
    invoices = select(_sum(Invoice.amount)).join(
        Load, and_(Load.id == Invoice.load_id, Load.organization_id == Invoice.organization_id)
    ).where(Invoice.organization_id == org_id, Invoice.is_void.is_(False),
            Invoice.issue_date >= start, Invoice.issue_date <= end)
    payments = select(_sum(Payment.amount)).join(
        Invoice, and_(Invoice.id == Payment.invoice_id, Invoice.organization_id == Payment.organization_id)
    ).join(Load, and_(Load.id == Invoice.load_id, Load.organization_id == Invoice.organization_id)).where(
        Payment.organization_id == org_id, Invoice.is_void.is_(False),
        Payment.payment_date >= start, Payment.payment_date <= end,
    )
    if truck_id is not None:
        loads = loads.where(Load.truck_id == truck_id)
        invoices = invoices.where(Load.truck_id == truck_id)
        payments = payments.where(Load.truck_id == truck_id)
    expenses = dict(db.execute(_expense_query(org_id, start, end, truck_id)).all())
    return (
        db.scalar(loads), db.scalar(invoices), db.scalar(payments),
        {name: expenses.get(name, ZERO) for name in (
            "operating", "financing_principal", "financing_interest", "capital_expenditure", "other_cash_outflow"
        )},
    )


def _receivables(db: Session, organization: Organization, truck_id: UUID | None) -> ReceivablesSnapshot:
    org_id = organization.id
    today = business_date(organization)
    paid = select(
        Payment.invoice_id.label("invoice_id"), _sum(Payment.amount).label("paid")
    ).where(Payment.organization_id == org_id).group_by(Payment.invoice_id).subquery()
    balance = Invoice.amount - func.coalesce(paid.c.paid, 0)
    overdue = and_(balance > 0, Invoice.due_date < today)
    query = select(
        _sum(Invoice.amount), _sum(func.coalesce(paid.c.paid, 0)), _sum(balance),
        _sum(case((overdue, balance), else_=0)),
        _sum(case((and_(balance > 0, Invoice.due_date >= today), balance), else_=0)),
        func.count().filter(func.coalesce(paid.c.paid, 0) == 0),
        func.count().filter(and_(paid.c.paid > 0, balance > 0)),
        func.count().filter(balance == 0), func.count().filter(overdue),
        _sum(case((Invoice.is_disputed.is_(True), balance), else_=0)),
    ).outerjoin(paid, paid.c.invoice_id == Invoice.id).join(
        Load, and_(Load.id == Invoice.load_id, Load.organization_id == Invoice.organization_id)
    ).where(Invoice.organization_id == org_id, Invoice.is_void.is_(False))
    if truck_id is not None:
        query = query.where(Load.truck_id == truck_id)
    row = db.execute(query).one()
    return ReceivablesSnapshot(
        business_date=today, currency=organization.currency, truck_id=truck_id,
        total_invoiced=row[0], total_applied_payments=row[1], outstanding_receivables=row[2],
        overdue_receivables=row[3], not_overdue_receivables=row[4], unpaid_invoice_count=row[5],
        partially_paid_invoice_count=row[6], paid_invoice_count=row[7], overdue_invoice_count=row[8],
        disputed_outstanding_balance=row[9],
    )


def receivables(db: Session, organization: Organization, truck_id: UUID | None) -> ReceivablesSnapshot:
    _verify_truck(db, organization.id, truck_id)
    return _receivables(db, organization, truck_id)


def summary(db: Session, organization: Organization, role: str, start: date | None, end: date | None,
            truck_id: UUID | None) -> FinancialSummary | OperationalSummary:
    start, end, lower, upper = date_range(organization, start, end)
    org_id = organization.id
    _verify_truck(db, org_id, truck_id)
    truck_query = select(Truck.status, func.count()).where(Truck.organization_id == org_id)
    load_query = select(Load.status, func.count()).where(Load.organization_id == org_id)
    completed_query = select(func.count()).select_from(Load).where(
        Load.organization_id == org_id, Load.status == "delivered",
        Load.actual_delivery_at >= lower, Load.actual_delivery_at < upper,
    )
    if truck_id is not None:
        truck_query = truck_query.where(Truck.id == truck_id)
        load_query = load_query.where(Load.truck_id == truck_id)
        completed_query = completed_query.where(Load.truck_id == truck_id)
    trucks = dict(db.execute(truck_query.group_by(Truck.status)).all())
    loads = dict(db.execute(load_query.group_by(Load.status)).all())
    operational = OperationalMetrics(
        total_active_trucks=sum(trucks.get(s, 0) for s in ("available", "dispatched", "maintenance")),
        available_trucks=trucks.get("available", 0), dispatched_trucks=trucks.get("dispatched", 0),
        maintenance_trucks=trucks.get("maintenance", 0), inactive_trucks=trucks.get("inactive", 0),
        booked_loads=loads.get("booked", 0), in_transit_loads=loads.get("in_transit", 0),
        delivered_loads=loads.get("delivered", 0), cancelled_loads=loads.get("cancelled", 0),
        completed_loads_in_period=db.scalar(completed_query),
    )
    common = dict(start_date=start, end_date=end, truck_id=truck_id, operational=operational)
    if role != "admin":
        return OperationalSummary(**common)
    earned, invoiced, cash, expenses = _activity(db, org_id, start, end, lower, upper, truck_id)
    balances = _receivables(db, organization, truck_id)
    outflows = sum(expenses.values(), ZERO)
    financial = FinancialMetrics(
        earned_revenue=earned, invoiced_revenue=invoiced, cash_collected=cash,
        operating_expenses=expenses["operating"], financing_principal=expenses["financing_principal"],
        financing_interest=expenses["financing_interest"], capital_expenditure=expenses["capital_expenditure"],
        other_cash_outflow=expenses["other_cash_outflow"], total_recorded_cash_outflows=outflows,
        recorded_operating_surplus=earned - expenses["operating"], recorded_cash_movement=cash - outflows,
        current_outstanding_receivables=balances.outstanding_receivables,
        current_overdue_receivables=balances.overdue_receivables,
        current_overdue_invoice_count=balances.overdue_invoice_count,
    )
    return FinancialSummary(**common, currency=organization.currency, financial=financial)


def truck_performance(db: Session, organization: Organization, start: date | None, end: date | None,
                      truck_id: UUID | None, limit: int, offset: int) -> TruckPerformanceResponse:
    start, end, lower, upper = date_range(organization, start, end)
    org_id = organization.id
    _verify_truck(db, org_id, truck_id)
    complete = and_(Load.loaded_miles.is_not(None), Load.deadhead_miles.is_not(None),
                    Load.repositioning_miles.is_not(None))
    loads = select(
        Load.truck_id.label("truck_id"),
        func.count().label("delivered"),
        func.count().filter(complete).label("complete"),
        _sum(Load.freight_rate + Load.additional_charges).label("revenue"),
        _sum(case((complete, Load.loaded_miles + Load.deadhead_miles + Load.repositioning_miles),
                  else_=0)).label("miles"),
    ).where(
        Load.organization_id == org_id, Load.status == "delivered",
        Load.actual_delivery_at >= lower, Load.actual_delivery_at < upper,
    ).group_by(Load.truck_id).subquery()
    effective = func.coalesce(Expense.truck_id, Load.truck_id)
    expenses = select(effective.label("truck_id"), _sum(Expense.amount).label("amount")).outerjoin(
        Load, and_(Load.id == Expense.load_id, Load.organization_id == Expense.organization_id)
    ).where(
        Expense.organization_id == org_id, Expense.expense_date >= start, Expense.expense_date <= end,
        Expense.financial_classification == "operating",
    ).group_by(effective).subquery()
    query = select(Truck, loads.c.delivered, loads.c.complete, loads.c.revenue, loads.c.miles,
                   expenses.c.amount).outerjoin(loads, loads.c.truck_id == Truck.id).outerjoin(
        expenses, expenses.c.truck_id == Truck.id
    ).where(Truck.organization_id == org_id)
    total_query = select(func.count()).select_from(Truck).where(Truck.organization_id == org_id)
    if truck_id is not None:
        query = query.where(Truck.id == truck_id)
        total_query = total_query.where(Truck.id == truck_id)
    rows = db.execute(query.order_by(Truck.unit_number, Truck.id).limit(limit).offset(offset)).all()
    items = []
    for truck, delivered, completed, revenue, miles, expense in rows:
        delivered, completed = delivered or 0, completed or 0
        revenue, miles, expense = revenue or ZERO, miles or ZERO, expense or ZERO
        use_miles = delivered == completed and miles > 0
        items.append(TruckPerformance(
            truck_id=truck.id, unit_number=truck.unit_number, status=truck.status,
            delivered_load_count=delivered, complete_mileage_count=completed,
            incomplete_mileage_count=delivered - completed, known_complete_miles=miles,
            earned_revenue=revenue, operating_expenses=expense, recorded_direct_contribution=revenue - expense,
            revenue_per_mile=(revenue / miles).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP) if use_miles else None,
            operating_cost_per_mile=(expense / miles).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP) if use_miles else None,
        ))
    unallocated = db.scalar(select(expenses.c.amount).where(expenses.c.truck_id.is_(None))) or ZERO
    return TruckPerformanceResponse(
        start_date=start, end_date=end, currency=organization.currency, items=items,
        total=db.scalar(total_query), limit=limit, offset=offset, unallocated_operating_expenses=unallocated,
    )


def _bucket(column, grouping):
    return cast(func.date_trunc(grouping, column), Date)


def activity_series(db: Session, organization: Organization, start: date | None, end: date | None,
                    truck_id: UUID | None) -> ActivitySeries:
    start, end, lower, upper = date_range(organization, start, end)
    grouping = "day" if (end - start).days <= 90 else "month"
    org_id = organization.id
    _verify_truck(db, org_id, truck_id)
    zone = _zone(organization)
    zone_name = zone.key if isinstance(zone, ZoneInfo) else "UTC"
    load_bucket = _bucket(func.timezone(zone_name, Load.actual_delivery_at), grouping)
    invoice_bucket = _bucket(Invoice.issue_date, grouping)
    payment_bucket = _bucket(Payment.payment_date, grouping)
    expense_bucket = _bucket(Expense.expense_date, grouping)
    load_query = select(load_bucket, _sum(Load.freight_rate + Load.additional_charges)).where(
        Load.organization_id == org_id, Load.status == "delivered",
        Load.actual_delivery_at >= lower, Load.actual_delivery_at < upper,
    ).group_by(load_bucket)
    invoice_query = select(invoice_bucket, _sum(Invoice.amount)).join(
        Load, and_(Load.id == Invoice.load_id, Load.organization_id == Invoice.organization_id)
    ).where(Invoice.organization_id == org_id, Invoice.is_void.is_(False),
            Invoice.issue_date >= start, Invoice.issue_date <= end).group_by(invoice_bucket)
    payment_query = select(payment_bucket, _sum(Payment.amount)).join(
        Invoice, and_(Invoice.id == Payment.invoice_id, Invoice.organization_id == Payment.organization_id)
    ).join(Load, and_(Load.id == Invoice.load_id, Load.organization_id == Invoice.organization_id)).where(
        Payment.organization_id == org_id, Invoice.is_void.is_(False),
        Payment.payment_date >= start, Payment.payment_date <= end,
    ).group_by(payment_bucket)
    expense_query = select(
        expense_bucket,
        _sum(case((Expense.financial_classification == "operating", Expense.amount), else_=0)),
        _sum(Expense.amount),
    ).outerjoin(Load, and_(Load.id == Expense.load_id, Load.organization_id == Expense.organization_id)).where(
        Expense.organization_id == org_id, Expense.expense_date >= start, Expense.expense_date <= end,
    ).group_by(expense_bucket)
    if truck_id is not None:
        load_query = load_query.where(Load.truck_id == truck_id)
        invoice_query = invoice_query.where(Load.truck_id == truck_id)
        payment_query = payment_query.where(Load.truck_id == truck_id)
        expense_query = expense_query.where(func.coalesce(Expense.truck_id, Load.truck_id) == truck_id)
    amounts = {}
    cursor = start if grouping == "day" else start.replace(day=1)
    while cursor <= end:
        amounts[cursor] = [ZERO, ZERO, ZERO, ZERO, ZERO]
        if grouping == "day":
            cursor += timedelta(days=1)
        elif cursor.month == 12:
            cursor = date(cursor.year + 1, 1, 1)
        else:
            cursor = date(cursor.year, cursor.month + 1, 1)
    for index, query in enumerate((load_query, invoice_query, payment_query)):
        for bucket, amount in db.execute(query):
            amounts[bucket][index] = amount
    for bucket, operating, total in db.execute(expense_query):
        amounts[bucket][3:5] = [operating, total]
    buckets = [ActivityBucket(date=day, earned_revenue=values[0], invoiced_revenue=values[1],
        cash_collected=values[2], operating_expenses=values[3], total_recorded_cash_outflows=values[4])
        for day, values in amounts.items()]
    return ActivitySeries(start_date=start, end_date=end, currency=organization.currency,
                          grouping=grouping, buckets=buckets)
