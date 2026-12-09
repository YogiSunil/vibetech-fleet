import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Loads, LoadDetail } from '@/features/loads/Loads'
import type { Load } from '@/features/loads/data'
import { invalidateAuthRequests } from '@/lib/api'

vi.mock('@/features/auth/auth', () => ({
  useAuth: () => ({ session: { user: { id: 'employee', role: 'employee' }, organization: { id: 'org', timezone: 'America/Chicago', currency: 'USD' } } }),
}))
const load: Load = {
  id: 'one', customer_id: 'c1', truck_id: 't1', load_number: 'LOAD-1', broker_load_number: null,
  driver_name: 'Sample Driver', status: 'booked', pickup_address: 'Origin', delivery_address: 'Destination',
  pickup_at: '2026-01-15T18:30:00Z', delivery_at: null, actual_delivery_at: null,
  commodity: null, weight_lbs: null, temperature_min_f: null, temperature_max_f: null,
  freight_rate: '100.00', additional_charges: '0.00', loaded_miles: null, deadhead_miles: null,
  repositioning_miles: null, rc_reference: null, rc_received: false, bol_received: false, pod_received: false,
  notes: 'Original', total_revenue: '100.00', total_mileage: null, revenue_per_loaded_mile: null, revenue_per_total_mile: null,
}
const customer = { id: 'c1', company_name: 'Fictional Broker', is_active: true }
const truck = { id: 't1', unit_number: 'TR-1', make: 'Example', model: 'Truck', equipment_type: 'tractor', status: 'available' }
function setup(path = '/loads', record = load, many = false) {
  const calls: { url: string; init?: RequestInit }[] = []
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input); calls.push({ url, init })
    const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
    if (init?.method === 'POST' || init?.method === 'PATCH') return json(record)
    if (url.includes('/customers?')) {
      if (many && !url.includes('offset=100')) return json({ items: Array.from({ length: 100 }, (_, i) => ({ id: `c${i + 2}`, company_name: `Company ${i}`, is_active: true })), total: 101 })
      return json({ items: [customer], total: many ? 101 : 1 })
    }
    if (url.includes('/trucks?')) return json({ items: [truck], total: 1 })
    if (url.includes('/loads?')) return json({ items: [record], total: 21 })
    if (url.endsWith('/loads/one')) return json(record)
    return json({}, 404)
  })
  vi.stubGlobal('fetch', fetchMock)
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const invalidation = vi.spyOn(client, 'invalidateQueries')
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}><Routes>
    <Route path="/loads" element={<Loads />} /><Route path="/loads/:id" element={<LoadDetail />} />
  </Routes></MemoryRouter></QueryClientProvider>)
  return { calls, fetchMock, invalidation }
}
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('load management', () => {
  it('lists names, UTC filters, and pagination using all reference pages', async () => {
    const { calls } = setup('/loads', load, true)
    expect(await screen.findByRole('cell', { name: 'Fictional Broker' })).toBeInTheDocument()
    expect(calls.some(call => call.url.includes('/customers?limit=100&offset=100'))).toBe(true)
    await userEvent.type(screen.getByLabelText('Search'), 'LOAD')
    await userEvent.selectOptions(screen.getByLabelText('Status'), 'booked')
    await userEvent.click(screen.getByRole('button', { name: 'Next' }))
    await waitFor(() => expect(calls.some(call => {
      const p = new URL(call.url, 'http://localhost').searchParams
      return p.get('search') === 'LOAD' && p.get('status') === 'booked' && p.get('offset') === '20'
    })).toBe(true))
  })
  it('creates a booked load with string decimals and organization-local timestamps', async () => {
    const { calls, invalidation } = setup()
    await userEvent.click(await screen.findByRole('button', { name: 'Create load' }))
    await userEvent.type(screen.getByLabelText(/^Load number/), 'NEW')
    await userEvent.selectOptions(screen.getByLabelText(/^Customer \*/), 'c1')
    await userEvent.selectOptions(screen.getByLabelText('Assigned truck'), 't1')
    await userEvent.type(screen.getByLabelText(/^Pickup address/), 'Origin')
    await userEvent.type(screen.getByLabelText(/^Delivery address/), 'Destination')
    await userEvent.type(screen.getByLabelText(/^Freight rate/), '100.25')
    await userEvent.type(screen.getByLabelText('Scheduled pickup'), '2026-01-15T12:30')
    await userEvent.click(screen.getByRole('button', { name: 'Save load' }))
    await waitFor(() => expect(calls.some(call => call.init?.method === 'POST')).toBe(true))
    const body = JSON.parse(String(calls.find(call => call.init?.method === 'POST')?.init?.body))
    expect(body).toMatchObject({ customer_id: 'c1', truck_id: 't1', freight_rate: '100.25', pickup_at: '2026-01-15T18:30:00.000Z' })
    expect(body).not.toHaveProperty('status')
    await waitFor(() => expect(invalidation).toHaveBeenCalledWith({ queryKey: ['summary', 'org:employee'] }))
  })
  it('validates required fields and temperature ordering', async () => {
    const { calls } = setup()
    await userEvent.click(await screen.findByRole('button', { name: 'Create load' }))
    await userEvent.type(screen.getByLabelText('Minimum temperature (°F)'), '50')
    await userEvent.type(screen.getByLabelText('Maximum temperature (°F)'), '40')
    await userEvent.click(screen.getByRole('button', { name: 'Save load' }))
    expect(await screen.findByText('Maximum temperature must not be less than minimum.')).toBeInTheDocument()
    expect(calls.some(call => call.init?.method === 'POST')).toBe(false)
  })
  it('edits only changed fields and clears nullable values', async () => {
    const { calls } = setup('/loads/one')
    await userEvent.click(await screen.findByRole('button', { name: 'Edit load' }))
    await userEvent.clear(screen.getByLabelText('Notes'))
    await userEvent.click(screen.getByRole('button', { name: 'Save load' }))
    await waitFor(() => expect(calls.some(call => call.init?.method === 'PATCH')).toBe(true))
    expect(JSON.parse(String(calls.find(call => call.init?.method === 'PATCH')?.init?.body))).toEqual({ notes: null })
  })
  it('allows dispatch and handles backend assignment conflicts', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const { fetchMock } = setup('/loads/one')
    const original = fetchMock.getMockImplementation()!
    fetchMock.mockImplementation(async (input, init) => String(input).endsWith('/status')
      ? new Response('{}', { status: 409 }) : original(input, init))
    await userEvent.click(await screen.findByRole('button', { name: 'Dispatch' }))
    expect(await screen.findByText(/transition conflicts/)).toBeInTheDocument()
  })
  it('delivers with converted time and rejects future delivery', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const { calls } = setup('/loads/one', { ...load, status: 'in_transit' })
    const input = await screen.findByLabelText(/Actual delivery time/)
    await userEvent.type(input, '2099-01-01T12:00')
    await userEvent.click(screen.getByRole('button', { name: 'Deliver' }))
    expect(await screen.findByText('Actual delivery time cannot be in the future.')).toBeInTheDocument()
    await userEvent.clear(input)
    await userEvent.type(input, '2026-01-15T12:30')
    await userEvent.click(screen.getByRole('button', { name: 'Deliver' }))
    await waitFor(() => expect(calls.some(call => call.url.endsWith('/status'))).toBe(true))
    expect(JSON.parse(String(calls.find(call => call.url.endsWith('/status'))?.init?.body))).toEqual({ status: 'delivered', actual_delivery_at: '2026-01-15T18:30:00.000Z' })
  })
  it('confirms cancellation and hides transitions for terminal loads', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const { calls } = setup('/loads/one')
    await userEvent.click(await screen.findByRole('button', { name: 'Cancel load' }))
    await waitFor(() => expect(calls.some(call => call.url.endsWith('/status'))).toBe(true))
    expect(JSON.parse(String(calls.find(call => call.url.endsWith('/status'))?.init?.body))).toEqual({ status: 'cancelled' })
  })
  it('preserves terminal assignments and delivered financial fields', async () => {
    setup('/loads/one', { ...load, status: 'delivered', actual_delivery_at: '2026-01-15T18:30:00Z' })
    expect(await screen.findByText('Load status')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Dispatch' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cancel load' })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Edit load' }))
    expect(screen.getByLabelText(/^Freight rate/)).toHaveAttribute('readonly')
    expect(screen.queryByRole('combobox', { name: /Assigned truck/ })).not.toBeInTheDocument()
  })
  it('ignores a mutation response after an identity change', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const { fetchMock, invalidation } = setup('/loads/one')
    const original = fetchMock.getMockImplementation()!
    let resolve!: (value: Response) => void
    fetchMock.mockImplementation(async (input, init) => String(input).endsWith('/status')
      ? new Promise<Response>(done => { resolve = done }) : original(input, init))
    await userEvent.click(await screen.findByRole('button', { name: 'Dispatch' }))
    invalidateAuthRequests()
    resolve(new Response(JSON.stringify(load), { status: 200 }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Dispatch' })).toBeEnabled())
    expect(invalidation).not.toHaveBeenCalled()
    expect(screen.queryByText('Load status updated.')).not.toBeInTheDocument()
  })
})
