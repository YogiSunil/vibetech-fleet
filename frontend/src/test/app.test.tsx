import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '@/App'
import { AuthProvider } from '@/features/auth/auth'
import { ThemeProvider } from '@/providers/theme'

const user = (role: 'admin' | 'employee') => ({
  user: { id: role, organization_id: 'org', first_name: 'Sample', last_name: 'Person', email: 'person@example.test', role, is_active: true },
  organization: { id: 'org', name: 'Fictional Fleet', timezone: 'UTC', currency: 'USD' },
})
const operational = {
  total_active_trucks: 1, available_trucks: 1, dispatched_trucks: 0, maintenance_trucks: 0,
  inactive_trucks: 0, booked_loads: 1, in_transit_loads: 0, delivered_loads: 1, cancelled_loads: 0, completed_loads_in_period: 1,
}
const financial = {
  earned_revenue: '1000.00', invoiced_revenue: '800.00', cash_collected: '300.00', operating_expenses: '200.00',
  financing_principal: '0.00', financing_interest: '0.00', capital_expenditure: '0.00', other_cash_outflow: '0.00',
  total_recorded_cash_outflows: '200.00', recorded_operating_surplus: '800.00', recorded_cash_movement: '100.00',
  current_outstanding_receivables: '500.00', current_overdue_receivables: '100.00', current_overdue_invoice_count: 1,
}
const performance = { items: [{ truck_id: 'one', unit_number: 'TR-1', status: 'available', delivered_load_count: 1,
  complete_mileage_count: 0, incomplete_mileage_count: 1, known_complete_miles: '0.00',
  earned_revenue: '1000.00', operating_expenses: '200.00', recorded_direct_contribution: '800.00',
  revenue_per_mile: null, operating_cost_per_mile: null }], total: 1, limit: 20, offset: 0, unallocated_operating_expenses: '0.00', currency: 'USD' }
const receivables = { business_date: '2026-01-01', total_invoiced: '800.00', total_applied_payments: '300.00', outstanding_receivables: '500.00',
  overdue_receivables: '100.00', not_overdue_receivables: '400.00', unpaid_invoice_count: 0, partially_paid_invoice_count: 1,
  paid_invoice_count: 0, overdue_invoice_count: 1, disputed_outstanding_balance: '0.00' }

function response(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } })
}

function setup(role: 'admin' | 'employee' | null, route = '/dashboard', meState?: 'pending' | 'error') {
  const calls: string[] = []
  let current = role
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input); calls.push(url)
    if (url.endsWith('/auth/me')) {
      if (meState === 'pending') return new Promise<Response>(() => {})
      if (meState === 'error') return response({}, 500)
      return current ? response(user(current)) : response({}, 401)
    }
    if (url.endsWith('/auth/login')) {
      const body = JSON.parse(String(init?.body)) as { email: string; password: string }
      if (body.password !== 'valid-test-password') return response({}, 401)
      current = 'admin'; return response(user('admin'))
    }
    if (url.endsWith('/auth/logout')) { current = null; return response({ message: 'ok' }) }
    if (url.endsWith('/organization')) return response({ ...user('admin').organization, legal_name: null, email: null, phone: null, address: null, usdot_number: null, mc_number: null })
    if (url.endsWith('/account')) return response({ ...user(current ?? 'employee').user, created_at: '2026-01-01T00:00:00Z', last_login_at: null })
    if (url.includes('/dashboard/summary')) return response({ start_date: '2026-01-01', end_date: '2026-01-31', truck_id: null, operational, ...(current === 'admin' ? { financial, currency: 'USD' } : {}) })
    if (url.includes('/dashboard/trucks')) return response(performance)
    if (url.includes('/dashboard/revenue-expenses')) return response({ grouping: 'day', buckets: [] })
    if (url.includes('/dashboard/receivables')) return response(receivables)
    if (url.includes('/trucks?')) return response({ items: [{ id: 'one', unit_number: 'TR-1', make: 'Example', model: 'Truck', equipment_type: 'tractor', status: 'available' }], total: 1 })
    return response({}, 404)
  })
  vi.stubGlobal('fetch', fetchMock)
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(<QueryClientProvider client={queryClient}><ThemeProvider><MemoryRouter initialEntries={[route]}><AuthProvider><App /></AuthProvider></MemoryRouter></ThemeProvider></QueryClientProvider>)
  return { calls, fetchMock, queryClient }
}

beforeEach(() => { vi.unstubAllGlobals() })

describe('authentication and dashboard', () => {
  it('does not render protected content while checking the session', () => {
    setup('admin', '/dashboard', 'pending')
    expect(screen.getByRole('status', { name: 'Checking your session' })).toBeInTheDocument()
    expect(screen.queryByText('Financial overview')).not.toBeInTheDocument()
  })

  it('shows a session-check error instead of treating a server failure as a logout', async () => {
    setup('admin', '/dashboard', 'error')
    expect(await screen.findByText('Unable to check your session.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /sign in/i })).not.toBeInTheDocument()
  })

  it('protects initial content, validates login, and reports invalid credentials', async () => {
    setup(null)
    expect(screen.queryByText('Financial overview')).not.toBeInTheDocument()
    const button = await screen.findByRole('button', { name: /sign in/i })
    await userEvent.click(button)
    expect(await screen.findByText('Enter a valid email address.')).toBeInTheDocument()
    expect(screen.getByText('Enter your password.')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Email address'), 'person@example.test')
    await userEvent.type(screen.getByLabelText('Password'), 'incorrect')
    await userEvent.click(button)
    expect(await screen.findByText('Invalid email or password.')).toBeInTheDocument()
  })

  it('shows real administrator data, missing mileage, and clears cached data on logout', async () => {
    const { queryClient } = setup('admin')
    expect(await screen.findByText('Financial overview')).toBeInTheDocument()
    expect((await screen.findAllByText('$1,000.00')).length).toBeGreaterThan(0)
    expect(within(await screen.findByRole('table')).getByText('TR-1')).toBeInTheDocument()
    expect(screen.getAllByText('Unavailable').length).toBeGreaterThan(0)
    expect(queryClient.getQueryCache().getAll().length).toBeGreaterThan(0)
    await userEvent.click(screen.getByText('Sample Person'))
    await userEvent.click(screen.getByRole('button', { name: /sign out/i }))
    expect(await screen.findByRole('button', { name: /sign in/i })).toBeInTheDocument()
    expect(queryClient.getQueryCache().getAll()).toHaveLength(0)
  })

  it('never requests financial endpoints for employees', async () => {
    const { calls } = setup('employee')
    expect(await screen.findByText('Fleet operations')).toBeInTheDocument()
    expect(screen.queryByText('Financial overview')).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Settings' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Rate Calculator' })).toBeInTheDocument()
    expect(calls.some(url => /dashboard\/(trucks|revenue-expenses|receivables)/.test(url))).toBe(false)
  })

  it('restricts employee access to team management', async () => {
    setup('employee', '/settings/users')
    expect(await screen.findByRole('heading', { name: 'Access restricted' })).toBeInTheDocument()
  })

  it('allows employee personal settings without company modification', async () => {
    setup('employee', '/settings')
    expect(await screen.findByRole('heading', { name: 'Personal account' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Save company' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Manage team' })).not.toBeInTheDocument()
  })

  it('lets an employee open the rate calculator', async () => {
    setup('employee', '/rate-calculator')
    expect(await screen.findByRole('heading', { name: 'Rate Calculator' })).toBeInTheDocument()
    expect(await screen.findByLabelText('Truck')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Rate Calculator' })).toBeInTheDocument()
  })

  it('signs in and loads an authenticated dashboard', async () => {
    setup(null)
    await screen.findByRole('button', { name: /sign in/i })
    await userEvent.type(screen.getByLabelText('Email address'), 'person@example.test')
    await userEvent.type(screen.getByLabelText('Password'), 'valid-test-password')
    await userEvent.click(screen.getByRole('button', { name: /sign in/i }))
    expect(await screen.findByText('Financial overview')).toBeInTheDocument()
  })

  it('displays rate limiting without exposing server error details', async () => {
    const { fetchMock } = setup(null)
    const original = fetchMock.getMockImplementation()!
    fetchMock.mockImplementation(async (input, init) => String(input).endsWith('/auth/login')
      ? response({ detail: 'internal detail' }, 429) : original(input, init))
    await screen.findByRole('button', { name: /sign in/i })
    await userEvent.type(screen.getByLabelText('Email address'), 'person@example.test')
    await userEvent.type(screen.getByLabelText('Password'), 'incorrect')
    await userEvent.click(screen.getByRole('button', { name: /sign in/i }))
    expect(await screen.findByText(/too many attempts/i)).toBeInTheDocument()
    expect(screen.queryByText('internal detail')).not.toBeInTheDocument()
  })

  it('shows an explicit dashboard error rather than fictional data', async () => {
    const { fetchMock } = setup('admin')
    const original = fetchMock.getMockImplementation()!
    fetchMock.mockImplementation(async (input, init) => String(input).includes('/dashboard/summary')
      ? response({ detail: 'internal detail' }, 500) : original(input, init))
    expect(await screen.findByText('Dashboard summary is unavailable.')).toBeInTheDocument()
    expect(screen.queryByText('Financial overview')).not.toBeInTheDocument()
    expect(screen.queryByText('internal detail')).not.toBeInTheDocument()
  })

  it('validates dates before making requests', async () => {
    const { calls } = setup('admin')
    await screen.findByText('Financial overview')
    const before = calls.length
    fireEvent.change(screen.getByLabelText('From'), { target: { value: '2026-02-10' } })
    fireEvent.change(screen.getByLabelText('To'), { target: { value: '2026-02-01' } })
    await userEvent.click(screen.getByRole('button', { name: 'Apply' }))
    expect(screen.getByRole('alert')).toHaveTextContent('valid date range')
    expect(calls.length).toBe(before)
  })

  it('supports persisted appearance and unauthorized session expiration', async () => {
    setup('admin')
    await screen.findByText('Financial overview')
    await userEvent.selectOptions(screen.getByLabelText('Appearance'), 'dark')
    expect(document.documentElement).toHaveClass('dark')
    expect(localStorage.getItem('fleet-theme')).toBe('dark')
    window.dispatchEvent(new Event('fleet:unauthorized'))
    await waitFor(() => expect(screen.getByRole('button', { name: /sign in/i })).toBeInTheDocument())
    expect(within(document.body).queryByText('Financial overview')).not.toBeInTheDocument()
  })

  it('expires the session on an actual unauthorized API response', async () => {
    const { fetchMock, queryClient } = setup('admin')
    const original = fetchMock.getMockImplementation()!
    fetchMock.mockImplementation(async (input, init) => String(input).includes('/dashboard/summary')
      ? response({}, 401) : original(input, init))
    expect(await screen.findByRole('button', { name: /sign in/i })).toBeInTheDocument()
    expect(screen.queryByText('Financial overview')).not.toBeInTheDocument()
    expect(queryClient.getQueryCache().getAll()).toHaveLength(0)
  })
})
