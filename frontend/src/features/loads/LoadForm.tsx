import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { z } from 'zod'
import { Button } from '@/components/ui/button'
import { useAuth } from '@/features/auth/auth'
import { ApiError, getAuthGeneration, request } from '@/lib/api'
import { toLocalInput, toUtc } from './datetime'
import { refreshLoads, type CustomerOption, type Load, type TruckOption } from './data'

const required = (max?: number) => {
  const text = z.string().trim().min(1, 'Required.')
  return max ? text.max(max) : text
}
const decimal = (precision: number, scale: number, negative = false, positive = false, mandatory = false) =>
  z.string().trim().refine(value => {
    if (!value) return !mandatory
    const match = /^(-?)(\d+)(?:\.(\d+))?$/.exec(value)
    if (!match || (!negative && match[1])) return false
    const whole = match[2].replace(/^0+/, '')
    const fraction = (match[3] ?? '').replace(/0+$/, '')
    return whole.length <= precision - scale && fraction.length <= scale && (!positive || /[1-9]/.test(value))
  }, `Enter a valid ${mandatory ? 'required ' : ''}decimal with at most ${scale} decimal places.`)

const schema = z.object({
  customer_id: required(), truck_id: z.string(), load_number: required(50),
  broker_load_number: z.string().trim().max(100), driver_name: z.string().trim().max(150),
  pickup_address: required(), delivery_address: required(), pickup_at: z.string(), delivery_at: z.string(),
  commodity: z.string().trim().max(150), weight_lbs: decimal(12, 2, false, true),
  temperature_min_f: decimal(6, 2, true), temperature_max_f: decimal(6, 2, true),
  freight_rate: decimal(14, 2, false, false, true), additional_charges: decimal(14, 2, false, false, true),
  loaded_miles: decimal(10, 2), deadhead_miles: decimal(10, 2), repositioning_miles: decimal(10, 2),
  rc_reference: z.string().trim(), rc_received: z.boolean(), bol_received: z.boolean(), pod_received: z.boolean(), notes: z.string().trim(),
})
type FormValues = z.infer<typeof schema>

const inputs: { name: keyof FormValues; label: string; required?: boolean; decimal?: boolean; datetime?: boolean }[] = [
  { name: 'load_number', label: 'Load number', required: true }, { name: 'broker_load_number', label: 'Broker load number' },
  { name: 'driver_name', label: 'Driver name' }, { name: 'commodity', label: 'Commodity' },
  { name: 'weight_lbs', label: 'Weight (lbs)', decimal: true },
  { name: 'pickup_address', label: 'Pickup address', required: true }, { name: 'delivery_address', label: 'Delivery address', required: true },
  { name: 'pickup_at', label: 'Scheduled pickup', datetime: true }, { name: 'delivery_at', label: 'Scheduled delivery', datetime: true },
  { name: 'temperature_min_f', label: 'Minimum temperature (°F)', decimal: true },
  { name: 'temperature_max_f', label: 'Maximum temperature (°F)', decimal: true },
  { name: 'freight_rate', label: 'Freight rate', decimal: true, required: true },
  { name: 'additional_charges', label: 'Additional charges', decimal: true, required: true },
  { name: 'loaded_miles', label: 'Loaded miles', decimal: true }, { name: 'deadhead_miles', label: 'Deadhead miles', decimal: true },
  { name: 'repositioning_miles', label: 'Repositioning miles', decimal: true }, { name: 'rc_reference', label: 'Rate confirmation reference' },
]

export function LoadForm({ load, customers, trucks, onCancel, onSaved }: {
  load?: Load; customers: CustomerOption[]; trucks: TruckOption[]; onCancel: () => void; onSaved: (load: Load) => void
}) {
  const { session } = useAuth()
  const zone = session?.organization.timezone ?? ''
  const identity = `${session?.organization.id}:${session?.user.id}`
  const client = useQueryClient()
  const [customerSearch, setCustomerSearch] = useState('')
  const [truckSearch, setTruckSearch] = useState('')
  const [serverError, setServerError] = useState('')
  const formSchema = schema.superRefine((values, ctx) => {
    if (values.temperature_min_f && values.temperature_max_f && Number(values.temperature_min_f) > Number(values.temperature_max_f))
      ctx.addIssue({ code: 'custom', path: ['temperature_max_f'], message: 'Maximum temperature must not be less than minimum.' })
    let pickup: string | null = null, delivery: string | null = null
    for (const field of ['pickup_at', 'delivery_at'] as const) {
      if (!values[field]) continue
      try {
        const original = load?.[field]
        const time = original && values[field] === toLocalInput(original, zone)
          ? new Date(original).toISOString() : toUtc(values[field], zone)
        if (field === 'pickup_at') pickup = time
        else delivery = time
      } catch (error) {
        ctx.addIssue({ code: 'custom', path: [field], message: error instanceof RangeError ? 'Invalid organization timezone.' : error instanceof Error ? error.message : 'Invalid date and time.' })
      }
    }
    if (pickup && delivery && pickup > delivery) ctx.addIssue({ code: 'custom', path: ['delivery_at'], message: 'Delivery must not precede pickup.' })
  })
  const { register, handleSubmit, control, formState: { errors, dirtyFields, isSubmitting } } = useForm<FormValues>({
    resolver: zodResolver(formSchema),
    defaultValues: {
      customer_id: load?.customer_id ?? '', truck_id: load?.truck_id ?? '', load_number: load?.load_number ?? '',
      broker_load_number: load?.broker_load_number ?? '', driver_name: load?.driver_name ?? '',
      pickup_address: load?.pickup_address ?? '', delivery_address: load?.delivery_address ?? '',
      pickup_at: toLocalInput(load?.pickup_at ?? null, zone), delivery_at: toLocalInput(load?.delivery_at ?? null, zone),
      commodity: load?.commodity ?? '', weight_lbs: load?.weight_lbs ?? '',
      temperature_min_f: load?.temperature_min_f ?? '', temperature_max_f: load?.temperature_max_f ?? '',
      freight_rate: load?.freight_rate ?? '', additional_charges: load?.additional_charges ?? '0',
      loaded_miles: load?.loaded_miles ?? '', deadhead_miles: load?.deadhead_miles ?? '',
      repositioning_miles: load?.repositioning_miles ?? '', rc_reference: load?.rc_reference ?? '',
      rc_received: load?.rc_received ?? false, bol_received: load?.bol_received ?? false, pod_received: load?.pod_received ?? false, notes: load?.notes ?? '',
    },
  })
  const [selectedCustomer, selectedTruck] = useWatch({ control, name: ['customer_id', 'truck_id'] })
  const terminal = load?.status === 'delivered' || load?.status === 'cancelled'
  const mutation = useMutation({ mutationFn: (body: Record<string, string | boolean | null>) => request<Load>(
    load ? `/loads/${load.id}` : '/loads', { method: load ? 'PATCH' : 'POST', body: JSON.stringify(body) },
  ) })
  const submit = async (values: FormValues) => {
    setServerError('')
    const body: Record<string, string | boolean | null> = {}
    const requiredFields = new Set(['customer_id', 'load_number', 'pickup_address', 'delivery_address', 'freight_rate', 'additional_charges'])
    for (const [field, value] of Object.entries(values)) {
      const key = field as keyof FormValues
      if (load && !dirtyFields[key]) continue
      if (typeof value !== 'string') body[field] = value
      else if (!value && !requiredFields.has(field)) body[field] = null
      else if ((field === 'pickup_at' || field === 'delivery_at') && value) body[field] = toUtc(value, zone)
      else body[field] = value
    }
    if (load && !Object.keys(body).length) { onCancel(); return }
    const generation = getAuthGeneration()
    try {
      const saved = await mutation.mutateAsync(body)
      if (generation !== getAuthGeneration()) return
      await refreshLoads(client, identity)
      if (generation === getAuthGeneration()) onSaved(saved)
    } catch (error) {
      if (generation !== getAuthGeneration()) return
      setServerError(error instanceof ApiError && error.status === 409
        ? 'The load conflicts with an existing number, assignment, or record state. Check the customer and truck and try again.'
        : error instanceof ApiError ? error.message : 'Unable to save the load.')
    }
  }
  return <section className="panel management-form"><h2>{load ? 'Edit load' : 'Create load'}</h2>
    <p className="muted">Times use {zone}. New loads start booked.</p>
    <form onSubmit={handleSubmit(submit)} noValidate><fieldset className="management-fields" disabled={isSubmitting}>
      <label>Find customer<input value={customerSearch} onChange={event => setCustomerSearch(event.target.value)} disabled={terminal} /></label>
      <label>Customer *{terminal ? <><input type="hidden" {...register('customer_id')} /><span>{customers.find(item => item.id === selectedCustomer)?.company_name ?? 'Unavailable'}</span></> : <select required {...register('customer_id')}><option value="">Select customer</option>
        {customers.filter(customer => customer.id === selectedCustomer || customer.company_name.toLowerCase().includes(customerSearch.toLowerCase())).map(customer =>
          <option key={customer.id} value={customer.id} disabled={!customer.is_active && customer.id !== load?.customer_id}>{customer.company_name}{customer.is_active ? '' : ' (inactive)'}</option>)}</select>}
        {errors.customer_id && <span className="field-error" role="alert">{errors.customer_id.message}</span>}</label>
      <label>Find truck<input value={truckSearch} onChange={event => setTruckSearch(event.target.value)} disabled={terminal || load?.status === 'in_transit'} /></label>
      <label>Assigned truck{terminal || load?.status === 'in_transit' ? <><input type="hidden" {...register('truck_id')} /><span>{trucks.find(item => item.id === selectedTruck)?.unit_number ?? 'Unassigned'}</span></> : <select {...register('truck_id')}><option value="">Unassigned</option>
        {trucks.filter(truck => truck.id === selectedTruck || `${truck.unit_number} ${truck.make} ${truck.model}`.toLowerCase().includes(truckSearch.toLowerCase())).map(truck =>
          <option key={truck.id} value={truck.id} disabled={!['available', 'dispatched'].includes(truck.status) && truck.id !== load?.truck_id}>{truck.unit_number} — {truck.make} {truck.model} ({truck.status})</option>)}</select>}</label>
      {inputs.map(field => <label key={field.name}>{field.label}{field.required && ' *'}
        <input type={field.datetime ? 'datetime-local' : 'text'} step={field.datetime ? 1 : undefined} required={field.required}
          inputMode={field.decimal ? 'decimal' : undefined} aria-invalid={!!errors[field.name]}
          readOnly={load?.status === 'delivered' && (field.name === 'freight_rate' || field.name === 'additional_charges')} {...register(field.name)} />
        {errors[field.name] && <span className="field-error" role="alert">{errors[field.name]?.message}</span>}
      </label>)}
      <label>Notes<textarea {...register('notes')} /></label>
      <label className="management-checkbox"><input type="checkbox" {...register('rc_received')} /> Rate confirmation received</label>
      <label className="management-checkbox"><input type="checkbox" {...register('bol_received')} /> Bill of lading received</label>
      <label className="management-checkbox"><input type="checkbox" {...register('pod_received')} /> Proof of delivery received</label>
    </fieldset>
      {serverError && <p role="alert" className="field-error">{serverError}</p>}
      <div className="management-actions"><Button type="submit" disabled={isSubmitting}>{isSubmitting ? 'Saving...' : 'Save load'}</Button><Button type="button" variant="outline" disabled={isSubmitting} onClick={onCancel}>Cancel</Button></div>
    </form>
  </section>
}
