import { zodResolver } from '@hookform/resolvers/zod'
import { useQuery } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { z } from 'zod'
import { Button } from '@/components/ui/button'
import { useAuth } from '@/features/auth/auth'
import { request } from '@/lib/api'
import { useTheme } from '@/providers/theme'
import { useAction } from './data'
import type { Organization, User } from './data'

const companySchema = z.object({
  name: z.string().trim().min(1, 'Required.').max(200),
  legal_name: z.string().trim().max(255), email: z.string().trim().max(255).refine(value => !value || z.email().safeParse(value).success, 'Enter a valid email address.'),
  phone: z.string().trim().max(30).regex(/^$|^[+0-9(). #xX-]*[0-9][+0-9(). #xX-]*$/, 'Enter a valid phone number.'),
  address: z.string().trim().max(2000),
  usdot_number: z.string().trim().max(20).regex(/^\d*$/, 'Enter digits only.'),
  mc_number: z.string().trim().max(20).regex(/^[A-Za-z0-9-]*$/, 'Enter a valid MC number.'),
  timezone: z.string().trim().min(1, 'Required.').max(50).refine(value => {
    try { new Intl.DateTimeFormat('en-US', { timeZone: value }); return true } catch { return false }
  }, 'Enter a valid IANA timezone.'),
})
type CompanyValues = z.infer<typeof companySchema>
const companyFields: { name: keyof CompanyValues; label: string }[] = [
  { name: 'name', label: 'Company name' }, { name: 'legal_name', label: 'Legal business name' },
  { name: 'email', label: 'Business email' }, { name: 'phone', label: 'Phone number' },
  { name: 'address', label: 'Business address' }, { name: 'usdot_number', label: 'USDOT number' },
  { name: 'mc_number', label: 'MC number' }, { name: 'timezone', label: 'Organization timezone' },
]
const profileSchema = z.object({ first_name: z.string().trim().min(1, 'Required.').max(100), last_name: z.string().trim().min(1, 'Required.').max(100) })
const passwordSchema = z.object({
  current_password: z.string().min(1, 'Required.').max(128), new_password: z.string().min(12, 'Use 12 to 128 characters.').max(128),
  confirm: z.string(),
}).refine(value => value.new_password === value.confirm, { path: ['confirm'], message: 'Passwords do not match.' })

export function Settings() {
  const { session } = useAuth()
  const identity = `${session?.organization.id}:${session?.user.id}`
  return <SettingsContent key={identity} identity={identity} />
}

function SettingsContent({ identity }: { identity: string }) {
  const { session } = useAuth()
  const { theme, setTheme } = useTheme()
  const org = useQuery({ queryKey: ['organization', identity], queryFn: ({ signal }) => request<Organization>('/organization', { signal }) })
  const account = useQuery({ queryKey: ['account', identity], queryFn: ({ signal }) => request<User>('/account', { signal }) })
  return <div className="page">
    <div className="page-heading"><div><span className="eyebrow">ACCOUNT</span><h1>Settings</h1><p className="muted">Manage your account and organization preferences.</p></div>
      {session?.user.role === 'admin' && <Button asChild><Link to="/settings/users">Manage team</Link></Button>}</div>
    {org.isLoading && <p role="status">Loading organization settings...</p>}
    {org.isError && <p role="alert">Unable to load organization settings. <Button type="button" onClick={() => void org.refetch()}>Retry</Button></p>}
    {org.data && <CompanyForm key={org.data.id} company={org.data} admin={session?.user.role === 'admin'} />}
    {account.isLoading && <p role="status">Loading personal account...</p>}
    {account.isError && <p role="alert">Unable to load your account. <Button type="button" onClick={() => void account.refetch()}>Retry</Button></p>}
    {account.data && <AccountForm key={account.data.id} account={account.data} organization={session?.organization.name ?? ''} />}
    <PasswordForm />
    <section className="panel management-form"><h2>Appearance</h2><label>Theme <select aria-label="Settings theme" value={theme} onChange={event => setTheme(event.target.value as 'light' | 'dark' | 'system')}><option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option></select></label><p className="rate-help">Appearance is stored only in this browser.</p></section>
  </div>
}

function CompanyForm({ company, admin }: { company: Organization; admin: boolean }) {
  const { refresh } = useAuth()
  const action = useAction()
  const [notice, setNotice] = useState('')
  const [refreshError, setRefreshError] = useState('')
  const { register, handleSubmit, formState: { errors } } = useForm<CompanyValues>({ resolver: zodResolver(companySchema),
    defaultValues: { name: company.name, legal_name: company.legal_name ?? '', email: company.email ?? '', phone: company.phone ?? '',
      address: company.address ?? '', usdot_number: company.usdot_number ?? '', mc_number: company.mc_number ?? '', timezone: company.timezone } })
  async function submit(values: CompanyValues) {
    setNotice('')
    const payload = Object.fromEntries(Object.entries(values).map(([field, value]) => [field, value || null]))
    const saved = await action.send<Organization>('/organization', 'PATCH', payload)
    if (!saved) return
    setNotice('Company settings saved.')
    try { await refresh(); setRefreshError('') }
    catch { setRefreshError('Company saved, but session details could not be refreshed. Reload the page.') }
  }
  return <form className="panel management-form" onSubmit={event => void handleSubmit(submit)(event)} noValidate>
    <h2>Company information</h2><p className="rate-help">Changing timezone affects business-date reporting and date presentation. Currency cannot be changed.</p>
    <fieldset className="management-fields" disabled={!admin || action.pending}>{companyFields.map(({ name, label }) => <label key={name}>{label}
      <input {...register(name)} aria-label={label} aria-invalid={!!errors[name]} />
      {errors[name] && <span className="field-error" role="alert">{errors[name]?.message}</span>}
    </label>)}<label>Currency<input value={company.currency} readOnly aria-label="Currency" /></label></fieldset>
    {!admin && <p className="rate-help">Only administrators can change company information.</p>}
    {action.error && <p role="alert" className="field-error">{action.error}</p>}{refreshError && <p role="alert">{refreshError}</p>}{notice && <p role="status">{notice}</p>}
    {admin && <div className="management-actions"><Button type="submit" disabled={action.pending}>{action.pending ? 'Saving...' : 'Save company'}</Button></div>}
  </form>
}

function AccountForm({ account, organization }: { account: User; organization: string }) {
  const { refresh } = useAuth()
  const action = useAction()
  const [notice, setNotice] = useState('')
  const [refreshError, setRefreshError] = useState('')
  const { register, handleSubmit, formState: { errors } } = useForm<z.infer<typeof profileSchema>>({
    resolver: zodResolver(profileSchema), defaultValues: { first_name: account.first_name, last_name: account.last_name },
  })
  async function submit(values: z.infer<typeof profileSchema>) {
    setNotice('')
    const saved = await action.send<User>('/account', 'PATCH', values)
    if (!saved) return
    setNotice('Personal profile saved.')
    try { await refresh(); setRefreshError('') }
    catch { setRefreshError('Profile saved, but session details could not be refreshed. Reload the page.') }
  }
  return <form className="panel management-form" onSubmit={event => void handleSubmit(submit)(event)} noValidate><h2>Personal account</h2>
    <div className="management-fields">
      {(['first_name', 'last_name'] as const).map(field => <label key={field}>{field === 'first_name' ? 'First name' : 'Last name'}
        <input {...register(field)} aria-label={field === 'first_name' ? 'First name' : 'Last name'} aria-invalid={!!errors[field]} />
        {errors[field] && <span role="alert" className="field-error">{errors[field]?.message}</span>}
      </label>)}
      <label>Email address<input value={account.email} readOnly /></label><label>Role<input value={account.role} readOnly /></label>
      <label>Organization<input value={organization} readOnly /></label><label>Account status<input value={account.is_active ? 'Active' : 'Inactive'} readOnly /></label>
    </div>
    {action.error && <p role="alert" className="field-error">{action.error}</p>}{refreshError && <p role="alert">{refreshError}</p>}{notice && <p role="status">{notice}</p>}
    <div className="management-actions"><Button type="submit" disabled={action.pending}>{action.pending ? 'Saving...' : 'Save profile'}</Button></div>
  </form>
}

function PasswordForm() {
  const { reverify } = useAuth()
  const action = useAction()
  const [visible, setVisible] = useState(false)
  const { register, handleSubmit, reset, formState: { errors } } = useForm<z.infer<typeof passwordSchema>>({
    resolver: zodResolver(passwordSchema), defaultValues: { current_password: '', new_password: '', confirm: '' },
  })
  async function submit(values: z.infer<typeof passwordSchema>) {
    const result = await action.send<{ message: string }>('/account/change-password', 'POST',
      { current_password: values.current_password, new_password: values.new_password })
    if (!result) return
    reset()
    reverify()
  }
  const fields = [['current_password', 'Current password'], ['new_password', 'New password'], ['confirm', 'Confirm new password']] as const
  return <form className="panel management-form" onSubmit={event => void handleSubmit(submit)(event)} noValidate><h2>Change password</h2>
    <p className="rate-help">Use 12 to 128 characters. Changing your password signs out all existing sessions.</p>
    <div className="management-fields">{fields.map(([name, label]) => <label key={name}>{label}
      <input type={visible ? 'text' : 'password'} autoComplete={name === 'current_password' ? 'current-password' : 'new-password'} {...register(name)} aria-label={label} aria-invalid={!!errors[name]} />
      {errors[name] && <span role="alert" className="field-error">{errors[name]?.message}</span>}
    </label>)}</div>
    <label className="management-checkbox"><input type="checkbox" checked={visible} onChange={event => setVisible(event.target.checked)} /> Show passwords</label>
    {action.error && <p role="alert" className="field-error">{action.error}</p>}
    <div className="management-actions"><Button type="submit" disabled={action.pending}>{action.pending ? 'Changing...' : 'Change password'}</Button></div>
  </form>
}
