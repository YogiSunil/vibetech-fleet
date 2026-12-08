from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class OperationalMetrics(BaseModel):
    total_active_trucks: int
    available_trucks: int
    dispatched_trucks: int
    maintenance_trucks: int
    inactive_trucks: int
    booked_loads: int
    in_transit_loads: int
    delivered_loads: int
    cancelled_loads: int
    completed_loads_in_period: int


class FinancialMetrics(BaseModel):
    earned_revenue: Decimal
    invoiced_revenue: Decimal
    cash_collected: Decimal
    operating_expenses: Decimal
    financing_principal: Decimal
    financing_interest: Decimal
    capital_expenditure: Decimal
    other_cash_outflow: Decimal
    total_recorded_cash_outflows: Decimal
    recorded_operating_surplus: Decimal
    recorded_cash_movement: Decimal
    current_outstanding_receivables: Decimal
    current_overdue_receivables: Decimal
    current_overdue_invoice_count: int


class OperationalSummary(BaseModel):
    start_date: date
    end_date: date
    truck_id: UUID | None
    operational: OperationalMetrics


class FinancialSummary(OperationalSummary):
    currency: str
    financial: FinancialMetrics


class TruckPerformance(BaseModel):
    truck_id: UUID
    unit_number: str
    status: str
    delivered_load_count: int
    complete_mileage_count: int
    incomplete_mileage_count: int
    known_complete_miles: Decimal
    earned_revenue: Decimal
    operating_expenses: Decimal
    recorded_direct_contribution: Decimal
    revenue_per_mile: Decimal | None
    operating_cost_per_mile: Decimal | None


class TruckPerformanceResponse(BaseModel):
    start_date: date
    end_date: date
    currency: str
    items: list[TruckPerformance]
    total: int
    limit: int
    offset: int
    unallocated_operating_expenses: Decimal


class ActivityBucket(BaseModel):
    date: date
    earned_revenue: Decimal
    invoiced_revenue: Decimal
    cash_collected: Decimal
    operating_expenses: Decimal
    total_recorded_cash_outflows: Decimal


class ActivitySeries(BaseModel):
    start_date: date
    end_date: date
    currency: str
    grouping: str
    buckets: list[ActivityBucket]


class ReceivablesSnapshot(BaseModel):
    business_date: date
    currency: str
    truck_id: UUID | None
    total_invoiced: Decimal
    total_applied_payments: Decimal
    outstanding_receivables: Decimal
    overdue_receivables: Decimal
    not_overdue_receivables: Decimal
    unpaid_invoice_count: int
    partially_paid_invoice_count: int
    paid_invoice_count: int
    overdue_invoice_count: int
    disputed_outstanding_balance: Decimal
