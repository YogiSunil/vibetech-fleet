import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { RateCalculator } from '@/features/rate-calculator/RateCalculator'

let identity = 'admin'
vi.mock('@/features/auth/auth', () => ({
  useAuth: () => ({ session: { user: { id: identity, role: identity }, organization: { id: 'org' } } }),
}))
const truck = { id: 'one', unit_number: 'TR-1', make: 'Example', model: 'Truck', equipment_type: 'tractor',
  average_mpg: '10.00', fixed_cost_per_day: '100.00', maintenance_cost_per_mile: '0.1000', driver_pay_type: 'per_mile', driver_pay_rate: '0.5000' }
const other = { ...truck, id: 'two', unit_number: 'TR-2', average_mpg: '8.00' }
const result = { unit_number: 'TR-1', currency: 'USD', total_miles: '1000.00', estimated_fuel_gallons: '100.0000',
  effective_profile: { sources: {} }, breakdown: { fuel_cost: '400.00', maintenance_reserve: '100.00', driver_compensation: '500.00',
    allocated_fixed_cost: '200.00', reefer_fuel_cost: '50.00', toll_cost: '20.00', other_trip_cost: '30.00', base_trip_cost: '1300.00' },
  break_even_freight_rate: '1368.43', target_freight_rate: '1625.00', break_even_per_loaded_mile: '1.7105',
  break_even_per_total_mile: '1.3684', target_per_loaded_mile: '2.0313', target_per_total_mile: '1.6250', offer: null }
const offer = { offered_freight_rate: '1700.00', offer_per_loaded_mile: '2.1250', offer_per_total_mile: '1.7000',
  factoring_cost: '85.00', driver_compensation: '500.00', total_estimated_cost: '1385.00', estimated_surplus: '315.00',
  estimated_margin_percent: '18.5294', evaluation: 'meets_target' }
function response(data: unknown, status = 200) { return new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } }) }
function setup(handler?: (url: string, init?: RequestInit) => Promise<Response> | Response) {
  const calls: { url: string; init?: RequestInit }[] = []
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input); calls.push({ url, init })
    if (handler) return handler(url, init)
    if (url.includes('/trucks?')) return response({ items: [truck, other], total: 2 })
    if (url.includes('/operating-profile')) return response(url.includes('/two/') ? other : truck)
    return response(result)
  }))
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const view = render(<QueryClientProvider client={client}><RateCalculator /></QueryClientProvider>)
  return { calls, view, client }
}
async function selectTruck(id = 'one') {
  await screen.findByRole('option', { name: /TR-1/ })
  await userEvent.selectOptions(screen.getByLabelText('Truck'), id)
  await screen.findByLabelText('Loaded miles')
}
function set(label: string, value: string) { fireEvent.change(screen.getByLabelText(label), { target: { value } }) }
async function fillTrip() { set('Loaded miles', '800'); set('Trip duration (days)', '2'); set('Fuel price per gallon', '4.0000') }
async function calculate() { await userEvent.click(screen.getByRole('button', { name: 'Calculate rate' })) }
afterEach(() => { identity = 'admin'; vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('rate calculator', () => {
  it('loads profile defaults, serializes temporary zero overrides, and restores defaults', async () => {
    const { calls } = setup()
    await selectTruck(); await fillTrip()
    expect(screen.getByLabelText('Average MPG')).toHaveValue('10.00')
    set('Fixed cost per day', '0')
    await calculate()
    await screen.findByText('$1,625.00')
    const body = JSON.parse(String(calls.find(call => call.init?.method === 'POST')?.init?.body))
    expect(body).toMatchObject({ truck_id: 'one', fixed_cost_per_day: '0', loaded_miles: '800', fuel_price_per_gallon: '4.0000' })
    expect(body).not.toHaveProperty('average_mpg')
    expect(body).not.toHaveProperty('broker_offer')
    set('Loaded miles', '801')
    expect(screen.getByText('Results out of date')).toBeInTheDocument()
    expect(screen.queryByText('$1,625.00')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Restore truck defaults' }))
    expect(screen.getByLabelText('Fixed cost per day')).toHaveValue('100.00')
    expect(screen.getByLabelText('Loaded miles')).toHaveValue('801')
    await userEvent.click(screen.getByRole('button', { name: 'Reset calculation' }))
    expect(screen.getByLabelText('Loaded miles')).toHaveValue('')
    expect(screen.getByText('No calculation yet')).toBeInTheDocument()
  })

  it('requires missing profile assumptions and rejects invalid numbers and percentages', async () => {
    const { calls } = setup((url) => url.includes('/trucks?') ? response({ items: [truck], total: 1 }) :
      response({ ...truck, average_mpg: null, fixed_cost_per_day: null, maintenance_cost_per_mile: null, driver_pay_rate: null }))
    await selectTruck()
    set('Loaded miles', '0'); set('Trip duration (days)', '366'); set('Fuel price per gallon', 'NaN')
    await calculate()
    expect(screen.getByText('Trip duration cannot exceed 365 days.')).toBeInTheDocument()
    expect(screen.getByText('Enter a daily cost or an allocated fixed cost override.')).toBeInTheDocument()
    expect(screen.getByText('Enter a driver compensation rate.')).toBeInTheDocument()
    expect(calls.filter(call => call.init?.method === 'POST')).toHaveLength(0)
    set('Loaded miles', '800'); set('Trip duration (days)', '2'); set('Fuel price per gallon', '4')
    set('Average MPG', '0'); set('Maintenance reserve per mile', '0'); set('Allocated fixed cost override', '0'); set('Driver rate (per mile)', '0')
    await calculate()
    expect(screen.getByLabelText('Average MPG')).toHaveAttribute('aria-invalid', 'true')
    set('Average MPG', '10'); set('Factoring fee (%)', '50'); set('Desired operating margin (%)', '50')
    await calculate()
    expect(screen.getByText('Factoring, percentage driver pay and margin must total less than 100%.')).toBeInTheDocument()
    expect(calls.filter(call => call.init?.method === 'POST')).toHaveLength(0)
  })

  it.each(['per_mile', 'per_day', 'per_load', 'percentage', 'manual'] as const)('supports %s compensation', async method => {
    const { calls } = setup()
    await selectTruck(); await fillTrip()
    if (method !== 'per_mile') fireEvent.change(screen.getByLabelText('Compensation method'), { target: { value: method } })
    if (method === 'manual') set('Manual driver cost', '0')
    else if (method !== 'per_mile') set(method === 'percentage' ? 'Driver share of freight revenue (%)' : `Driver rate (${method.replace('_', ' ')})`, '0')
    await calculate()
    await screen.findByText('$1,625.00')
    const body = JSON.parse(String(calls.find(call => call.init?.method === 'POST')?.init?.body))
    if (method === 'manual') expect(body).toMatchObject({ driver_pay_type: 'manual', manual_driver_cost: '0' })
    else if (method !== 'per_mile') expect(body).toMatchObject({ driver_pay_type: method, driver_pay_rate: '0' })
  })

  it('renders offer evaluation and handles a zero offer with unavailable margin', async () => {
    let zero = false
    const { calls } = setup((url) => url.includes('/trucks?') ? response({ items: [truck], total: 1 }) : url.includes('/operating-profile') ? response(truck) :
      response({ ...result, offer: zero ? { ...offer, offered_freight_rate: '0.00', evaluation: 'below_break_even', estimated_margin_percent: null } : offer }))
    await selectTruck(); await fillTrip(); set('Broker offer (optional)', '1700')
    await calculate()
    expect(await screen.findByText('Meets target')).toBeInTheDocument()
    expect(screen.getByText('$315.00')).toBeInTheDocument()
    zero = true; set('Broker offer (optional)', '0'); await calculate()
    expect(await screen.findByText('Below break-even')).toBeInTheDocument()
    expect(screen.getByText('Unavailable for a zero offer')).toBeInTheDocument()
    const posts = calls.filter(call => call.init?.method === 'POST')
    expect(JSON.parse(String(posts[1].init?.body)).broker_offer).toBe('0')
  })

  it.each([422, 0])('preserves inputs on error %s', async status => {
    setup((url, init) => {
      if (init?.method === 'POST') { if (!status) throw new Error('offline'); return response({}, status) }
      return url.includes('/trucks?') ? response({ items: [truck], total: 1 }) : response(truck)
    })
    await selectTruck(); await fillTrip(); await calculate()
    expect(await screen.findByText(status ? 'Please check the information you entered.' : 'Unable to reach the service. Check your connection and try again.')).toBeInTheDocument()
    expect(screen.getByLabelText('Loaded miles')).toHaveValue('800')
  })

  it('ignores a stale profile after selecting another truck', async () => {
    let resolve!: (value: Response) => void
    setup((url) => {
      if (url.includes('/trucks?')) return response({ items: [truck, other], total: 2 })
      if (url.includes('/one/')) return new Promise<Response>(r => { resolve = r })
      return response(other)
    })
    await screen.findByRole('option', { name: /TR-1/ })
    await userEvent.selectOptions(screen.getByLabelText('Truck'), 'one')
    await userEvent.selectOptions(screen.getByLabelText('Truck'), 'two')
    expect(await screen.findByLabelText('Average MPG')).toHaveValue('8.00')
    await act(async () => resolve(response(truck)))
    expect(screen.getByLabelText('Average MPG')).toHaveValue('8.00')
  })

  it('prevents duplicates and ignores older calculations after an edit', async () => {
    let resolve!: (value: Response) => void
    let count = 0
    const { calls } = setup((url) => {
      if (url.includes('/trucks?')) return response({ items: [truck], total: 1 })
      if (url.includes('/operating-profile')) return response(truck)
      count++
      return count === 1 ? new Promise<Response>(r => { resolve = r }) : response({ ...result, target_freight_rate: '1800.00' })
    })
    await selectTruck(); await fillTrip(); await calculate()
    expect(screen.getByRole('button', { name: 'Calculating...' })).toBeDisabled()
    expect(calls.filter(call => call.init?.method === 'POST')).toHaveLength(1)
    set('Loaded miles', '900'); await calculate()
    expect(await screen.findByText('$1,800.00')).toBeInTheDocument()
    await act(async () => resolve(response(result)))
    expect(screen.queryByText('$1,625.00')).not.toBeInTheDocument()
  })

  it('clears user-specific state on identity change and supports employee use', async () => {
    const { view, client } = setup()
    await selectTruck(); await fillTrip(); await calculate()
    expect(await screen.findByText('$1,625.00')).toBeInTheDocument()
    identity = 'employee'
    view.rerender(<QueryClientProvider client={client}><RateCalculator /></QueryClientProvider>)
    expect(screen.getByLabelText('Truck')).toHaveValue('')
    expect(within(screen.getByText('Ready to estimate?').parentElement!).getByText(/Select a truck/)).toBeInTheDocument()
    await selectTruck(); await fillTrip(); await calculate()
    expect(await screen.findByText('$1,625.00')).toBeInTheDocument()
  })

  it('fetches all pages of truck options', async () => {
    const { calls } = setup(url => url.includes('offset=0') ? response({ items: [truck], total: 2 }) :
      url.includes('offset=1') ? response({ items: [other], total: 2 }) : response(other))
    expect(await screen.findByRole('option', { name: /TR-2/ })).toBeInTheDocument()
    expect(calls.some(call => call.url.includes('offset=1'))).toBe(true)
  })

  it('rejects negative values and invalid percentage-driver combinations', async () => {
    const { calls } = setup()
    await selectTruck(); await fillTrip()
    set('Deadhead miles', '-1')
    set('Average MPG', 'Infinity')
    await calculate()
    expect(screen.getByLabelText('Deadhead miles')).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByLabelText('Average MPG')).toHaveAttribute('aria-invalid', 'true')
    set('Deadhead miles', '0'); set('Average MPG', '10')
    fireEvent.change(screen.getByLabelText('Compensation method'), { target: { value: 'percentage' } })
    set('Driver share of freight revenue (%)', '90')
    set('Factoring fee (%)', '5'); set('Desired operating margin (%)', '5')
    await calculate()
    expect(screen.getByText('Factoring, percentage driver pay and margin must total less than 100%.')).toBeInTheDocument()
    expect(calls.filter(call => call.init?.method === 'POST')).toHaveLength(0)
  })

  it('ignores a pending calculation when the authenticated identity changes', async () => {
    let resolve!: (value: Response) => void
    const { view, client } = setup((url, init) => {
      if (url.includes('/trucks?')) return response({ items: [truck], total: 1 })
      if (url.includes('/operating-profile')) return response(truck)
      if (init?.method === 'POST') return new Promise<Response>(r => { resolve = r })
      return response({})
    })
    await selectTruck(); await fillTrip(); await calculate()
    identity = 'employee'
    view.rerender(<QueryClientProvider client={client}><RateCalculator /></QueryClientProvider>)
    await act(async () => resolve(response(result)))
    expect(screen.getByLabelText('Truck')).toHaveValue('')
    expect(screen.queryByText('$1,625.00')).not.toBeInTheDocument()
  })
})
