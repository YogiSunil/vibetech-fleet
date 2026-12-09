import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Fleet, TruckDetail } from '@/features/fleet/Fleet'

let role: 'admin' | 'employee' = 'admin'
vi.mock('@/features/auth/auth', () => ({
  useAuth: () => ({ session: { user: { id: role, role }, organization: { id: 'org' } } }),
}))
const record = {
  id: 'one', unit_number: 'TR-1', make: 'Example', model: 'Truck', year: 2024,
  vin: '1M8GDM9AXKP042788', license_plate: null, registration_state: null,
  equipment_type: 'tractor', ownership_type: null, fuel_type: 'diesel',
  gvwr_lbs: 10000, payload_capacity_lbs: 8000, odometer_miles: 1000,
  status: 'available', has_liftgate: false, has_reefer: true, average_mpg: '8.50',
  fixed_cost_per_day: '120.25', maintenance_cost_per_mile: '0.1200',
  driver_pay_type: 'percentage', driver_pay_rate: '25.0000', notes: 'Keep',
}
function setup(path = '/fleet', statusCode = 200) {
  const calls: { url: string; init?: RequestInit }[] = []
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input); calls.push({ url, init })
    const data = url.includes('?') ? { items: [record], total: 21 } : record
    const status = init?.method === 'PATCH' && url.endsWith('/status') ? statusCode : 200
    return new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } })
  }))
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}><Routes>
    <Route path="/fleet" element={<Fleet />} /><Route path="/fleet/:id" element={<TruckDetail />} />
  </Routes></MemoryRouter></QueryClientProvider>)
  return calls
}
afterEach(() => { role = 'admin'; vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('fleet management', () => {
  it('creates a truck and keeps profile decimals as strings', async () => {
    const calls = setup()
    await userEvent.click(await screen.findByRole('button', { name: 'Add truck' }))
    await userEvent.type(screen.getByLabelText(/^Unit number/), 'TR-2')
    await userEvent.type(screen.getByLabelText(/^Make/), 'Example')
    await userEvent.type(screen.getByLabelText(/^Model/), 'Truck')
    await userEvent.type(screen.getByLabelText(/^Year/), '2024')
    await userEvent.type(screen.getByLabelText('Fixed cost per day'), '10.25')
    await userEvent.click(screen.getByRole('button', { name: 'Save truck' }))
    await waitFor(() => expect(calls.some(call => call.init?.method === 'POST')).toBe(true))
    const body = JSON.parse(String(calls.find(call => call.init?.method === 'POST')?.init?.body))
    expect(body).toMatchObject({ unit_number: 'TR-2', fixed_cost_per_day: '10.25', vin: null })
    expect(await screen.findByText('Operating profile')).toBeInTheDocument()
  })

  it('edits only changed fields and clears nullable VIN', async () => {
    const calls = setup('/fleet/one')
    await userEvent.click(await screen.findByRole('button', { name: 'Edit truck' }))
    await userEvent.clear(screen.getByLabelText('VIN'))
    await userEvent.click(screen.getByRole('button', { name: 'Save truck' }))
    await waitFor(() => expect(calls.some(call => call.init?.method === 'PATCH')).toBe(true))
    expect(JSON.parse(String(calls.find(call => call.init?.method === 'PATCH')?.init?.body))).toEqual({ vin: null })
  })

  it('shows detail and fetches the operating profile', async () => {
    const calls = setup('/fleet/one')
    expect(await screen.findByText('Operating profile')).toBeInTheDocument()
    expect(screen.getByText('120.25')).toBeInTheDocument()
    expect(calls.some(call => call.url.endsWith('/trucks/one/operating-profile'))).toBe(true)
  })

  it('validates percentage and related vehicle weights before submitting', async () => {
    const calls = setup('/fleet/one')
    await userEvent.click(await screen.findByRole('button', { name: 'Edit truck' }))
    await userEvent.clear(screen.getByLabelText('Driver compensation rate'))
    await userEvent.type(screen.getByLabelText('Driver compensation rate'), '101')
    await userEvent.clear(screen.getByLabelText('Payload capacity (lbs)'))
    await userEvent.type(screen.getByLabelText('Payload capacity (lbs)'), '10001')
    await userEvent.click(screen.getByRole('button', { name: 'Save truck' }))
    expect(await screen.findByText('Percentage cannot exceed 100.')).toBeInTheDocument()
    expect(screen.getByText('Payload cannot exceed GVWR.')).toBeInTheDocument()
    expect(calls.some(call => call.init?.method === 'PATCH')).toBe(false)
  })

  it('reports a duplicate unit conflict without exposing server details', async () => {
    setup()
    const fetchMock = vi.mocked(fetch)
    const original = fetchMock.getMockImplementation()!
    fetchMock.mockImplementation(async (input, init) => init?.method === 'POST'
      ? new Response(JSON.stringify({ detail: 'internal database detail' }), { status: 409 })
      : original(input, init))
    await userEvent.click(await screen.findByRole('button', { name: 'Add truck' }))
    await userEvent.type(screen.getByLabelText(/^Unit number/), 'TR-1')
    await userEvent.type(screen.getByLabelText(/^Make/), 'Example')
    await userEvent.type(screen.getByLabelText(/^Model/), 'Truck')
    await userEvent.type(screen.getByLabelText(/^Year/), '2024')
    await userEvent.click(screen.getByRole('button', { name: 'Save truck' }))
    expect(await screen.findByText('A truck with this unit number already exists.')).toBeInTheDocument()
    expect(screen.queryByText('internal database detail')).not.toBeInTheDocument()
  })

  it.each([200, 409])('confirms status changes and handles HTTP %s', async status => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const calls = setup('/fleet/one', status)
    await screen.findByText('Current status')
    await userEvent.selectOptions(screen.getByLabelText('New status'), 'maintenance')
    await userEvent.click(screen.getByRole('button', { name: 'Change status' }))
    await waitFor(() => expect(calls.some(call => call.url.endsWith('/status') && call.init?.method === 'PATCH')).toBe(true))
    expect(await screen.findByText(status === 409 ? /active load/ : 'Truck status updated.')).toBeInTheDocument()
  })

  it('allows employees to read but not modify fleet', async () => {
    role = 'employee'
    setup('/fleet/one')
    expect(await screen.findByText('Operating profile')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Edit truck' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Change status' })).not.toBeInTheDocument()
  })

  it('sends supported filters and pagination', async () => {
    const calls = setup()
    await screen.findByText('TR-1')
    await userEvent.type(screen.getByLabelText('Search'), 'TR')
    await userEvent.selectOptions(screen.getByLabelText('Status'), 'available')
    await userEvent.selectOptions(screen.getByLabelText('Equipment type'), 'tractor')
    await userEvent.click(screen.getByRole('button', { name: 'Next' }))
    await waitFor(() => expect(calls.some(call => {
      const p = new URL(call.url, 'http://localhost').searchParams
      return p.get('search') === 'TR' && p.get('status') === 'available' && p.get('equipment_type') === 'tractor' && p.get('offset') === '20'
    })).toBe(true))
  })
})
