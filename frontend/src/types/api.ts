export interface AuthSession {
  user: { id: string; organization_id: string; first_name: string; last_name: string; email: string; role: string; is_active: boolean }
  organization: { id: string; name: string; timezone: string; currency: string }
}

export interface OperationalMetrics {
  total_active_trucks: number; available_trucks: number; dispatched_trucks: number
  maintenance_trucks: number; inactive_trucks: number; booked_loads: number
  in_transit_loads: number; delivered_loads: number; cancelled_loads: number
  completed_loads_in_period: number
}

export interface FinancialMetrics {
  earned_revenue: string; invoiced_revenue: string; cash_collected: string
  operating_expenses: string; financing_principal: string; financing_interest: string
  capital_expenditure: string; other_cash_outflow: string; total_recorded_cash_outflows: string
  recorded_operating_surplus: string; recorded_cash_movement: string
  current_outstanding_receivables: string; current_overdue_receivables: string
  current_overdue_invoice_count: number
}

export interface Summary {
  start_date: string; end_date: string; truck_id: string | null; operational: OperationalMetrics
  financial?: FinancialMetrics; currency?: string
}

export interface TruckList {
  items: { id: string; unit_number: string; status: string }[]
  total: number
}

export interface TruckPerformance {
  truck_id: string; unit_number: string; status: string; delivered_load_count: number
  complete_mileage_count: number; incomplete_mileage_count: number; known_complete_miles: string
  earned_revenue: string; operating_expenses: string; recorded_direct_contribution: string
  revenue_per_mile: string | null; operating_cost_per_mile: string | null
}

export interface TruckPerformanceResponse {
  items: TruckPerformance[]; total: number; limit: number; offset: number
  unallocated_operating_expenses: string; currency: string
}

export interface ActivitySeries {
  grouping: string
  buckets: { date: string; earned_revenue: string; invoiced_revenue: string; cash_collected: string
    operating_expenses: string; total_recorded_cash_outflows: string }[]
}

export interface Receivables {
  business_date: string; total_invoiced: string; total_applied_payments: string
  outstanding_receivables: string; overdue_receivables: string; not_overdue_receivables: string
  unpaid_invoice_count: number; partially_paid_invoice_count: number; paid_invoice_count: number
  overdue_invoice_count: number; disputed_outstanding_balance: string
}
