import { zodResolver } from '@hookform/resolvers/zod'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link } from 'react-router-dom'
import { z } from 'zod'
import { Button } from '@/components/ui/button'
import { useAuth } from '@/features/auth/auth'
import { ApiError, request } from '@/lib/api'
import { useAction } from './data'
import type { User, UserPage } from './data'

const userSchema = z.object({
  first_name: z.string().trim().min(1, 'Required.').max(100),
  last_name: z.string().trim().min(1, 'Required.').max(100),
  email: z.string().trim().max(255).email('Enter a valid email address.'),
  role: z.enum(['admin', 'employee']), is_active: z.boolean(),
  password: z.string().max(128), confirm: z.string(),
})
type UserValues = z.infer<typeof userSchema>
const resetSchema = z.object({ admin_password: z.string().min(1, 'Required.').max(128),
  new_password: z.string().min(12, 'Use 12 to 128 characters.').max(128), confirm: z.string() })
  .refine(value => value.new_password === value.confirm, { path: ['confirm'], message: 'Passwords do not match.' })

export function Team() {
  const { session } = useAuth()
  const identity = `${session?.organization.id}:${session?.user.id}`
  return <TeamContent key={identity} identity={identity} actorId={session?.user.id ?? ''} />
}

function TeamContent({ identity, actorId }: { identity: string; actorId: string }) {
  const client = useQueryClient()
  const { session } = useAuth()
  const [search, setSearch] = useState('')
  const [role, setRole] = useState('')
  const [status, setStatus] = useState('')
  const [offset, setOffset] = useState(0)
  const [editing, setEditing] = useState<User | 'create' | null>(null)
  const [resetting, setResetting] = useState<User | null>(null)
  const [notice, setNotice] = useState('')
  const params = new URLSearchParams({ limit: '10', offset: String(offset) })
  if (search.trim()) params.set('search', search.trim())
  if (role) params.set('role', role)
  if (status) params.set('is_active', status)
  const query = useQuery({ queryKey: ['users', identity, params.toString()], queryFn: ({ signal }) => request<UserPage>(`/users?${params}`, { signal }) })
  const saved = () => { setEditing(null); setResetting(null); setNotice('Team changes saved.'); void client.invalidateQueries({ queryKey: ['users', identity] }) }
  const date = (value: string | null) => {
    if (!value) return 'Never'
    try { return new Intl.DateTimeFormat('en-US', { dateStyle: 'medium', timeStyle: 'short', timeZone: session?.organization.timezone ?? 'UTC' }).format(new Date(value)) }
    catch { return 'Unavailable' }
  }
  return <div className="page"><div className="page-heading"><div><span className="eyebrow">ADMINISTRATION</span><h1>Team management</h1>
    <p className="muted">Manage organization accounts and access.</p><Link to="/settings">Back to settings</Link></div>
    <Button onClick={() => { setNotice(''); setEditing('create'); setResetting(null) }}>Create user</Button></div>
    {notice && <p role="status">{notice}</p>}
    {editing && <UserForm key={editing === 'create' ? 'create' : editing.id} user={editing === 'create' ? undefined : editing}
      actorId={actorId} onCancel={() => setEditing(null)} onSaved={saved} />}
    {resetting && <ResetForm key={resetting.id} user={resetting} onCancel={() => setResetting(null)} onSaved={saved} />}
    <div className="panel management-toolbar">
      <label>Search<input aria-label="Search users" value={search} onChange={event => { setSearch(event.target.value); setOffset(0) }} /></label>
      <label>Role<select aria-label="Filter role" value={role} onChange={event => { setRole(event.target.value); setOffset(0) }}><option value="">All roles</option><option value="admin">Admin</option><option value="employee">Employee</option></select></label>
      <label>Status<select aria-label="Filter status" value={status} onChange={event => { setStatus(event.target.value); setOffset(0) }}><option value="">All statuses</option><option value="true">Active</option><option value="false">Inactive</option></select></label>
    </div>
    {query.isLoading && <p role="status">Loading team...</p>}
    {query.isError && <p role="alert">Unable to load team. <Button type="button" onClick={() => void query.refetch()}>Retry</Button></p>}
    {query.data && <div className="panel"><div className="table-scroll"><table><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Last login</th><th>Created</th><th>Actions</th></tr></thead>
      <tbody>{query.data.items.map(user => <tr key={user.id}><td>{user.first_name} {user.last_name}</td><td>{user.email}</td><td>{user.role}</td><td>{user.is_active ? 'Active' : 'Inactive'}</td><td>{date(user.last_login_at)}</td><td>{date(user.created_at)}</td>
        <td><div className="management-actions"><Button type="button" variant="outline" aria-label={`Edit ${user.first_name} ${user.last_name}`} onClick={() => { setNotice(''); setResetting(null); setEditing(user) }}>Edit</Button>
          {user.id !== actorId && <Button type="button" variant="outline" aria-label={`Reset password for ${user.first_name} ${user.last_name}`} onClick={() => { setNotice(''); setEditing(null); setResetting(user) }}>Reset password</Button>}</div></td></tr>)}</tbody></table></div>
      {!query.data.items.length && <p className="rate-empty">No users found.</p>}
      <div className="management-toolbar"><span>{query.data.total} total</span><Button variant="outline" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 10))}>Previous</Button>
        <Button variant="outline" disabled={offset + 10 >= query.data.total} onClick={() => setOffset(offset + 10)}>Next</Button></div>
    </div>}
  </div>
}

function UserForm({ user, actorId, onCancel, onSaved }: { user?: User; actorId: string; onCancel: () => void; onSaved: () => void }) {
  const { refresh } = useAuth()
  const action = useAction()
  const [visible, setVisible] = useState(false)
  const [refreshError, setRefreshError] = useState('')
  const schema = userSchema.superRefine((value, ctx) => {
    if (!user && (value.password.length < 12 || value.password.length > 128))
      ctx.addIssue({ code: 'custom', path: ['password'], message: 'Use 12 to 128 characters.' })
    if (!user && value.password !== value.confirm)
      ctx.addIssue({ code: 'custom', path: ['confirm'], message: 'Passwords do not match.' })
  })
  const { register, handleSubmit, reset, formState: { errors } } = useForm<UserValues>({ resolver: zodResolver(schema),
    defaultValues: { first_name: user?.first_name ?? '', last_name: user?.last_name ?? '', email: user?.email ?? '',
      role: user?.role ?? 'employee', is_active: user?.is_active ?? true, password: '', confirm: '' } })
  async function submit(values: UserValues) {
    if (user && (user.role !== values.role || user.is_active !== values.is_active) &&
      !window.confirm('Change this user’s role or account status? Existing sessions will be revoked.')) return
    const body = user
      ? Object.fromEntries((['first_name', 'last_name', 'email', 'role', 'is_active'] as const)
        .filter(field => values[field] !== user[field]).map(field => [field, values[field]]))
      : { first_name: values.first_name, last_name: values.last_name, email: values.email, role: values.role, password: values.password }
    const result = await action.send<User>(user ? `/users/${user.id}` : '/users', user ? 'PATCH' : 'POST', body)
    if (!result) return
    reset()
    if (user?.id === actorId) {
      try { await refresh() }
      catch (error) {
        if (error instanceof ApiError && error.status === 401) return
        setRefreshError('User saved, but session details could not be refreshed. Reload the page.')
        return
      }
    }
    onSaved()
  }
  const fields = [['first_name', 'First name'], ['last_name', 'Last name'], ['email', 'Email address']] as const
  return <form className="panel management-form" onSubmit={event => void handleSubmit(submit)(event)} noValidate><h2>{user ? 'Edit user' : 'Create user'}</h2>
    <div className="management-fields">{fields.map(([name, label]) => <label key={name}>{label}<input {...register(name)} aria-label={label} aria-invalid={!!errors[name]} />
      {errors[name] && <span className="field-error" role="alert">{errors[name]?.message}</span>}</label>)}
      {user?.id === actorId
        ? <><label>Role<input value="Admin" readOnly aria-label="User role" /></label><p>Active account</p></>
        : <><label>Role<select {...register('role')} aria-label="User role"><option value="employee">Employee</option><option value="admin">Admin</option></select></label>
          {user && <label className="management-checkbox"><input type="checkbox" {...register('is_active')} /> Active account</label>}</>}
      {!user && <>{(['password', 'confirm'] as const).map(field => <label key={field}>{field === 'password' ? 'Initial password' : 'Confirm initial password'}
        <input type={visible ? 'text' : 'password'} autoComplete="new-password" {...register(field)} aria-label={field === 'password' ? 'Initial password' : 'Confirm initial password'} />
        {errors[field] && <span className="field-error" role="alert">{errors[field]?.message}</span>}</label>)}</>}
    </div>
    {user?.id === actorId && <p className="rate-help">You cannot demote or deactivate your own account.</p>}
    {!user && <><p className="rate-help">Use 12 to 128 characters; share credentials securely outside the application.</p><label><input type="checkbox" checked={visible} onChange={event => setVisible(event.target.checked)} /> Show passwords</label></>}
    {action.error && <p role="alert" className="field-error">{action.error}</p>}
    {refreshError && <p role="alert" className="field-error">{refreshError}</p>}
    <div className="management-actions"><Button type="submit" disabled={action.pending}>{action.pending ? 'Saving...' : 'Save user'}</Button><Button type="button" variant="outline" onClick={onCancel}>Cancel</Button></div>
  </form>
}

function ResetForm({ user, onCancel, onSaved }: { user: User; onCancel: () => void; onSaved: () => void }) {
  const action = useAction()
  const [visible, setVisible] = useState(false)
  const { register, handleSubmit, reset, formState: { errors } } = useForm<z.infer<typeof resetSchema>>({ resolver: zodResolver(resetSchema),
    defaultValues: { admin_password: '', new_password: '', confirm: '' } })
  async function submit(value: z.infer<typeof resetSchema>) {
    if (!window.confirm(`Reset the password for ${user.first_name} ${user.last_name}? Existing sessions will be revoked.`)) return
    const result = await action.send<{ message: string }>(`/users/${user.id}/reset-password`, 'POST', { admin_password: value.admin_password, new_password: value.new_password })
    if (!result) return
    reset()
    onSaved()
  }
  const fields = [['admin_password', 'Administrator password'], ['new_password', 'New user password'], ['confirm', 'Confirm user password']] as const
  return <form className="panel management-form" onSubmit={event => void handleSubmit(submit)(event)} noValidate><h2>Reset password for {user.first_name} {user.last_name}</h2>
    <p className="rate-help">Verify your own password and provide a new password of 12 to 128 characters.</p>
    <div className="management-fields">{fields.map(([name, label]) => <label key={name}>{label}<input type={visible ? 'text' : 'password'} autoComplete={name === 'admin_password' ? 'current-password' : 'new-password'} {...register(name)} aria-label={label} />
      {errors[name] && <span className="field-error" role="alert">{errors[name]?.message}</span>}</label>)}</div>
    <label><input type="checkbox" checked={visible} onChange={event => setVisible(event.target.checked)} /> Show passwords</label>
    {action.error && <p role="alert" className="field-error">{action.error}</p>}
    <div className="management-actions"><Button type="submit" disabled={action.pending}>{action.pending ? 'Resetting...' : 'Reset user password'}</Button><Button type="button" variant="outline" onClick={onCancel}>Cancel</Button></div>
  </form>
}
