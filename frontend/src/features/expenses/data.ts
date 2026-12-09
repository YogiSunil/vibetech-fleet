import { useQuery, type QueryClient } from '@tanstack/react-query'
import { allPages } from '@/features/invoices/data'
import type { Load, TruckOption } from '@/features/loads/data'

export const categories = [
  ['diesel', 'Diesel'], ['reefer_fuel', 'Reefer fuel'], ['def', 'DEF'],
  ['driver_compensation', 'Driver compensation'], ['insurance', 'Insurance'],
  ['equipment_financing', 'Equipment financing'], ['maintenance', 'Maintenance'], ['repairs', 'Repairs'],
  ['tires', 'Tires'], ['tolls', 'Tolls'], ['parking', 'Parking'], ['factoring', 'Factoring'],
  ['load_board', 'Load board'], ['registration', 'Registration'], ['office', 'Office expenses'], ['other', 'Other'],
] as const
export const classifications = [
  ['operating', 'Operating expense'], ['financing_principal', 'Financing principal'],
  ['financing_interest', 'Financing interest'], ['capital_expenditure', 'Capital expenditure'],
  ['other_cash_outflow', 'Other cash outflow'],
] as const
export type ExpenseCategory = typeof categories[number][0]
export type Classification = typeof classifications[number][0]
export interface Expense {
  id: string; truck_id: string | null; load_id: string | null; effective_truck_id: string | null
  recorded_by: string; category: ExpenseCategory; financial_classification: Classification
  amount: string; expense_date: string; vendor: string | null; description: string | null
  payment_method: string | null; reference_number: string | null; created_at: string; updated_at: string
}
export interface Page<T> { items: T[]; total: number }
export const categoryLabel = (value: string) => categories.find(item => item[0] === value)?.[1] ?? value
export const classificationLabel = (value: string) => classifications.find(item => item[0] === value)?.[1] ?? value

export function useExpenseReferences(identity: string) {
  const trucks = useQuery({ queryKey: ['fleet', identity, 'expense-options'],
    queryFn: ({ signal }) => allPages<TruckOption>('/trucks', signal), retry: false })
  const loads = useQuery({ queryKey: ['loads', identity, 'expense-options'],
    queryFn: ({ signal }) => allPages<Load>('/loads', signal), retry: false })
  return { trucks, loads }
}

export async function refreshExpenses(client: QueryClient, identity: string) {
  await Promise.all(['expenses', 'expense', 'summary', 'activity', 'performance', 'truck', 'load']
    .map(key => client.invalidateQueries({ queryKey: [key, identity] }, { throwOnError: true })))
}
