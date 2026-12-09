import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Settings } from '@/features/settings/Settings'
import { Team } from '@/features/settings/Team'
import { ThemeProvider } from '@/providers/theme'

let role = 'admin'
const refresh = vi.fn(async () => {})
const reverify = vi.fn()
vi.mock('@/features/auth/auth', () => ({
  useAuth: () => ({ session: { user: { id: role, role }, organization: { id: 'org', name: 'Fictional' } }, refresh, reverify }),
}))
const org = { id: 'org', name: 'Fictional', legal_name: null, email: null, phone: null, address: null, usdot_number: null, mc_number: null, timezone: 'UTC', currency: 'USD' }
const person = { id: 'employee', organization_id: 'org', first_name: 'Sample', last_name: 'Person', email: 'person@example.com', role: 'employee', is_active: true,
  created_at: '2026-01-01T00:00:00Z', last_login_at: null }
const admin = { ...person, id: 'admin', first_name: 'Admin', role: 'admin', email: 'admin@example.com' }
function response(data: unknown, status = 200) { return new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } }) }
function setup(component: 'settings' | 'team', handler?: (url: string, init?: RequestInit) => Response | Promise<Response>) {
  const calls: { url: string; init?: RequestInit }[] = []
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input); calls.push({ url, init })
    if (handler) return handler(url, init)
    if (url.endsWith('/organization')) return response(org)
    if (url.endsWith('/account/change-password')) return response({ message: 'ok' })
    if (url.endsWith('/account')) return response(person)
    if (url.includes('/users?')) return response({ items: [admin, person], total: 2, limit: 10, offset: 0 })
    return response(person)
  }))
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const view = render(<QueryClientProvider client={client}><ThemeProvider><MemoryRouter>{component === 'settings' ? <Settings /> : <Team />}</MemoryRouter></ThemeProvider></QueryClientProvider>)
  return { calls, view, client }
}
function set(label: string, value: string) { fireEvent.change(screen.getByLabelText(label), { target: { value } }) }
afterEach(() => { role = 'admin'; refresh.mockClear(); reverify.mockClear(); vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('settings and user management', () => {
  it('validates company timezone, saves allowed fields and refreshes the session', async () => {
    const { calls } = setup('settings')
    await screen.findByLabelText('Organization timezone')
    set('Organization timezone', 'Invalid/Timezone')
    await userEvent.click(screen.getByRole('button', { name: 'Save company' }))
    expect(await screen.findByText('Enter a valid IANA timezone.')).toBeInTheDocument()
    set('Organization timezone', 'America/Chicago'); set('Phone number', 'not a phone')
    await userEvent.click(screen.getByRole('button', { name: 'Save company' }))
    expect(await screen.findByText('Enter a valid phone number.')).toBeInTheDocument()
    set('Phone number', '+1 (555) 123-4567'); set('Company name', 'Updated')
    await userEvent.click(screen.getByRole('button', { name: 'Save company' }))
    expect(await screen.findByText('Company settings saved.')).toBeInTheDocument()
    const body = JSON.parse(String(calls.find(call => call.init?.method === 'PATCH')?.init?.body))
    expect(body).toMatchObject({ name: 'Updated', timezone: 'America/Chicago' })
    expect(body).not.toHaveProperty('currency')
    expect(refresh).toHaveBeenCalledOnce()
  })

  it('allows employee account settings but not team queries or company edits', async () => {
    role = 'employee'
    const { calls } = setup('settings')
    expect(await screen.findByLabelText('Company name')).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Save company' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Manage team' })).not.toBeInTheDocument()
    expect(calls.some(call => call.url.includes('/users'))).toBe(false)
  })

  it('updates personal names and validates password confirmation before revoking sessions', async () => {
    const { calls } = setup('settings')
    const first = await screen.findByLabelText('First name')
    fireEvent.change(first, { target: { value: 'Updated' } })
    await userEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    expect(await screen.findByText('Personal profile saved.')).toBeInTheDocument()
    set('Current password', 'CurrentPassword123')
    set('New password', 'NewPassword12345')
    set('Confirm new password', 'different')
    await userEvent.click(screen.getByRole('button', { name: 'Change password' }))
    expect(await screen.findByText('Passwords do not match.')).toBeInTheDocument()
    set('Confirm new password', 'NewPassword12345')
    await userEvent.click(screen.getByRole('button', { name: 'Change password' }))
    await waitFor(() => expect(reverify).toHaveBeenCalledOnce())
    const payload = JSON.parse(String(calls.find(call => call.url.endsWith('/change-password'))?.init?.body))
    expect(payload).toEqual({ current_password: 'CurrentPassword123', new_password: 'NewPassword12345' })
    expect(screen.getByLabelText('Current password')).toHaveValue('')
  })

  it('creates users with confirmation and retains input on duplicate conflict', async () => {
    const { calls } = setup('team', (url, init) => url.includes('/users?') ? response({ items: [admin, person], total: 2 }) :
      init?.method === 'POST' ? response({}, 409) : response(person))
    await userEvent.click(await screen.findByRole('button', { name: 'Create user' }))
    set('First name', 'New'); set('Last name', 'User'); set('Email address', 'new@example.com')
    set('Initial password', '123456789012'); set('Confirm initial password', 'different')
    await userEvent.click(screen.getByRole('button', { name: 'Save user' }))
    expect(await screen.findByText('Passwords do not match.')).toBeInTheDocument()
    set('Confirm initial password', '123456789012')
    await userEvent.click(screen.getByRole('button', { name: 'Save user' }))
    expect(await screen.findByText(/conflicts with an existing account/)).toBeInTheDocument()
    expect(screen.getByLabelText('First name')).toHaveValue('New')
    expect(calls.filter(call => call.init?.method === 'POST')).toHaveLength(1)
  })

  it('requires confirmation for role changes and prevents self-demotion', async () => {
    const { calls } = setup('team')
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
    await userEvent.click(await screen.findByRole('button', { name: 'Edit Sample Person' }))
    fireEvent.change(screen.getByLabelText('User role'), { target: { value: 'admin' } })
    await userEvent.click(screen.getByRole('button', { name: 'Save user' }))
    await waitFor(() => expect(calls.some(call => call.init?.method === 'PATCH')).toBe(true))
    expect(JSON.parse(String(calls.find(call => call.init?.method === 'PATCH')?.init?.body))).toEqual({ role: 'admin' })
    expect(confirm).toHaveBeenCalledOnce()
    await userEvent.click(screen.getByRole('button', { name: 'Edit Admin Person' }))
    expect(screen.getByText('You cannot demote or deactivate your own account.')).toBeInTheDocument()
    expect(screen.getByLabelText('User role')).toHaveAttribute('readonly')
  })

  it('searches and filters team and confirms administrator password reset', async () => {
    const { calls } = setup('team')
    await screen.findByRole('button', { name: 'Reset password for Sample Person' })
    set('Search users', 'Sample')
    fireEvent.change(screen.getByLabelText('Filter role'), { target: { value: 'employee' } })
    await waitFor(() => expect(calls.some(call => call.url.includes('role=employee') && call.url.includes('search=Sample'))).toBe(true))
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    await userEvent.click(await screen.findByRole('button', { name: 'Reset password for Sample Person' }))
    set('Administrator password', 'AdminPassword123')
    set('New user password', 'NewPassword12345'); set('Confirm user password', 'NewPassword12345')
    await userEvent.click(screen.getByRole('button', { name: 'Reset user password' }))
    await waitFor(() => expect(calls.some(call => call.url.endsWith('/reset-password'))).toBe(true))
  })

  it('confirms deactivation and paginates without resending unrelated fields', async () => {
    const { calls } = setup('team', (url, init) => {
      if (init?.method === 'PATCH') return response({ ...person, is_active: false })
      if (url.includes('/users?')) return response({ items: [person], total: 11 })
      return response(person)
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Edit Sample Person' }))
    await userEvent.click(screen.getByLabelText('Active account'))
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    await userEvent.click(screen.getByRole('button', { name: 'Save user' }))
    await waitFor(() => expect(calls.some(call => call.init?.method === 'PATCH')).toBe(true))
    expect(JSON.parse(String(calls.find(call => call.init?.method === 'PATCH')?.init?.body))).toEqual({ is_active: false })
    await userEvent.click(await screen.findByRole('button', { name: 'Next' }))
    await waitFor(() => expect(calls.some(call => call.url.includes('offset=10'))).toBe(true))
  })

  it('prevents duplicate submissions while a request is pending', async () => {
    let resolve!: (value: Response) => void
    const { calls } = setup('settings', (url, init) => {
      if (init?.method === 'PATCH') return new Promise<Response>(r => { resolve = r })
      if (url.endsWith('/organization')) return response(org)
      return response(person)
    })
    await screen.findByLabelText('Company name')
    const button = screen.getByRole('button', { name: 'Save company' })
    await userEvent.click(button)
    expect(await screen.findByRole('button', { name: 'Saving...' })).toBeDisabled()
    expect(calls.filter(call => call.init?.method === 'PATCH')).toHaveLength(1)
    await act(async () => resolve(response(org)))
  })

  it('clears sensitive forms when identity changes', async () => {
    const { view, client } = setup('settings')
    await screen.findByLabelText('Current password')
    set('Current password', 'fictional-secret')
    role = 'employee'
    view.rerender(<QueryClientProvider client={client}><ThemeProvider><MemoryRouter><Settings /></MemoryRouter></ThemeProvider></QueryClientProvider>)
    expect(screen.getByLabelText('Current password')).toHaveValue('')
    expect(within(screen.getByRole('heading', { name: 'Change password' }).parentElement!).getByLabelText('New password')).toHaveValue('')
  })
})
