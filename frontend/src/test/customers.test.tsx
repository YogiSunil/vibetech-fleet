import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Customers } from '@/features/customers/Customers'

vi.mock('@/features/auth/auth', () => ({
  useAuth: () => ({ session: { user: { id: 'employee' }, organization: { id: 'org' } } }),
}))

const customer = {
  id: 'customer-1', company_name: 'Fictional Broker', customer_type: 'broker',
  mc_number: '123', usdot_number: null, contact_name: 'Sample Person',
  email: 'fictional@example.test', phone: null, billing_address: null,
  payment_terms_days: 30, notes: 'Keep this', is_active: true,
}

function setup(state: 'normal' | 'empty' | 'error' | 'loading' = 'normal') {
  const calls: { url: string; init?: RequestInit }[] = []
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    calls.push({ url, init })
    const response = (data: unknown, status = 200) =>
      new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } })
    if (init?.method === 'PATCH' || init?.method === 'POST') return response(customer)
    if (url.endsWith('/customers/customer-1')) return response(customer)
    if (url.includes('/customers?')) {
      if (state === 'loading') return new Promise<Response>(() => {})
      if (state === 'error') return response({}, 500)
      return state === 'empty' ? response({ items: [], total: 0 }) : response({ items: [customer], total: 21 })
    }
    return response({}, 404)
  })
  vi.stubGlobal('fetch', fetchMock)
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(<QueryClientProvider client={client}><Customers /></QueryClientProvider>)
  return { calls, fetchMock }
}

afterEach(() => vi.unstubAllGlobals())

describe('customer management', () => {
  it('shows loading while customer data is pending', () => {
    setup('loading')
    expect(screen.getByRole('status', { name: 'Loading customers' })).toBeInTheDocument()
  })

  it('shows an empty state for an empty list', async () => {
    setup('empty')
    expect(await screen.findByText('No customers found.')).toBeInTheDocument()
  })

  it('shows an error and retry control when the list cannot load', async () => {
    setup('error')
    expect(await screen.findByText('Customers are unavailable.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /retry/i })).toBeInTheDocument()
  })

  it('lets an employee clear an optional field while leaving omitted fields unchanged', async () => {
    const { calls } = setup()
    await userEvent.click(await screen.findByRole('button', { name: /edit fictional broker/i }))
    const email = await screen.findByLabelText('Email')
    await userEvent.clear(email)
    await userEvent.click(screen.getByRole('button', { name: 'Save customer' }))
    await waitFor(() => expect(calls.some(call => call.init?.method === 'PATCH')).toBe(true))
    const patch = calls.find(call => call.init?.method === 'PATCH')
    expect(patch?.url).toContain('/customers/customer-1')
    expect(JSON.parse(String(patch?.init?.body))).toEqual({ email: null })
    expect(calls.some(call => call.url.endsWith('/customers/customer-1'))).toBe(true)
  })

  it('sends backend-supported search, type, status and pagination filters', async () => {
    const { calls } = setup()
    await screen.findByText('Fictional Broker')
    await userEvent.type(screen.getByLabelText('Search'), 'Broker')
    await userEvent.selectOptions(screen.getByLabelText('Type'), 'broker')
    await userEvent.selectOptions(screen.getByLabelText('Status'), 'false')
    await waitFor(() => expect(calls.some(call => {
      const url = new URL(call.url, 'http://localhost')
      return url.searchParams.get('search') === 'Broker' &&
        url.searchParams.get('customer_type') === 'broker' &&
        url.searchParams.get('is_active') === 'false'
    })).toBe(true))
    await userEvent.click(screen.getByRole('button', { name: 'Next' }))
    await waitFor(() => expect(calls.some(call => new URL(call.url, 'http://localhost').searchParams.get('offset') === '20')).toBe(true))
  })

  it('validates required fields before creating a customer', async () => {
    const { calls } = setup()
    await screen.findByText('Fictional Broker')
    await userEvent.click(screen.getByRole('button', { name: 'Add customer' }))
    await userEvent.click(screen.getByRole('button', { name: 'Save customer' }))
    expect(await screen.findByText('Enter a company name.')).toBeInTheDocument()
    expect(calls.some(call => call.init?.method === 'POST')).toBe(false)
  })

  it('creates a customer with optional blanks and zero-day terms', async () => {
    const { calls } = setup()
    await screen.findByText('Fictional Broker')
    await userEvent.click(screen.getByRole('button', { name: 'Add customer' }))
    await userEvent.type(screen.getByLabelText(/^Company name/), 'New Broker')
    const terms = screen.getByLabelText(/^Payment terms \(days\)/)
    await userEvent.clear(terms)
    await userEvent.type(terms, '0')
    await userEvent.click(screen.getByRole('button', { name: 'Save customer' }))
    expect(await screen.findByText('Customer created.')).toBeInTheDocument()
    const post = calls.find(call => call.init?.method === 'POST')
    expect(JSON.parse(String(post?.init?.body))).toMatchObject({
      company_name: 'New Broker', customer_type: 'broker', payment_terms_days: 0,
      email: null, notes: null, is_active: true,
    })
  })

  it('can deactivate a customer without sending unrelated fields', async () => {
    const { calls } = setup()
    await userEvent.click(await screen.findByRole('button', { name: /edit fictional broker/i }))
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Active customer' }))
    await userEvent.click(screen.getByRole('button', { name: 'Save customer' }))
    expect(await screen.findByText('Customer updated.')).toBeInTheDocument()
    const patch = calls.find(call => call.init?.method === 'PATCH')
    expect(JSON.parse(String(patch?.init?.body))).toEqual({ is_active: false })
  })

  it('does not expose raw server errors', async () => {
    const { fetchMock } = setup()
    const original = fetchMock.getMockImplementation()!
    fetchMock.mockImplementation(async (input, init) => init?.method === 'PATCH'
      ? new Response(JSON.stringify({ detail: 'secret database details' }), { status: 500 })
      : original(input, init))
    await userEvent.click(await screen.findByRole('button', { name: /edit fictional broker/i }))
    await userEvent.clear(await screen.findByLabelText('Email'))
    await userEvent.click(screen.getByRole('button', { name: 'Save customer' }))
    expect(await screen.findByText('The service could not complete your request. Please try again.')).toBeInTheDocument()
    expect(screen.queryByText('secret database details')).not.toBeInTheDocument()
  })
})
