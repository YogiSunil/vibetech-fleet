import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { useState } from 'react'
import { z } from 'zod'
import { Button } from '@/components/ui/button'
import { useAuth } from '@/features/auth/auth'
import { ApiError, getAuthGeneration, request } from '@/lib/api'
import { refreshFleet } from './queries'

export type Equipment = 'straight_truck' | 'tractor' | 'cargo_van' | 'other'
export type TruckStatus = 'available' | 'dispatched' | 'maintenance' | 'inactive'
export type DriverPay = 'per_mile' | 'per_day' | 'per_load' | 'percentage' | 'manual'
export interface Truck {
  id: string; unit_number: string; make: string; model: string; year: number
  vin: string | null; license_plate: string | null; registration_state: string | null
  equipment_type: Equipment; ownership_type: string | null; fuel_type: string
  gvwr_lbs: number | null; payload_capacity_lbs: number | null; odometer_miles: number | null
  status: TruckStatus; has_liftgate: boolean; has_reefer: boolean
  average_mpg: string | null; fixed_cost_per_day: string | null
  maintenance_cost_per_mile: string | null; driver_pay_type: DriverPay | null
  driver_pay_rate: string | null; notes: string | null
}

const requiredText = (max: number) => z.string().trim().min(1, 'Required.').max(max)
const optionalText = (max: number) => z.string().trim().max(max)
const integer = (max: bigint, positive = false) => z.string().trim().refine(value =>
  !value || (/^\d+$/.test(value) && BigInt(value) <= max && (!positive || BigInt(value) > 0)),
  'Enter a valid whole number within the supported range.')
const decimal = (precision: number, scale: number, positive = false) => z.string().trim().refine(value => {
  if (!value) return true
  const match = /^(\d+)(?:\.(\d+))?$/.exec(value)
  if (!match) return false
  const whole = match[1].replace(/^0+/, '')
  const fraction = (match[2] ?? '').replace(/0+$/, '')
  return whole.length <= precision - scale && fraction.length <= scale && (!positive || /[1-9]/.test(value))
}, `Enter a ${positive ? 'positive' : 'non-negative'} decimal with up to ${scale} decimal places.`)

const formSchema = z.object({
  unit_number: requiredText(30), make: requiredText(100), model: requiredText(100),
  year: z.string().regex(/^\d{4}$/, 'Enter a four-digit year.').refine(value =>
    Number(value) >= 1900 && Number(value) <= Math.min(new Date().getUTCFullYear() + 2, 2100), 'Year is outside the supported range.'),
  vin: optionalText(17).refine(value => !value || /^[A-HJ-NPR-Z0-9]{17}$/i.test(value), 'Enter a valid 17-character VIN.'),
  license_plate: optionalText(20), registration_state: optionalText(10),
  equipment_type: z.enum(['straight_truck', 'tractor', 'cargo_van', 'other']),
  ownership_type: optionalText(20), fuel_type: requiredText(20),
  gvwr_lbs: integer(2147483647n, true), payload_capacity_lbs: integer(2147483647n, true),
  odometer_miles: integer(9223372036854775807n),
  has_liftgate: z.boolean(), has_reefer: z.boolean(),
  average_mpg: decimal(6, 2, true), fixed_cost_per_day: decimal(12, 2),
  maintenance_cost_per_mile: decimal(8, 4), driver_pay_type: z.enum(['', 'per_mile', 'per_day', 'per_load', 'percentage', 'manual']),
  driver_pay_rate: decimal(12, 4), notes: z.string(),
}).superRefine((values, ctx) => {
  if (/^\d+$/.test(values.gvwr_lbs) && /^\d+$/.test(values.payload_capacity_lbs) && BigInt(values.payload_capacity_lbs) > BigInt(values.gvwr_lbs))
    ctx.addIssue({ code: 'custom', path: ['payload_capacity_lbs'], message: 'Payload cannot exceed GVWR.' })
  if (values.driver_pay_type === 'percentage' && values.driver_pay_rate && Number(values.driver_pay_rate) > 100)
    ctx.addIssue({ code: 'custom', path: ['driver_pay_rate'], message: 'Percentage cannot exceed 100.' })
})
type FormValues = z.infer<typeof formSchema>
const textFields: { name: keyof FormValues; label: string; required?: boolean; decimal?: boolean }[] = [
  { name: 'unit_number', label: 'Unit number', required: true }, { name: 'make', label: 'Make', required: true },
  { name: 'model', label: 'Model', required: true }, { name: 'year', label: 'Year', required: true },
  { name: 'vin', label: 'VIN' }, { name: 'license_plate', label: 'License plate' },
  { name: 'registration_state', label: 'Registration state' }, { name: 'ownership_type', label: 'Ownership type' },
  { name: 'fuel_type', label: 'Fuel type', required: true }, { name: 'gvwr_lbs', label: 'GVWR (lbs)' },
  { name: 'payload_capacity_lbs', label: 'Payload capacity (lbs)' }, { name: 'odometer_miles', label: 'Odometer (miles)' },
  { name: 'average_mpg', label: 'Average MPG', decimal: true }, { name: 'fixed_cost_per_day', label: 'Fixed cost per day', decimal: true },
  { name: 'maintenance_cost_per_mile', label: 'Maintenance reserve per mile', decimal: true },
  { name: 'driver_pay_rate', label: 'Driver compensation rate', decimal: true },
]

export function TruckForm({ truck, onCancel, onSaved }: { truck?: Truck; onCancel: () => void; onSaved: (truck: Truck) => void }) {
  const { session } = useAuth()
  const client = useQueryClient()
  const identity = `${session?.organization.id}:${session?.user.id}`
  const [serverError, setServerError] = useState('')
  const unsafeOdometer = truck?.odometer_miles != null && !Number.isSafeInteger(truck.odometer_miles)
  const { register, handleSubmit, formState: { errors, dirtyFields, isSubmitting } } = useForm<FormValues>({
    resolver: zodResolver(formSchema),
    defaultValues: {
      unit_number: truck?.unit_number ?? '', make: truck?.make ?? '', model: truck?.model ?? '',
      year: truck ? String(truck.year) : '', vin: truck?.vin ?? '', license_plate: truck?.license_plate ?? '',
      registration_state: truck?.registration_state ?? '', equipment_type: truck?.equipment_type ?? 'straight_truck',
      ownership_type: truck?.ownership_type ?? '', fuel_type: truck?.fuel_type ?? 'diesel',
      gvwr_lbs: truck?.gvwr_lbs == null ? '' : String(truck.gvwr_lbs),
      payload_capacity_lbs: truck?.payload_capacity_lbs == null ? '' : String(truck.payload_capacity_lbs),
      odometer_miles: truck?.odometer_miles == null || unsafeOdometer ? '' : String(truck.odometer_miles),
      has_liftgate: truck?.has_liftgate ?? false, has_reefer: truck?.has_reefer ?? false,
      average_mpg: truck?.average_mpg ?? '', fixed_cost_per_day: truck?.fixed_cost_per_day ?? '',
      maintenance_cost_per_mile: truck?.maintenance_cost_per_mile ?? '', driver_pay_type: truck?.driver_pay_type ?? '',
      driver_pay_rate: truck?.driver_pay_rate ?? '', notes: truck?.notes ?? '',
    },
  })
  const mutation = useMutation({
    mutationFn: (body: Record<string, string | boolean | null>) => request<Truck>(truck ? `/trucks/${truck.id}` : '/trucks', {
      method: truck ? 'PATCH' : 'POST', body: JSON.stringify(body),
    }),
  })
  const submit = async (values: FormValues) => {
    setServerError('')
    const body: Record<string, string | boolean | null> = {}
    const required = new Set(['unit_number', 'make', 'model', 'year', 'equipment_type', 'fuel_type', 'has_liftgate', 'has_reefer'])
    for (const [field, value] of Object.entries(values)) {
      const key = field as keyof FormValues
      if (truck && !dirtyFields[key]) continue
      body[field] = typeof value === 'string' && !value && !required.has(field) ? null : value
    }
    if (truck && !Object.keys(body).length) { onCancel(); return }
    const generation = getAuthGeneration()
    try {
      const saved = await mutation.mutateAsync(body)
      if (generation !== getAuthGeneration()) return
      await refreshFleet(client, identity)
      if (generation === getAuthGeneration()) onSaved(saved)
    } catch (error) {
      if (generation !== getAuthGeneration()) return
      setServerError(error instanceof ApiError && error.status === 409
        ? 'A truck with this unit number already exists.' : error instanceof ApiError ? error.message : 'Unable to save the truck.')
    }
  }
  return <section className="panel management-form"><h2>{truck ? 'Edit truck' : 'Add truck'}</h2>
    <form onSubmit={handleSubmit(submit)} noValidate><fieldset className="management-fields" disabled={isSubmitting}>
      {textFields.map(field => <label key={field.name}>{field.label}{field.required && ' *'}
        <input required={field.required} inputMode={field.decimal ? 'decimal' : undefined} aria-invalid={!!errors[field.name]} {...register(field.name)} />
        {errors[field.name] && <span className="field-error" role="alert">{errors[field.name]?.message}</span>}
        {field.name === 'odometer_miles' && unsafeOdometer && <span className="field-error">Existing value exceeds browser integer precision; leave blank to preserve it.</span>}
      </label>)}
      <label>Equipment type<select {...register('equipment_type')}><option value="straight_truck">Straight truck</option><option value="tractor">Tractor</option><option value="cargo_van">Cargo van</option><option value="other">Other</option></select></label>
      <label>Driver compensation type<select {...register('driver_pay_type')}><option value="">Not set</option><option value="per_mile">Per mile</option><option value="per_day">Per day</option><option value="per_load">Per load</option><option value="percentage">Percentage</option><option value="manual">Manual</option></select></label>
      <label>Notes<textarea {...register('notes')} /></label>
      <label className="management-checkbox"><input type="checkbox" {...register('has_reefer')} /> Reefer capability</label>
      <label className="management-checkbox"><input type="checkbox" {...register('has_liftgate')} /> Liftgate capability</label>
    </fieldset>
      {serverError && <p className="field-error" role="alert">{serverError}</p>}
      <div className="management-actions"><Button type="submit" disabled={isSubmitting}>{isSubmitting ? 'Saving...' : 'Save truck'}</Button><Button type="button" variant="outline" disabled={isSubmitting} onClick={onCancel}>Cancel</Button></div>
    </form></section>
}
