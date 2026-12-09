import { zodResolver } from '@hookform/resolvers/zod'
import { useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { z } from 'zod'
import { Button } from '@/components/ui/button'
import { useAuth } from '@/features/auth/auth'
import { positiveMoney } from '@/features/invoices/data'
import type { Load, TruckOption } from '@/features/loads/data'
import { ApiError, getAuthGeneration, request } from '@/lib/api'
import { localToday } from '@/lib/format'
import { categories, classifications, refreshExpenses, type Expense } from './data'

function validDate(value: string) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false
  const date = new Date(`${value}T00:00:00Z`)
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value && !value.startsWith('0000')
}
const schema = z.object({
  category: z.enum(categories.map(item => item[0])), financial_classification: z.enum(classifications.map(item => item[0])),
  amount: z.string().refine(positiveMoney, 'Enter a positive amount with at most two decimal places.'),
  expense_date: z.string().refine(validDate, 'Enter a valid expense date.'),
  truck_id: z.string(), load_id: z.string(), vendor: z.string().trim().max(200),
  description: z.string().trim().max(4000), payment_method: z.string().trim().max(30), reference_number: z.string().trim().max(150),
})
type Values = z.infer<typeof schema>

export function ExpenseForm({ expense, trucks, loads, onClose, onSaved }: {
  expense?: Expense; trucks: TruckOption[]; loads: Load[]; onClose: () => void; onSaved: () => void
}) {
  const { session } = useAuth()
  if (!session) throw new Error('Authenticated session required')
  const identity = `${session.organization.id}:${session.user.id}`
  const client = useQueryClient()
  const busy = useRef(false)
  const [serverError, setServerError] = useState('')
  const [uncertain, setUncertain] = useState(false)
  const { register, handleSubmit, control, setError, formState: { errors, dirtyFields, isSubmitting } } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { category: expense?.category ?? 'diesel', financial_classification: expense?.financial_classification ?? 'operating',
      amount: expense?.amount ?? '', expense_date: expense?.expense_date ?? localToday(session.organization.timezone),
      truck_id: expense?.truck_id ?? '', load_id: expense?.load_id ?? '', vendor: expense?.vendor ?? '',
      description: expense?.description ?? '', payment_method: expense?.payment_method ?? '', reference_number: expense?.reference_number ?? '' },
  })
  const [loadId, truckId] = useWatch({ control, name: ['load_id', 'truck_id'] })
  const classification = useWatch({ control, name: 'financial_classification' })
  const selectedLoad = loads.find(item => item.id === loadId)
  const assignedTruck = trucks.find(item => item.id === selectedLoad?.truck_id)
  const submit = async (values: Values) => {
    if (busy.current || uncertain) return
    setServerError('')
    if (values.expense_date > localToday(session.organization.timezone)) {
      setError('expense_date', { message: 'Expense date cannot be in the future.' }); return
    }
    if (values.load_id && !loads.some(item => item.id === values.load_id)) {
      setError('load_id', { message: 'Select an available load.' }); return
    }
    if (values.truck_id && !trucks.some(item => item.id === values.truck_id)) {
      setError('truck_id', { message: 'Select an available truck.' }); return
    }
    const load = loads.find(item => item.id === values.load_id)
    if (load && values.truck_id && values.truck_id !== load.truck_id) {
      setError('truck_id', { message: 'The truck must match the selected load assignment. Clear the truck or select its assigned truck.' }); return
    }
    const body: Record<string, string | null> = {}
    for (const [field, value] of Object.entries(values)) {
      if (expense && !dirtyFields[field as keyof Values]) continue
      body[field] = value || null
    }
    if (expense && !Object.keys(body).length) { onClose(); return }
    const generation = getAuthGeneration()
    busy.current = true
    try {
      await request<Expense>(expense ? `/expenses/${expense.id}` : '/expenses', {
        method: expense ? 'PATCH' : 'POST', body: JSON.stringify(body),
      })
      if (generation !== getAuthGeneration()) return
      try { await refreshExpenses(client, identity) }
      catch { setServerError('The outcome is uncertain and the list could not be refreshed. Reconnect and review expenses before submitting another.') }
      if (generation === getAuthGeneration()) onSaved()
    } catch (error) {
      if (generation !== getAuthGeneration()) return
      if (!expense && (!(error instanceof ApiError) || error.status === 0 || error.status >= 500)) {
        setUncertain(true)
        setServerError('The outcome is uncertain. Close this form and review the expense list before submitting another expense.')
        await refreshExpenses(client, identity)
      } else setServerError(error instanceof ApiError && error.status === 409
        ? 'The truck and load assignment conflict or changed. Refresh and check the attribution.'
        : error instanceof ApiError ? error.message : 'Unable to save expense.')
    } finally { busy.current = false }
  }
  return <section className="panel management-form"><h2>{expense ? 'Edit expense' : 'Add expense'}</h2>
    <p className="muted">Operating expenses are separate from financing principal, capital expenditure and other cash outflows. Record known loan principal and interest separately.</p>
    <form onSubmit={event => void handleSubmit(submit)(event)} noValidate><fieldset className="management-fields" disabled={isSubmitting || uncertain}>
      <label>Category<select {...register('category')}>{categories.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>Financial classification<select {...register('financial_classification')}>{classifications.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <div>{{
        operating: 'Operating expenses affect recorded operating surplus and cash outflows.',
        financing_principal: 'Financing principal is a cash outflow, not an operating expense.',
        financing_interest: 'Financing interest is tracked separately from operating expenses.',
        capital_expenditure: 'Capital expenditure is tracked separately from operating expenses.',
        other_cash_outflow: 'Other cash outflow is tracked separately from operating expenses.',
      }[classification]}</div>
      <label>Amount *<input inputMode="decimal" {...register('amount')} />{errors.amount && <span role="alert" className="field-error">{errors.amount.message}</span>}</label>
      <label>Expense date *<input type="date" {...register('expense_date')} />{errors.expense_date && <span role="alert" className="field-error">{errors.expense_date.message}</span>}</label>
      <label>Associated load<select {...register('load_id')}><option value="">No load</option>{loads.map(item => <option value={item.id} key={item.id}>{item.load_number}</option>)}</select>
        {errors.load_id && <span role="alert" className="field-error">{errors.load_id.message}</span>}</label>
      <label>Associated truck<select {...register('truck_id')}><option value="">No explicit truck</option>{trucks.map(item => <option value={item.id} key={item.id}
        disabled={!!loadId && item.id !== selectedLoad?.truck_id && item.id !== truckId}>{item.unit_number} — {item.make} {item.model}</option>)}</select>
        {errors.truck_id && <span role="alert" className="field-error">{errors.truck_id.message}</span>}</label>
      <div>{selectedLoad ? selectedLoad.truck_id ? `Load assigned truck: ${assignedTruck?.unit_number ?? 'Unavailable'}. Without an explicit truck, attribution follows the load's current truck.` : 'This load has no assigned truck; no explicit truck can be associated.' :
        truckId ? `Truck-specific expense: ${trucks.find(item => item.id === truckId)?.unit_number ?? 'Unavailable'}.` : 'This is a company-level expense.'}</div>
      <label>Vendor<input {...register('vendor')} />{errors.vendor && <span role="alert" className="field-error">{errors.vendor.message}</span>}</label>
      <label>Payment method<input {...register('payment_method')} />{errors.payment_method && <span role="alert" className="field-error">{errors.payment_method.message}</span>}</label>
      <label>Reference number<input {...register('reference_number')} />{errors.reference_number && <span role="alert" className="field-error">{errors.reference_number.message}</span>}</label>
      <label>Description<textarea {...register('description')} />{errors.description && <span role="alert" className="field-error">{errors.description.message}</span>}</label>
    </fieldset>{serverError && <p role="alert" className="field-error">{serverError}</p>}
      <div className="management-actions"><Button type="submit" disabled={isSubmitting || uncertain}>{isSubmitting ? 'Saving...' : 'Save expense'}</Button><Button type="button" variant="outline" disabled={isSubmitting} onClick={onClose}>Cancel</Button></div>
    </form>
  </section>
}
