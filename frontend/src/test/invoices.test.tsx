import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import { Invoices, InvoiceDetail } from '@/features/invoices/Invoices'
import type { Invoice } from '@/features/invoices/data'
import { invalidateAuthRequests } from '@/lib/api'

const auth = vi.hoisted(() => ({ role: 'admin' }))
vi.mock('@/features/auth/auth', () => ({
  useAuth: () => ({ session: { user: { id: 'user', role: auth.role }, organization: { id: 'org', timezone: 'UTC', currency: 'USD' } } }),
}))
const invoice: Invoice = {
  id: 'inv', load_id: 'load', load_number: 'LOAD-1', customer_id: 'customer', customer_name: 'Fictional',
  invoice_number: 'INV-1', issue_date: '2026-01-01', due_date: '2026-01-31', amount: '100.00', currency: 'USD',
  is_disputed: false, is_void: false, notes: null, total_paid: '0.00', outstanding_balance: '100.00',
  payment_status: 'unpaid', is_overdue: true,
}
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
function setup(path = '/invoices', record = invoice) {
  const calls: { url: string; init?: RequestInit }[] = []
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input); calls.push({ url, init })
    if (init?.method === 'POST' || init?.method === 'PATCH') return json(record)
    if (url.includes('/loads?')) return json({ items: [{ id: 'load', load_number: 'LOAD-1', customer_id: 'customer', freight_rate: '100.00', additional_charges: '0.00', total_revenue: '100.00' }], total: 1 })
    if (url.includes('/customers?')) return json({ items: [{ id: 'customer', company_name: 'Fictional' }], total: 1 })
    if (url.includes('/payments?')) return json({ items: [], total: 0 })
    if (url.includes('/invoices?')) return json({ items: [record], total: 21 })
    if (url.endsWith('/invoices/inv')) return json(record)
    return json({}, 404)
  })
  vi.stubGlobal('fetch', fetchMock)
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const invalidation = vi.spyOn(client, 'invalidateQueries')
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}><Routes>
    <Route path="/invoices" element={<Invoices />} /><Route path="/invoices/:id" element={<InvoiceDetail />} />
  </Routes></MemoryRouter></QueryClientProvider>)
  return { calls, fetchMock, invalidation }
}
afterEach(() => { localStorage.clear(); auth.role = 'admin'; Reflect.deleteProperty(navigator, 'locks'); vi.unstubAllGlobals(); vi.restoreAllMocks() })

it('lists invoices with filters and paginated requests', async () => {
  const { calls } = setup()
  expect(await screen.findByText('INV-1')).toBeInTheDocument()
  await userEvent.selectOptions(screen.getByLabelText('Payment status'), 'partially_paid')
  await userEvent.selectOptions(screen.getByLabelText('Void'), 'false')
  await userEvent.click(screen.getByRole('button', { name: 'Next' }))
  await waitFor(() => expect(calls.some(call => call.url.includes('payment_status=partially_paid') && call.url.includes('void=false') && call.url.includes('offset=20'))).toBe(true))
})
it('creates a partial invoice using a delivered load and string amount', async () => {
  const { calls, invalidation } = setup()
  await userEvent.click(screen.getByRole('button', { name: 'Create invoice' }))
  await userEvent.selectOptions(await screen.findByLabelText(/Delivered load/), 'load')
  expect(screen.getByText(/Customer: Fictional/)).toBeInTheDocument()
  await userEvent.type(screen.getByLabelText(/Invoice number/), 'PARTIAL')
  await userEvent.type(screen.getByLabelText(/^Amount/), '40.25')
  await userEvent.click(screen.getByRole('button', { name: 'Save invoice' }))
  await waitFor(() => expect(calls.some(call => call.init?.method === 'POST')).toBe(true))
  const body = JSON.parse(String(calls.find(call => call.init?.method === 'POST')?.init?.body))
  expect(body).toMatchObject({ load_id: 'load', amount: '40.25', currency: 'USD' })
  await waitFor(() => expect(invalidation).toHaveBeenCalledWith({ queryKey: ['receivables', 'org:user'] }, { throwOnError: true }))
})
it('restricts employee actions while allowing invoice creation', async () => {
  auth.role = 'employee'; setup('/invoices/inv')
  await screen.findByRole('heading', { name: 'INV-1' })
  expect(screen.queryByRole('button', { name: 'Record payment' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Edit invoice' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Void invoice' })).not.toBeInTheDocument()
})
it('protects paid invoice fields and voiding', async () => {
  setup('/invoices/inv', { ...invoice, total_paid: '40.00', outstanding_balance: '60.00', payment_status: 'partially_paid' })
  await userEvent.click(await screen.findByRole('button', { name: 'Edit invoice' }))
  expect(screen.getByLabelText(/Invoice number/)).toHaveAttribute('readonly')
  expect(screen.getByLabelText(/^Amount/)).toHaveAttribute('readonly')
  expect(screen.queryByRole('button', { name: 'Void invoice' })).not.toBeInTheDocument()
})
it('confirms voiding and invalidates invoice and dashboard data', async () => {
  vi.spyOn(window, 'confirm').mockReturnValue(true)
  const { calls, invalidation } = setup('/invoices/inv')
  await userEvent.click(await screen.findByRole('button', { name: 'Void invoice' }))
  await waitFor(() => expect(calls.some(call => call.url.endsWith('/void') && call.init?.method === 'POST')).toBe(true))
  await waitFor(() => expect(invalidation).toHaveBeenCalledWith({ queryKey: ['invoices', 'org:user'] }, { throwOnError: true }))
})
it('shows a billing conflict rather than treating it as success', async () => {
  const { fetchMock } = setup()
  const original = fetchMock.getMockImplementation()!
  fetchMock.mockImplementation(async (input, init) => init?.method === 'POST' ? json({}, 409) : original(input, init))
  await userEvent.click(screen.getByRole('button', { name: 'Create invoice' }))
  await userEvent.selectOptions(await screen.findByLabelText(/Delivered load/), 'load')
  await userEvent.type(screen.getByLabelText(/Invoice number/), 'OVER')
  await userEvent.type(screen.getByLabelText(/^Amount/), '200')
  await userEvent.click(screen.getByRole('button', { name: 'Save invoice' }))
  expect(await screen.findByText(/Invoice conflict:/)).toBeInTheDocument()
})
it('reports overpayment conflicts and permits correction', async () => {
  const { fetchMock } = setup('/invoices/inv')
  const original = fetchMock.getMockImplementation()!
  fetchMock.mockImplementation(async (input, init) => String(input).endsWith('/payments') && init?.method === 'POST'
    ? json({}, 409) : original(input, init))
  await userEvent.click(await screen.findByRole('button', { name: 'Record payment' }))
  await userEvent.type(screen.getByLabelText(/Payment amount/), '200')
  await userEvent.click(screen.getByRole('button', { name: 'Record payment' }))
  expect(await screen.findByText(/Payment conflict/)).toBeInTheDocument()
  expect(screen.getByLabelText(/Payment amount/)).toBeInTheDocument()
})
it('retries an uncertain payment with the exact original payload and key', async () => {
  const { fetchMock, calls, invalidation } = setup('/invoices/inv')
  const original = fetchMock.getMockImplementation()!
  const bodies: string[] = []
  fetchMock.mockImplementation(async (input, init) => {
    if (String(input).endsWith('/payments') && init?.method === 'POST') {
      bodies.push(String(init.body))
      if (bodies.length === 1) throw new Error('connection lost')
      return json({ id: 'payment' })
    }
    return original(input, init)
  })
  await userEvent.click(await screen.findByRole('button', { name: 'Record payment' }))
  await userEvent.type(screen.getByLabelText(/Payment amount/), '20.00')
  await userEvent.click(screen.getByRole('button', { name: 'Record payment' }))
  expect((await screen.findAllByText(/outcome is uncertain/i)).length).toBeGreaterThan(0)
  expect(screen.queryByLabelText(/Payment amount/)).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Retry the same payment' }))
  await waitFor(() => expect(bodies).toHaveLength(2))
  expect(bodies[1]).toBe(bodies[0])
  expect(JSON.parse(bodies[0]).idempotency_key).toMatch(/^[a-f0-9-]{36}$/)
  expect(calls.filter(call => call.init?.method === 'POST')).toHaveLength(0)
  await waitFor(() => expect(invalidation).toHaveBeenCalledWith({ queryKey: ['summary', 'org:user'] }, { throwOnError: true }))
})
it('blocks duplicate submissions while a payment request is pending', async () => {
  const { fetchMock } = setup('/invoices/inv')
  const original = fetchMock.getMockImplementation()!
  let resolve!: (response: Response) => void
  let count = 0
  fetchMock.mockImplementation(async (input, init) => {
    if (String(input).endsWith('/payments') && init?.method === 'POST') {
      count++; return new Promise<Response>(done => { resolve = done })
    }
    return original(input, init)
  })
  await userEvent.click(await screen.findByRole('button', { name: 'Record payment' }))
  await userEvent.type(screen.getByLabelText(/Payment amount/), '20')
  const submit = screen.getByRole('button', { name: 'Record payment' })
  await userEvent.dblClick(submit)
  expect(count).toBe(1)
  resolve(json({ id: 'payment' }))
  expect(await screen.findByText('Payment recorded.')).toBeInTheDocument()
})
it('does not submit a payment while another tab holds its lock', async () => {
  const requestLock = vi.fn(async (_key: string, _options: { ifAvailable: boolean }, callback: (lock: null) => unknown) => callback(null))
  Object.defineProperty(navigator, 'locks', { configurable: true, value: { request: requestLock } })
  const { calls } = setup('/invoices/inv')
  await userEvent.click(await screen.findByRole('button', { name: 'Record payment' }))
  await userEvent.type(screen.getByLabelText(/Payment amount/), '20')
  await userEvent.click(screen.getByRole('button', { name: 'Record payment' }))
  expect(await screen.findByText('Another tab is processing this payment. Please wait.')).toBeInTheDocument()
  expect(requestLock).toHaveBeenCalledWith('vibetech:pending-payment:org:inv', { ifAvailable: true }, expect.any(Function))
  expect(calls.some(call => call.init?.method === 'POST')).toBe(false)
})
it('reports a committed payment separately from a failed refresh', async () => {
  const { invalidation } = setup('/invoices/inv')
  invalidation.mockRejectedValueOnce(new Error('refresh failed'))
  await userEvent.click(await screen.findByRole('button', { name: 'Record payment' }))
  await userEvent.type(screen.getByLabelText(/Payment amount/), '20')
  await userEvent.click(screen.getByRole('button', { name: 'Record payment' }))
  expect(await screen.findByText(/Payment recorded, but the display could not be refreshed/)).toBeInTheDocument()
  expect(localStorage.getItem('vibetech:pending-payment:org:inv')).toBeNull()
})
it('rejects future payment dates without submitting', async () => {
  const { calls } = setup('/invoices/inv')
  await userEvent.click(await screen.findByRole('button', { name: 'Record payment' }))
  await userEvent.type(screen.getByLabelText(/Payment amount/), '10')
  await userEvent.clear(screen.getByLabelText(/Payment date/))
  await userEvent.type(screen.getByLabelText(/Payment date/), '2099-01-01')
  await userEvent.click(screen.getByRole('button', { name: 'Record payment' }))
  expect(await screen.findByText('Payment date cannot be in the future.')).toBeInTheDocument()
  expect(calls.some(call => call.init?.method === 'POST')).toBe(false)
})
it('requires explicit reconciliation when a pending marker survives a refresh', async () => {
  localStorage.setItem('vibetech:pending-payment:org:inv', 'pending')
  vi.spyOn(window, 'confirm').mockReturnValue(true)
  setup('/invoices/inv')
  await userEvent.click(await screen.findByRole('button', { name: 'Resolve uncertain payment' }))
  expect(screen.getByText(/cannot be retried after a page refresh/)).toBeInTheDocument()
  expect(screen.queryByLabelText(/Payment amount/)).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Refresh payment history for review' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Confirm reconciliation' }))
  expect(screen.getByLabelText(/Payment amount/)).toBeInTheDocument()
  expect(localStorage.getItem('vibetech:pending-payment:org:inv')).toBeNull()
})
it('ignores a payment response after an authentication change', async () => {
  const { fetchMock, invalidation } = setup('/invoices/inv')
  const original = fetchMock.getMockImplementation()!
  let resolve!: (response: Response) => void
  fetchMock.mockImplementation(async (input, init) => String(input).endsWith('/payments') && init?.method === 'POST'
    ? new Promise<Response>(done => { resolve = done }) : original(input, init))
  await userEvent.click(await screen.findByRole('button', { name: 'Record payment' }))
  await userEvent.type(screen.getByLabelText(/Payment amount/), '10')
  await userEvent.click(screen.getByRole('button', { name: 'Record payment' }))
  invalidateAuthRequests()
  resolve(json({ id: 'payment' }))
  expect(await screen.findByText(/cannot be retried after a page refresh/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Retry the same payment' })).not.toBeInTheDocument()
  expect(localStorage.getItem('vibetech:pending-payment:org:inv')).toBe('pending')
  expect(invalidation).not.toHaveBeenCalled()
})
