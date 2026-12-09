import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthProvider, useAuth } from '@/features/auth/auth'
import { api } from '@/lib/api'

const session = (role: 'admin' | 'employee') => ({
  user: { id: role, organization_id: 'org', first_name: role, last_name: 'User', email: `${role}@example.test`, role, is_active: true },
  organization: { id: 'org', name: 'Fictional', timezone: 'UTC', currency: 'USD' },
})
const response = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } })

function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>(done => { resolve = done })
  return { promise, resolve }
}

class TestChannel {
  static latest: TestChannel
  onmessage: (() => void) | null = null
  postMessage = vi.fn()
  constructor() { TestChannel.latest = this }
  close() {}
  receive() { this.onmessage?.() }
}

function Probe() {
  const auth = useAuth()
  const [error, setError] = useState('')
  const data = useQuery({
    queryKey: ['private', auth.session?.user.id],
    queryFn: ({ signal }) => api.summary('', signal),
    enabled: auth.state === 'authenticated',
    retry: false,
  })
  return <>
    <div data-testid="state">{auth.state}:{auth.session?.user.id ?? '-'}</div>
    <div data-testid="data">{data.data?.operational?.booked_loads ?? '-'}</div>
    <div role="alert">{error}</div>
    <button onClick={() => { void auth.login('employee@example.test', 'fictional').catch(() => setError('login failed')) }}>Login employee</button>
    <button onClick={() => { void auth.logout().catch(() => setError('logout failed')) }}>Logout</button>
  </>
}

function setup(fetchMock: typeof fetch) {
  vi.stubGlobal('fetch', fetchMock)
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(<QueryClientProvider client={client}><AuthProvider><Probe /></AuthProvider></QueryClientProvider>)
  return client
}

beforeEach(() => {
  vi.stubGlobal('BroadcastChannel', TestChannel)
})
afterEach(() => {
  vi.unstubAllGlobals()
})

describe('authentication identity races', () => {
  it.each([200, 401])('ignores a stale session verification returning %s after login', async status => {
    const old = deferred<Response>()
    let verificationSignal: AbortSignal | undefined
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.endsWith('/auth/me')) { verificationSignal = init?.signal ?? undefined; return old.promise }
      if (url.endsWith('/auth/login')) return response(session('employee'))
      return response({ operational: { booked_loads: 2 } })
    })
    setup(fetchMock)
    await userEvent.click(screen.getByRole('button', { name: 'Login employee' }))
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('authenticated:employee'))
    expect(verificationSignal?.aborted).toBe(true)
    await act(async () => old.resolve(response(session('admin'), status)))
    expect(screen.getByTestId('state')).toHaveTextContent('authenticated:employee')
  })

  it.each([200, 401])('cancels old queries and ignores a late %s after an identity switch', async status => {
    const old = deferred<Response>()
    let oldSignal: AbortSignal | undefined
    let calls = 0
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.endsWith('/auth/me')) return response(session('admin'))
      if (url.endsWith('/auth/login')) return response(session('employee'))
      calls += 1
      if (calls === 1) { oldSignal = init?.signal ?? undefined; return old.promise }
      return response({ operational: { booked_loads: 2 } })
    })
    const client = setup(fetchMock)
    await waitFor(() => expect(calls).toBe(1))
    await userEvent.click(screen.getByRole('button', { name: 'Login employee' }))
    await waitFor(() => expect(screen.getByTestId('data')).toHaveTextContent('2'))
    expect(oldSignal?.aborted).toBe(true)
    await act(async () => old.resolve(response({ operational: { booked_loads: 999 } }, status)))
    expect(screen.getByTestId('state')).toHaveTextContent('authenticated:employee')
    expect(client.getQueryData(['private', 'admin'])).toBeUndefined()
    expect(client.getQueryData(['private', 'employee'])).toBeDefined()
  })

  it('reverifies the cookie when an overlapping login completes after a cross-tab change', async () => {
    const login = deferred<Response>()
    let current: 'admin' | 'employee' = 'admin'
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/auth/me')) return response(session(current))
      if (url.endsWith('/auth/login')) return login.promise
      return response({ operational: { booked_loads: current === 'admin' ? 1 : 2 } })
    })
    setup(fetchMock)
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('authenticated:admin'))
    await userEvent.click(screen.getByRole('button', { name: 'Login employee' }))
    act(() => TestChannel.latest.receive())
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('authenticated:admin'))
    current = 'employee'
    await act(async () => login.resolve(response(session('employee'))))
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('authenticated:employee'))
    expect(TestChannel.latest.postMessage).toHaveBeenCalledWith('changed')
  })

  it('reverifies the cookie when an overlapping logout completes after a cross-tab change', async () => {
    const logout = deferred<Response>()
    let current: 'admin' | 'employee' | null = 'admin'
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/auth/me')) return current ? response(session(current)) : response({}, 401)
      if (url.endsWith('/auth/logout')) return logout.promise
      return response({ operational: { booked_loads: 1 } })
    })
    setup(fetchMock)
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('authenticated:admin'))
    await userEvent.click(screen.getByRole('button', { name: 'Logout' }))
    current = 'employee'
    act(() => TestChannel.latest.receive())
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('authenticated:employee'))
    current = null
    await act(async () => logout.resolve(response({ message: 'ok' })))
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('anonymous:-'))
    expect(TestChannel.latest.postMessage).toHaveBeenCalledWith('changed')
  })

  it('ignores a previous session 401 while a new login is pending', async () => {
    const old = deferred<Response>()
    const login = deferred<Response>()
    let calls = 0
    let oldSignal: AbortSignal | undefined
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.endsWith('/auth/me')) return response(session('admin'))
      if (url.endsWith('/auth/login')) return login.promise
      calls += 1
      if (calls === 1) { oldSignal = init?.signal ?? undefined; return old.promise }
      return response({ operational: { booked_loads: 2 } })
    })
    setup(fetchMock)
    await waitFor(() => expect(calls).toBe(1))
    await userEvent.click(screen.getByRole('button', { name: 'Login employee' }))
    expect(oldSignal?.aborted).toBe(true)
    await act(async () => old.resolve(response({}, 401)))
    expect(screen.getByTestId('state')).toHaveTextContent('authenticated:admin')
    await act(async () => login.resolve(response(session('employee'))))
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('authenticated:employee'))
  })

  it('reverifies and clears cached data on cross-tab login and logout', async () => {
    let current: 'admin' | 'employee' | null = 'admin'
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/auth/me')) return current ? response(session(current)) : response({}, 401)
      return response({ operational: { booked_loads: current === 'admin' ? 1 : 2 } })
    })
    const client = setup(fetchMock)
    await waitFor(() => expect(screen.getByTestId('data')).toHaveTextContent('1'))
    current = 'employee'
    act(() => TestChannel.latest.receive())
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('authenticated:employee'))
    await waitFor(() => expect(screen.getByTestId('data')).toHaveTextContent('2'))
    expect(client.getQueryData(['private', 'admin'])).toBeUndefined()
    current = null
    act(() => TestChannel.latest.receive())
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('anonymous:-'))
    expect(client.getQueryCache().getAll().filter(query => query.state.data !== undefined)).toHaveLength(0)
  })

  it.each([401, 500])('retains the session and reports failed logout (%s)', async status => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/auth/me')) return response(session('admin'))
      if (url.endsWith('/auth/logout')) return response({}, status)
      return response({ operational: { booked_loads: 1 } })
    })
    setup(fetchMock)
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('authenticated:admin'))
    await userEvent.click(screen.getByRole('button', { name: 'Logout' }))
    expect(await screen.findByText('logout failed')).toBeInTheDocument()
    expect(screen.getByTestId('state')).toHaveTextContent('authenticated:admin')
    expect(TestChannel.latest.postMessage).not.toHaveBeenCalled()
  })

  it('clears a revoked session when focus triggers verification', async () => {
    let revoked = false
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/auth/me')) return revoked ? response({}, 401) : response(session('admin'))
      return response({ operational: { booked_loads: 1 } })
    })
    const client = setup(fetchMock)
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('authenticated:admin'))
    revoked = true
    act(() => window.dispatchEvent(new Event('focus')))
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('anonymous:-'))
    expect(client.getQueryCache().getAll().filter(query => query.state.data !== undefined)).toHaveLength(0)
    expect(TestChannel.latest.postMessage).toHaveBeenCalledWith('changed')
  })

  it('ignores a stale focus verification after login changes identity', async () => {
    const old = deferred<Response>()
    let meCount = 0
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/auth/me')) return ++meCount === 1 ? response(session('admin')) : old.promise
      if (url.endsWith('/auth/login')) return response(session('employee'))
      return response({ operational: { booked_loads: 1 } })
    })
    setup(fetchMock)
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('authenticated:admin'))
    act(() => window.dispatchEvent(new Event('focus')))
    await userEvent.click(screen.getByRole('button', { name: 'Login employee' }))
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('authenticated:employee'))
    await act(async () => old.resolve(response({}, 401)))
    expect(screen.getByTestId('state')).toHaveTextContent('authenticated:employee')
  })
})
