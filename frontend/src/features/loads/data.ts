import { useQuery, type QueryClient } from '@tanstack/react-query'
import { ApiError, request } from '@/lib/api'

export type LoadStatus = 'booked' | 'in_transit' | 'delivered' | 'cancelled'
export interface Load {
  id: string; customer_id: string; truck_id: string | null; load_number: string
  broker_load_number: string | null; driver_name: string | null; status: LoadStatus
  pickup_address: string; delivery_address: string; pickup_at: string | null; delivery_at: string | null
  actual_delivery_at: string | null; commodity: string | null; weight_lbs: string | null
  temperature_min_f: string | null; temperature_max_f: string | null; freight_rate: string
  additional_charges: string; loaded_miles: string | null; deadhead_miles: string | null
  repositioning_miles: string | null; rc_reference: string | null; rc_received: boolean
  bol_received: boolean; pod_received: boolean; notes: string | null
  total_revenue: string; total_mileage: string | null
  revenue_per_loaded_mile: string | null; revenue_per_total_mile: string | null
}
export interface CustomerOption { id: string; company_name: string; is_active: boolean }
export interface TruckOption { id: string; unit_number: string; make: string; model: string; equipment_type: string; status: string }
export interface Page<T> { items: T[]; total: number }

async function allPages<T>(path: string, signal: AbortSignal): Promise<T[]> {
  const items: T[] = []
  for (;;) {
    const page = await request<Page<T>>(`${path}?limit=100&offset=${items.length}`, { signal })
    items.push(...page.items)
    if (items.length >= page.total) return items
    if (!page.items.length) throw new ApiError(0, 'Unable to load the complete selection list. Please retry.')
  }
}

export function useLoadReferences(identity: string) {
  const customers = useQuery({ queryKey: ['customers', identity, 'load-references'],
    queryFn: ({ signal }) => allPages<CustomerOption>('/customers', signal), retry: false })
  const trucks = useQuery({ queryKey: ['fleet', identity, 'load-references'],
    queryFn: ({ signal }) => allPages<TruckOption>('/trucks', signal), retry: false })
  return { customers, trucks }
}

export async function refreshLoads(client: QueryClient, identity: string) {
  await Promise.all(['loads', 'load', 'fleet', 'truck', 'truck-profile', 'truck-list', 'summary', 'performance', 'activity', 'receivables']
    .map(key => client.invalidateQueries({ queryKey: [key, identity] })))
}
