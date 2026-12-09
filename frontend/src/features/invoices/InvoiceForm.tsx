import { zodResolver } from '@hookform/resolvers/zod'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { z } from 'zod'
import { Button } from '@/components/ui/button'
import { ErrorState, LoadingSkeleton } from '@/components/shared/States'
import { useAuth } from '@/features/auth/auth'
import type { CustomerOption, Load } from '@/features/loads/data'
import { ApiError, getAuthGeneration, request } from '@/lib/api'
import { localToday, money } from '@/lib/format'
import { allPages, positiveMoney, refreshFinancial, type Invoice } from './data'

const schema = z.object({
  load_id: z.string().min(1, 'Select a delivered load.'),
  invoice_number: z.string().trim().min(1, 'Enter an invoice number.').max(50),
  issue_date: z.string().min(1, 'Enter an issue date.'),
  due_date: z.string().min(1, 'Enter a due date.'),
  amount: z.string().refine(positiveMoney, 'Enter a positive amount with at most two decimal places.'),
  notes: z.string(), is_disputed: z.boolean(),
}).refine(value => !value.issue_date || !value.due_date || value.due_date >= value.issue_date,
  { path: ['due_date'], message: 'Due date cannot precede issue date.' })
type Values = z.infer<typeof schema>

export function InvoiceForm({ invoice, initialLoad, onCancel, onSaved }: {
  invoice?: Invoice; initialLoad?: string; onCancel: () => void; onSaved: (invoice: Invoice, refreshFailed: boolean) => void
}) {
  const { session } = useAuth()
  if (!session) throw new Error('Authenticated session required')
  const identity = `${session.organization.id}:${session.user.id}`
  const client = useQueryClient()
  const [serverError, setServerError] = useState('')
  const loads = useQuery({ queryKey: ['loads', identity, 'invoice-options'], enabled: !invoice,
    queryFn: ({ signal }) => allPages<Load>('/loads?status=delivered', signal), retry: false })
  const customers = useQuery({ queryKey: ['customers', identity, 'invoice-options'], enabled: !invoice,
    queryFn: ({ signal }) => allPages<CustomerOption>('/customers', signal), retry: false })
  const today = localToday(session.organization.timezone)
  const { register, handleSubmit, control, formState: { errors, dirtyFields, isSubmitting } } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { load_id: invoice?.load_id ?? initialLoad ?? '', invoice_number: invoice?.invoice_number ?? '',
      issue_date: invoice?.issue_date ?? today, due_date: invoice?.due_date ?? today,
      amount: invoice?.amount ?? '', notes: invoice?.notes ?? '', is_disputed: invoice?.is_disputed ?? false },
  })
  const selected = useWatch({ control, name: 'load_id' })
  const load = loads.data?.find(item => item.id === selected)
  const paid = invoice && invoice.total_paid !== '0.00'
  const submit = async (values: Values) => {
    setServerError('')
    if (!invoice && !loads.data?.some(item => item.id === values.load_id)) {
      setServerError('Select an eligible delivered load.')
      return
    }
    const body: Record<string, string | boolean | null> = {}
    for (const [field, value] of Object.entries(values)) {
      if (invoice && (field === 'load_id' || !dirtyFields[field as keyof Values])) continue
      body[field] = field === 'notes' && !value ? null : value
    }
    if (!invoice) body.currency = session.organization.currency
    if (invoice && !Object.keys(body).length) { onCancel(); return }
    const generation = getAuthGeneration()
    try {
      const saved = await request<Invoice>(invoice ? `/invoices/${invoice.id}` : '/invoices', {
        method: invoice ? 'PATCH' : 'POST', body: JSON.stringify(body),
      })
      if (generation !== getAuthGeneration()) return
      let refreshFailed = false
      try { await refreshFinancial(client, identity) }
      catch { refreshFailed = true }
      if (generation === getAuthGeneration()) onSaved(saved, refreshFailed)
    } catch (error) {
      if (generation !== getAuthGeneration()) return
      setServerError(error instanceof ApiError && error.status === 409
        ? 'Invoice conflict: check the invoice number, delivered load and remaining billable revenue.'
        : error instanceof ApiError ? error.message : 'Unable to save invoice.')
    }
  }
  if (!invoice && (loads.isLoading || customers.isLoading)) return <LoadingSkeleton label="Loading delivered loads" />
  if (!invoice && (loads.isError || !loads.data || customers.isError || !customers.data)) return <ErrorState message="Delivered loads or customers are unavailable." retry={() => { void loads.refetch(); void customers.refetch() }} />
  return <section className="panel management-form"><h2>{invoice ? 'Edit invoice' : 'Create invoice'}</h2>
    <p className="muted">Partial billing is supported. The service validates remaining billable revenue.</p>
    <form onSubmit={handleSubmit(submit)} noValidate><fieldset className="management-fields" disabled={isSubmitting}>
      {!invoice && <label>Delivered load *<select {...register('load_id')}><option value="">Select delivered load</option>
        {loads.data?.map(item => <option key={item.id} value={item.id}>{item.load_number} — {customers.data?.find(customer => customer.id === item.customer_id)?.company_name ?? 'Unavailable'}</option>)}</select>
        {errors.load_id && <span role="alert" className="field-error">{errors.load_id.message}</span>}</label>}
      {load && <div><strong>Shipment {load.load_number}</strong><p>Customer: {customers.data?.find(customer => customer.id === load.customer_id)?.company_name ?? 'Unavailable'} · Freight rate: {money(load.freight_rate, session.organization.currency)} · Additional charges: {money(load.additional_charges, session.organization.currency)} · Earned revenue: {money(load.total_revenue, session.organization.currency)}</p></div>}
      <label>Invoice number *<input readOnly={!!paid} {...register('invoice_number')} />{errors.invoice_number && <span role="alert" className="field-error">{errors.invoice_number.message}</span>}</label>
      <label>Issue date *<input type="date" readOnly={!!paid} {...register('issue_date')} />{errors.issue_date && <span role="alert" className="field-error">{errors.issue_date.message}</span>}</label>
      <label>Due date *<input type="date" {...register('due_date')} />{errors.due_date && <span role="alert" className="field-error">{errors.due_date.message}</span>}</label>
      <label>Amount *<input inputMode="decimal" readOnly={!!paid} {...register('amount')} />{errors.amount && <span role="alert" className="field-error">{errors.amount.message}</span>}</label>
      <label>Currency<input value={session.organization.currency} readOnly /></label>
      <label>Notes<textarea {...register('notes')} /></label>
      {invoice && <label className="management-checkbox"><input type="checkbox" {...register('is_disputed')} /> Disputed</label>}
    </fieldset>{serverError && <p role="alert" className="field-error">{serverError}</p>}
      <div className="management-actions"><Button type="submit" disabled={isSubmitting}>{isSubmitting ? 'Saving...' : 'Save invoice'}</Button><Button type="button" variant="outline" disabled={isSubmitting} onClick={onCancel}>Cancel</Button></div>
    </form>
  </section>
}
