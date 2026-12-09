import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { Button } from '@/components/ui/button'
import { EmptyState, ErrorState, LoadingSkeleton, StatusBadge } from '@/components/shared/States'
import { useAuth } from '@/features/auth/auth'
import { ApiError, getAuthGeneration, request } from '@/lib/api'

type CustomerType = 'broker' | 'direct_shipper' | 'other'
interface Customer {
  id: string
  company_name: string
  customer_type: CustomerType
  mc_number: string | null
  usdot_number: string | null
  contact_name: string | null
  email: string | null
  phone: string | null
  billing_address: string | null
  payment_terms_days: number
  notes: string | null
  is_active: boolean
}
interface CustomerPage { items: Customer[]; total: number }

const schema = z.object({
  company_name: z.string().trim().min(1, 'Enter a company name.').max(200),
  customer_type: z.enum(['broker', 'direct_shipper', 'other']),
  mc_number: z.string().max(20),
  usdot_number: z.string().max(20),
  contact_name: z.string().max(150),
  email: z.union([z.literal(''), z.email('Enter a valid email address.').max(255)]),
  phone: z.string().max(30),
  billing_address: z.string(),
  payment_terms_days: z.string().regex(/^\d+$/, 'Enter a non-negative whole number.')
    .refine(value => Number(value) <= 2147483647, 'Payment terms are too large.'),
  notes: z.string(),
  is_active: z.boolean(),
})
type FormValues = z.infer<typeof schema>

const optional = (value: string) => value.trim() || null

function CustomerEditor({ id, onClose, onSaved }: { id: string; onClose: () => void; onSaved: () => void }) {
  const { session } = useAuth()
  const identity = `${session?.organization.id}:${session?.user.id}`
  const query = useQuery({
    queryKey: ['customer', identity, id],
    queryFn: ({ signal }) => request<Customer>(`/customers/${id}`, { signal }),
    retry: false,
  })
  if (query.isLoading) return <LoadingSkeleton label="Loading customer details" />
  if (query.isError || !query.data) return <section className="panel"><ErrorState message="Customer details are unavailable." retry={() => query.refetch()} /><Button variant="outline" onClick={onClose}>Close</Button></section>
  return <CustomerForm customer={query.data} onClose={onClose} onSaved={onSaved} />
}

function CustomerForm({ customer, onClose, onSaved }: { customer?: Customer; onClose: () => void; onSaved: () => void }) {
  const { session } = useAuth()
  const queryClient = useQueryClient()
  const [serverError, setServerError] = useState('')
  const { register, handleSubmit, formState: { errors, dirtyFields, isSubmitting } } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      company_name: customer?.company_name ?? '',
      customer_type: customer?.customer_type ?? 'broker',
      mc_number: customer?.mc_number ?? '',
      usdot_number: customer?.usdot_number ?? '',
      contact_name: customer?.contact_name ?? '',
      email: customer?.email ?? '',
      phone: customer?.phone ?? '',
      billing_address: customer?.billing_address ?? '',
      payment_terms_days: String(customer?.payment_terms_days ?? 30),
      notes: customer?.notes ?? '',
      is_active: customer?.is_active ?? true,
    },
  })
  const mutation = useMutation({
    mutationFn: ({ body }: { body: object; generation: number }) => request<Customer>(
      customer ? `/customers/${customer.id}` : '/customers',
      { method: customer ? 'PATCH' : 'POST', body: JSON.stringify(body) },
    ),
    onSuccess: async (_data, { generation }) => {
      if (generation !== getAuthGeneration()) return
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['customers', `${session?.organization.id}:${session?.user.id}`] }),
        queryClient.invalidateQueries({ queryKey: ['customer', `${session?.organization.id}:${session?.user.id}`] }),
        queryClient.invalidateQueries({ queryKey: ['loads', `${session?.organization.id}:${session?.user.id}`] }),
      ])
      if (generation === getAuthGeneration()) onSaved()
    },
  })
  const submit = async (values: FormValues) => {
    setServerError('')
    const include = (name: keyof FormValues) => !customer || dirtyFields[name]
    const body = {
      ...(include('company_name') && { company_name: values.company_name }),
      ...(include('customer_type') && { customer_type: values.customer_type }),
      ...(include('mc_number') && { mc_number: optional(values.mc_number) }),
      ...(include('usdot_number') && { usdot_number: optional(values.usdot_number) }),
      ...(include('contact_name') && { contact_name: optional(values.contact_name) }),
      ...(include('email') && { email: optional(values.email) }),
      ...(include('phone') && { phone: optional(values.phone) }),
      ...(include('billing_address') && { billing_address: optional(values.billing_address) }),
      ...(include('payment_terms_days') && { payment_terms_days: Number(values.payment_terms_days) }),
      ...(include('notes') && { notes: optional(values.notes) }),
      ...(include('is_active') && { is_active: values.is_active }),
    }
    if (customer && Object.keys(body).length === 0) { onClose(); return }
    try { await mutation.mutateAsync({ body, generation: getAuthGeneration() }) }
    catch (error) {
      setServerError(error instanceof ApiError ? error.message : 'Unable to save the customer. Please try again.')
    }
  }
  return <section className="panel management-form">
    <h2>{customer ? 'Edit customer' : 'Add customer'}</h2>
    <form onSubmit={handleSubmit(submit)} noValidate>
      <fieldset disabled={isSubmitting} className="management-fields">
        <label><span>Company name <span aria-hidden="true">*</span></span><input required aria-invalid={!!errors.company_name} {...register('company_name')} />
          {errors.company_name && <span className="field-error" role="alert">{errors.company_name.message}</span>}</label>
        <label><span>Customer type <span aria-hidden="true">*</span></span><select required {...register('customer_type')}><option value="broker">Broker</option><option value="direct_shipper">Direct shipper</option><option value="other">Other</option></select></label>
        <label>Contact person<input {...register('contact_name')} />{errors.contact_name && <span className="field-error" role="alert">{errors.contact_name.message}</span>}</label>
        <label>Email<input type="email" aria-invalid={!!errors.email} {...register('email')} />{errors.email && <span className="field-error" role="alert">{errors.email.message}</span>}</label>
        <label>Phone<input {...register('phone')} />{errors.phone && <span className="field-error" role="alert">{errors.phone.message}</span>}</label>
        <label><span>Payment terms (days) <span aria-hidden="true">*</span></span><input required inputMode="numeric" aria-invalid={!!errors.payment_terms_days} {...register('payment_terms_days')} />{errors.payment_terms_days && <span className="field-error" role="alert">{errors.payment_terms_days.message}</span>}</label>
        <label>MC number<input {...register('mc_number')} />{errors.mc_number && <span className="field-error" role="alert">{errors.mc_number.message}</span>}</label>
        <label>USDOT number<input {...register('usdot_number')} />{errors.usdot_number && <span className="field-error" role="alert">{errors.usdot_number.message}</span>}</label>
        <label>Billing address<textarea {...register('billing_address')} /></label>
        <label>Notes<textarea {...register('notes')} /></label>
        <label className="management-checkbox"><input type="checkbox" {...register('is_active')} /> Active customer</label>
      </fieldset>
      {serverError && <p className="field-error" role="alert">{serverError}</p>}
      <div className="management-actions"><Button type="submit" disabled={isSubmitting}>{isSubmitting ? 'Saving...' : 'Save customer'}</Button>
        <Button type="button" variant="outline" disabled={isSubmitting} onClick={onClose}>Cancel</Button></div>
    </form>
  </section>
}

export function Customers() {
  const { session } = useAuth()
  const [search, setSearch] = useState('')
  const [type, setType] = useState('')
  const [active, setActive] = useState('')
  const [offset, setOffset] = useState(0)
  const [editing, setEditing] = useState<Customer | 'new' | null>(null)
  const [notice, setNotice] = useState('')
  const identity = `${session?.organization.id}:${session?.user.id}`
  const params = new URLSearchParams({ limit: '20', offset: String(offset) })
  if (search.trim()) params.set('search', search.trim())
  if (type) params.set('customer_type', type)
  if (active) params.set('is_active', active)
  const query = useQuery({
    queryKey: ['customers', identity, params.toString()],
    queryFn: ({ signal }) => request<CustomerPage>(`/customers?${params}`, { signal }),
    retry: false,
  })
  return <div className="page">
    <div className="page-heading"><div><span className="eyebrow">OPERATIONS</span><h1>Customers</h1><p className="muted">Manage brokers and shippers for your organization.</p></div>
      <Button onClick={() => { setNotice(''); setEditing('new') }}>Add customer</Button></div>
    {notice && <p role="status">{notice}</p>}
    {editing === 'new' && <CustomerForm key="new" onClose={() => setEditing(null)} onSaved={() => { setEditing(null); setNotice('Customer created.') }} />}
    {editing && editing !== 'new' && <CustomerEditor key={editing.id} id={editing.id} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); setNotice('Customer updated.') }} />}
    <section className="panel management-list" aria-label="Customers">
      <div className="management-toolbar">
        <label>Search<input value={search} maxLength={100} onChange={event => { setSearch(event.target.value); setOffset(0) }} placeholder="Search customers" /></label>
        <label>Type<select value={type} onChange={event => { setType(event.target.value); setOffset(0) }}><option value="">All types</option><option value="broker">Broker</option><option value="direct_shipper">Direct shipper</option><option value="other">Other</option></select></label>
        <label>Status<select value={active} onChange={event => { setActive(event.target.value); setOffset(0) }}><option value="">All statuses</option><option value="true">Active</option><option value="false">Inactive</option></select></label>
      </div>
      {query.isLoading ? <LoadingSkeleton label="Loading customers" /> : query.isError ? <ErrorState message="Customers are unavailable." retry={() => query.refetch()} /> :
        query.data && (query.data.items.length === 0 ? <EmptyState message="No customers found." /> :
          <div className="table-scroll"><table><thead><tr><th>Company</th><th>Type</th><th>Contact</th><th>Email</th><th>Phone</th><th>Terms</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>{query.data.items.map(customer => <tr key={customer.id}><td><strong>{customer.company_name}</strong></td><td>{customer.customer_type.replaceAll('_', ' ')}</td><td>{customer.contact_name ?? '—'}</td><td>{customer.email ?? '—'}</td><td>{customer.phone ?? '—'}</td><td>{customer.payment_terms_days} days</td><td><StatusBadge status={customer.is_active ? 'active' : 'inactive'} /></td>
              <td><Button aria-label={`Edit ${customer.company_name}`} variant="outline" size="sm" onClick={() => { setNotice(''); setEditing(customer) }}>Edit</Button></td></tr>)}</tbody></table></div>)}
      {query.data && <div className="table-footer"><span>{query.data.items.length ? `${offset + 1}–${offset + query.data.items.length} of ${query.data.total}` : `${query.data.total} total`}</span>
        <div className="pagination"><Button variant="outline" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 20))}>Previous</Button>
          <Button variant="outline" size="sm" disabled={offset + query.data.items.length >= query.data.total || !query.data.items.length} onClick={() => setOffset(offset + 20)}>Next</Button></div></div>}
    </section>
  </div>
}
