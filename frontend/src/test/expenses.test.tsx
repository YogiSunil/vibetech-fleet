import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import { Expenses } from '@/features/expenses/Expenses'
import type { Expense } from '@/features/expenses/data'
import { invalidateAuthRequests } from '@/lib/api'

const auth = vi.hoisted(() => ({ role: 'admin' }))
vi.mock('@/features/auth/auth', () => ({
  useAuth: () => ({ session: { user: { id: 'user', role: auth.role }, organization: { id: 'org', timezone: 'UTC', currency: 'USD' } } }),
}))
const expense: Expense = {
  id: 'expense1', truck_id: 'truck1', load_id: 'load1', effective_truck_id: 'truck1', recorded_by: 'user',
  category: 'diesel', financial_classification: 'operating', amount: '50.25', expense_date: '2026-01-01',
  vendor: 'Fictional Vendor', description: 'Initial', payment_method: null, reference_number: null,
  created_at: '2026-01-01T12:00:00Z', updated_at: '2026-01-01T12:00:00Z',
}
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
function setup(many = false) {
  const calls: { url: string; init?: RequestInit }[] = []
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input); calls.push({ url, init })
    if (init?.method === 'POST' || init?.method === 'PATCH') return json(expense)
    if (url.includes('/trucks?') && many && !url.includes('offset=100')) return json({ items: Array.from({ length: 100 }, (_, index) => ({ id: `other${index}`, unit_number: `OTHER-${index}`, make: 'Example', model: 'Truck' })), total: 102 })
    if (url.includes('/trucks?')) return json({ items: [
      { id: 'truck1', unit_number: 'TR-1', make: 'Example', model: 'Truck' },
      { id: 'truck2', unit_number: 'TR-2', make: 'Example', model: 'Truck' },
    ], total: many ? 102 : 2 })
    if (url.includes('/loads?')) return json({ items: [{ id: 'load1', load_number: 'LOAD-1', truck_id: 'truck1' }, { id: 'load2', load_number: 'LOAD-2', truck_id: null }], total: 2 })
    if (url.includes('/expenses?')) return json({ items: [expense], total: 21 })
    if (url.endsWith('/expenses/expense1')) return json(expense)
    return json({}, 404)
  })
  vi.stubGlobal('fetch', fetchMock)
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const invalidation = vi.spyOn(client, 'invalidateQueries')
  render(<QueryClientProvider client={client}><MemoryRouter><Expenses /></MemoryRouter></QueryClientProvider>)
  return { calls, fetchMock, invalidation }
}
afterEach(() => { localStorage.clear(); invalidateAuthRequests(); auth.role = 'admin'; Reflect.deleteProperty(navigator, 'locks'); vi.unstubAllGlobals(); vi.restoreAllMocks() })

async function openForm() {
  await userEvent.click(await screen.findByRole('button', { name: 'Add expense' }))
}

it('lists expenses with search, filters and pagination', async () => {
  const { calls } = setup()
  expect(await screen.findByText('Fictional Vendor')).toBeInTheDocument()
  await userEvent.type(screen.getByLabelText('Search'), 'Vendor')
  await userEvent.selectOptions(screen.getByLabelText('Classification'), 'financing_principal')
  await userEvent.selectOptions(screen.getByLabelText('Truck'), 'truck1')
  await userEvent.click(screen.getByRole('button', { name: 'Next' }))
  await waitFor(() => expect(calls.some(call => call.url.includes('financial_classification=financing_principal') && call.url.includes('truck_id=truck1') && call.url.includes('offset=20'))).toBe(true))
})
it('creates a company-level financing expense with a decimal string', async () => {
  const { calls, invalidation } = setup()
  await openForm()
  await userEvent.selectOptions(screen.getByLabelText('Financial classification'), 'financing_principal')
  await userEvent.type(screen.getByLabelText(/Amount/), '12.30')
  await userEvent.click(screen.getByRole('button', { name: 'Save expense' }))
  await waitFor(() => expect(calls.some(call => call.init?.method === 'POST')).toBe(true))
  const body = JSON.parse(String(calls.find(call => call.init?.method === 'POST')?.init?.body))
  expect(body).toMatchObject({ amount: '12.30', truck_id: null, load_id: null, financial_classification: 'financing_principal' })
  await waitFor(() => expect(invalidation).toHaveBeenCalledWith({ queryKey: ['summary', 'org:user'] }, { throwOnError: true }))
  expect(invalidation).toHaveBeenCalledWith({ queryKey: ['activity', 'org:user'] }, { throwOnError: true })
  expect(invalidation).toHaveBeenCalledWith({ queryKey: ['performance', 'org:user'] }, { throwOnError: true })
})
it('supports load-only attribution and explains its assigned truck', async () => {
  const { calls } = setup()
  await openForm()
  await userEvent.selectOptions(screen.getByLabelText('Associated load'), 'load1')
  expect(screen.getByText(/Load assigned truck: TR-1/)).toBeInTheDocument()
  expect(within(screen.getByLabelText('Associated truck')).getByRole('option', { name: /TR-2/ })).toBeDisabled()
  await userEvent.type(screen.getByLabelText(/Amount/), '10')
  await userEvent.click(screen.getByRole('button', { name: 'Save expense' }))
  await waitFor(() => expect(calls.some(call => call.init?.method === 'POST')).toBe(true))
  expect(JSON.parse(String(calls.find(call => call.init?.method === 'POST')?.init?.body))).toMatchObject({ load_id: 'load1', truck_id: null })
})
it('loads subsequent pages for truck selection', async () => {
  const { calls } = setup(true)
  await openForm()
  await userEvent.selectOptions(screen.getByLabelText('Associated truck'), 'truck1')
  expect(calls.some(call => call.url.includes('/trucks?limit=100&offset=100'))).toBe(true)
  expect(screen.getByLabelText('Associated truck')).toHaveValue('truck1')
})
it('rejects conflicting selected assignments including unassigned loads', async () => {
  const { calls } = setup()
  await openForm()
  await userEvent.selectOptions(screen.getByLabelText('Associated truck'), 'truck2')
  await userEvent.selectOptions(screen.getByLabelText('Associated load'), 'load2')
  await userEvent.type(screen.getByLabelText(/Amount/), '10')
  await userEvent.click(screen.getByRole('button', { name: 'Save expense' }))
  expect(await screen.findByText(/truck must match/)).toBeInTheDocument()
  expect(calls.some(call => call.init?.method === 'POST')).toBe(false)
})
it('rejects invalid amounts and future dates', async () => {
  const { calls } = setup()
  await openForm()
  await userEvent.type(screen.getByLabelText(/Amount/), 'NaN')
  await userEvent.click(screen.getByRole('button', { name: 'Save expense' }))
  expect(await screen.findByText(/positive amount/)).toBeInTheDocument()
  await userEvent.clear(screen.getByLabelText(/Amount/))
  await userEvent.type(screen.getByLabelText(/Amount/), '10')
  await userEvent.clear(screen.getByLabelText(/Expense date/))
  await userEvent.type(screen.getByLabelText(/Expense date/), '2099-01-01')
  await userEvent.click(screen.getByRole('button', { name: 'Save expense' }))
  expect(await screen.findByText('Expense date cannot be in the future.')).toBeInTheDocument()
  expect(calls.some(call => call.init?.method === 'POST')).toBe(false)
})
it('edits only changed fields and clears nullable associations explicitly', async () => {
  const { calls } = setup()
  await userEvent.click(await screen.findByRole('button', { name: 'View expense expense1' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Edit expense' }))
  await userEvent.selectOptions(screen.getByLabelText('Associated truck'), '')
  await userEvent.selectOptions(screen.getByLabelText('Associated load'), '')
  await userEvent.clear(screen.getByLabelText('Vendor'))
  await userEvent.click(screen.getByRole('button', { name: 'Save expense' }))
  await waitFor(() => expect(calls.some(call => call.init?.method === 'PATCH')).toBe(true))
  expect(JSON.parse(String(calls.find(call => call.init?.method === 'PATCH')?.init?.body))).toEqual({ truck_id: null, load_id: null, vendor: null })
})
it('limits employees to scoped requests and hides editing and administrator filter', async () => {
  auth.role = 'employee'
  const { calls } = setup()
  await userEvent.click(await screen.findByRole('button', { name: 'View expense expense1' }))
  expect(await screen.findByText('Expense details')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Edit expense' })).not.toBeInTheDocument()
  expect(screen.queryByLabelText('Recorded by user ID')).not.toBeInTheDocument()
  expect(calls.filter(call => call.url.includes('/expenses?')).every(call => !call.url.includes('recorded_by='))).toBe(true)
})
it('shows backend assignment conflict', async () => {
  const { fetchMock } = setup()
  const original = fetchMock.getMockImplementation()!
  fetchMock.mockImplementation(async (input, init) => init?.method === 'POST' ? json({}, 409) : original(input, init))
  await openForm()
  await userEvent.type(screen.getByLabelText(/Amount/), '10')
  await userEvent.click(screen.getByRole('button', { name: 'Save expense' }))
  expect(await screen.findByText(/assignment conflict/)).toBeInTheDocument()
})
it('blocks repeat creation after an uncertain network failure', async () => {
  const { fetchMock } = setup()
  const original = fetchMock.getMockImplementation()!
  fetchMock.mockImplementation(async (input, init) => {
    if (init?.method === 'POST') throw new Error('connection lost')
    return original(input, init)
  })
  await openForm()
  await userEvent.type(screen.getByLabelText(/Amount/), '10')
  await userEvent.click(screen.getByRole('button', { name: 'Save expense' }))
  expect((await screen.findAllByText(/outcome is uncertain/)).length).toBeGreaterThan(0)
  expect(screen.getByRole('button', { name: 'Save expense' })).toBeDisabled()
})
it('does not submit an expense while another tab holds its lock', async () => {
  const requestLock = vi.fn(async (_key: string, _options: { ifAvailable: boolean }, callback: (lock: null) => unknown) => callback(null))
  Object.defineProperty(navigator, 'locks', { configurable: true, value: { request: requestLock } })
  const { calls } = setup()
  await openForm()
  await userEvent.type(screen.getByLabelText(/Amount/), '10')
  await userEvent.click(screen.getByRole('button', { name: 'Save expense' }))
  expect(await screen.findByText('Another tab is processing an expense. Wait before reconciling.')).toBeInTheDocument()
  expect(requestLock).toHaveBeenCalledWith('vibetech:pending-expense:org', { ifAvailable: true }, expect.any(Function))
  expect(calls.some(call => call.init?.method === 'POST')).toBe(false)
})
it('retries an uncertain expense with the original idempotency key and payload', async () => {
  const { fetchMock } = setup()
  const original = fetchMock.getMockImplementation()!
  const bodies: string[] = []
  fetchMock.mockImplementation(async (input, init) => {
    if (init?.method === 'POST') {
      bodies.push(String(init.body))
      if (bodies.length === 1) throw new Error('connection lost')
      return json(expense)
    }
    return original(input, init)
  })
  await openForm()
  await userEvent.type(screen.getByLabelText(/Amount/), '10')
  await userEvent.click(screen.getByRole('button', { name: 'Save expense' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Retry the same expense' }))
  expect(await screen.findByText('Expense recorded.')).toBeInTheDocument()
  expect(bodies).toHaveLength(2)
  expect(bodies[1]).toBe(bodies[0])
  expect(JSON.parse(bodies[0]).idempotency_key).toMatch(/^[a-f0-9-]{36}$/)
})
it('distinguishes a saved expense from a failed refresh', async () => {
  const { invalidation } = setup()
  invalidation.mockRejectedValueOnce(new Error('refresh failed'))
  await openForm()
  await userEvent.type(screen.getByLabelText(/Amount/), '10')
  await userEvent.click(screen.getByRole('button', { name: 'Save expense' }))
  expect(await screen.findByText(/Expense recorded, but the display could not be refreshed/)).toBeInTheDocument()
  expect(localStorage.getItem('vibetech:pending-expense:org')).toBeNull()
})
it('requires reconciliation if the expense marker survives a refresh', async () => {
  localStorage.setItem('vibetech:pending-expense:org', 'pending')
  vi.spyOn(window, 'confirm').mockReturnValue(true)
  setup()
  await openForm()
  expect(screen.getByRole('button', { name: 'Save expense' })).toBeDisabled()
  expect(screen.queryByRole('button', { name: 'Retry the same expense' })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Refresh expenses for review' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Confirm reconciliation' }))
  expect(screen.getByRole('button', { name: 'Save expense' })).toBeEnabled()
})
it('prevents duplicate submissions', async () => {
  const { fetchMock } = setup()
  const original = fetchMock.getMockImplementation()!
  let resolve!: (response: Response) => void
  let count = 0
  fetchMock.mockImplementation(async (input, init) => {
    if (init?.method === 'POST') { count++; return new Promise<Response>(done => { resolve = done }) }
    return original(input, init)
  })
  await openForm()
  await userEvent.type(screen.getByLabelText(/Amount/), '10')
  await userEvent.dblClick(screen.getByRole('button', { name: 'Save expense' }))
  await waitFor(() => expect(count).toBe(1))
  resolve(json(expense))
  expect(await screen.findByText('Expense recorded.')).toBeInTheDocument()
})
it('ignores a mutation response after an identity change', async () => {
  const { fetchMock, invalidation } = setup()
  const original = fetchMock.getMockImplementation()!
  let resolve!: (response: Response) => void
  fetchMock.mockImplementation(async (input, init) => init?.method === 'POST'
    ? new Promise<Response>(done => { resolve = done }) : original(input, init))
  await openForm()
  await userEvent.type(screen.getByLabelText(/Amount/), '10')
  await userEvent.click(screen.getByRole('button', { name: 'Save expense' }))
  invalidateAuthRequests()
  resolve(json(expense))
  await waitFor(() => expect(screen.getByRole('button', { name: 'Save expense' })).toBeEnabled())
  expect(invalidation).not.toHaveBeenCalled()
  expect(screen.queryByText('Expense recorded.')).not.toBeInTheDocument()
})
