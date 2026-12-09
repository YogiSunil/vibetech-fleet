import type { QueryClient } from '@tanstack/react-query'
import { ApiError, request } from '@/lib/api'

export interface Invoice {
  id: string; load_id: string; load_number: string; customer_id: string; customer_name: string
  invoice_number: string; issue_date: string; due_date: string; amount: string; currency: string
  is_disputed: boolean; is_void: boolean; notes: string | null
  total_paid: string; outstanding_balance: string; payment_status: 'unpaid' | 'partially_paid' | 'paid'; is_overdue: boolean
}
export interface Payment {
  id: string; amount: string; payment_date: string; payment_method: string
  transaction_reference: string | null; notes: string | null
}
export interface Page<T> { items: T[]; total: number }

export function invoicePdfFilename(invoiceNumber: string) {
  const safeNumber = invoiceNumber.replace(/[^A-Za-z0-9._-]+/g, '-').replace(/^[.-]+|[.-]+$/g, '').slice(0, 80)
  return `invoice-${safeNumber || 'document'}.pdf`
}

export async function allPages<T>(path: string, signal: AbortSignal): Promise<T[]> {
  const items: T[] = []
  for (;;) {
    const separator = path.includes('?') ? '&' : '?'
    const page = await request<Page<T>>(`${path}${separator}limit=100&offset=${items.length}`, { signal })
    items.push(...page.items)
    if (items.length >= page.total) return items
    if (!page.items.length) throw new ApiError(0, 'Unable to load all records. Please retry.')
  }
}

export async function refreshFinancial(client: QueryClient, identity: string) {
  await Promise.all(['invoices', 'invoice', 'payments', 'load', 'loads', 'summary', 'receivables', 'activity']
    .map(key => client.invalidateQueries({ queryKey: [key, identity] }, { throwOnError: true })))
}

export const positiveMoney = (value: string) => {
  const match = /^(\d+)(?:\.(\d{1,2}))?$/.exec(value.trim())
  return !!match && match[1].replace(/^0+/, '').length <= 12 && /[1-9]/.test(value)
}

export const paymentMarker = (organization: string, invoice: string) => `vibetech:pending-payment:${organization}:${invoice}`
export function hasPendingPayment(organization: string, invoice: string) {
  try { return localStorage.getItem(paymentMarker(organization, invoice)) !== null }
  catch { return true }
}
