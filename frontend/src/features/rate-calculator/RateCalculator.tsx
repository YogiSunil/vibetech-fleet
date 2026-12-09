import { zodResolver } from '@hookform/resolvers/zod'
import { useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { Button } from '@/components/ui/button'
import { useAuth } from '@/features/auth/auth'
import type { Truck } from '@/features/fleet/TruckForm'
import { allPages } from '@/features/invoices/data'
import { ApiError, getAuthGeneration, request } from '@/lib/api'
import { money } from '@/lib/format'
import { defaults, methods, schema } from './data'
import type { Profile, RateResult, Values } from './data'

type TruckOption = Pick<Truck, 'id' | 'unit_number' | 'make' | 'model' | 'equipment_type'>
type FieldName = Exclude<keyof Values, 'driver_pay_type'>
const tripFields: [FieldName, string][] = [
  ['loaded_miles', 'Loaded miles'], ['deadhead_miles', 'Deadhead miles'],
  ['repositioning_miles', 'Repositioning miles'], ['trip_days', 'Trip duration (days)'],
]
const operatingFields: [FieldName, string][] = [
  ['fixed_cost_per_day', 'Fixed cost per day'], ['allocated_fixed_cost_override', 'Allocated fixed cost override'],
  ['maintenance_cost_per_mile', 'Maintenance reserve per mile'], ['reefer_fuel_cost', 'Reefer fuel cost'],
  ['toll_cost', 'Tolls'], ['other_trip_cost', 'Other trip costs'],
]
const financialFields: [FieldName, string][] = [
  ['factoring_fee_percent', 'Factoring fee (%)'], ['desired_margin_percent', 'Desired operating margin (%)'],
  ['broker_offer', 'Broker offer (optional)'],
]
const profileFields = ['average_mpg', 'fixed_cost_per_day', 'maintenance_cost_per_mile', 'driver_pay_type', 'driver_pay_rate'] as const

export function RateCalculator() {
  const { session } = useAuth()
  const identity = `${session?.organization.id}:${session?.user.id}`
  return <RateScreen key={identity} identity={identity} />
}

function RateScreen({ identity }: { identity: string }) {
  const [selected, setSelected] = useState('')
  const trucks = useQuery({ queryKey: ['rate-trucks', identity], queryFn: ({ signal }) => allPages<TruckOption>('/trucks', signal) })
  const profile = useQuery({
    queryKey: ['truck-profile', identity, selected],
    queryFn: ({ signal }) => request<Profile>(`/trucks/${selected}/operating-profile`, { signal }),
    enabled: !!selected,
    refetchOnWindowFocus: false,
  })
  return <div className="page">
    <header className="page-heading"><div><span className="eyebrow">FINANCE</span><h1>Rate Calculator</h1><p className="muted">Estimate truck-specific freight rates using temporary trip assumptions.</p></div></header>
    <section className="panel rate-truck-select">
      <label htmlFor="rate-truck">Truck</label>
      <select id="rate-truck" value={selected} onChange={event => setSelected(event.target.value)} disabled={trucks.isLoading}>
        <option value="">Select a truck</option>
        {trucks.data?.map(truck => <option key={truck.id} value={truck.id}>{truck.unit_number} — {truck.make} {truck.model} ({truck.equipment_type.replaceAll('_', ' ')})</option>)}
      </select>
      {trucks.isLoading && <p>Loading trucks...</p>}
      {trucks.isError && <p role="alert">Unable to load trucks. <Button type="button" onClick={() => void trucks.refetch()}>Retry</Button></p>}
      {trucks.data?.length === 0 && <p>No trucks are available. Add a truck before calculating a rate.</p>}
    </section>
    {!selected && <section className="panel rate-empty"><h2>Ready to estimate?</h2><p>Select a truck and enter your trip assumptions to calculate a rate.</p></section>}
    {selected && profile.isFetching && <section className="panel rate-empty" aria-live="polite">Loading truck operating profile...</section>}
    {selected && profile.isError && !profile.isFetching && <section className="panel rate-empty" role="alert">Unable to load the truck operating profile. <Button type="button" onClick={() => void profile.refetch()}>Retry</Button></section>}
    {selected && !profile.isFetching && !profile.isError && profile.data?.id === selected && <CalculatorForm key={selected} profile={profile.data} />}
  </div>
}

function CalculatorForm({ profile }: { profile: Profile }) {
  const initial = defaults(profile)
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: initial })
  const { register, handleSubmit, setValue, reset, formState: { errors } } = form
  const values = useWatch({ control: form.control })
  const [result, setResult] = useState<RateResult | null>(null)
  const [outdated, setOutdated] = useState(false)
  const [pending, setPending] = useState(false)
  const [serverError, setServerError] = useState('')
  const active = useRef<AbortController | null>(null)
  const sequence = useRef(0)
  useEffect(() => () => { sequence.current++; active.current?.abort() }, [])

  function invalidate() {
    sequence.current++
    active.current?.abort()
    active.current = null
    setPending(false)
    setServerError('')
    if (result) setOutdated(true)
  }
  function restore() {
    invalidate()
    for (const field of profileFields) setValue(field, initial[field], { shouldDirty: true, shouldValidate: false })
  }
  function resetAll() {
    invalidate()
    reset(initial)
    setResult(null)
    setOutdated(false)
  }
  async function submit(input: Values) {
    if (active.current) return
    const body: Record<string, string> = { truck_id: profile.id }
    for (const [field, raw] of Object.entries(input)) {
      const key = field as keyof Values
      const value = raw.trim()
      if (!value) continue
      if (key === 'manual_driver_cost' && input.driver_pay_type !== 'manual') continue
      if (key === 'driver_pay_rate' && input.driver_pay_type === 'manual') continue
      if (profileFields.includes(key as typeof profileFields[number]) && value === initial[key]) continue
      body[key] = value
    }
    const controller = new AbortController()
    const current = ++sequence.current
    const generation = getAuthGeneration()
    active.current = controller
    setPending(true)
    setServerError('')
    try {
      const response = await request<RateResult>('/rate-calculator/calculate', { method: 'POST', body: JSON.stringify(body), signal: controller.signal })
      if (current !== sequence.current || generation !== getAuthGeneration()) return
      setResult(response)
      setOutdated(false)
    } catch (error) {
      if (current !== sequence.current || generation !== getAuthGeneration() || controller.signal.aborted) return
      setServerError(error instanceof ApiError ? error.message : 'Unable to calculate the rate. Please try again.')
    } finally {
      if (current === sequence.current) { active.current = null; setPending(false) }
    }
  }
  function field(name: FieldName, label: string) {
    const stored = profileFields.includes(name as typeof profileFields[number])
    return <label key={name}>{label}
      <input inputMode="decimal" autoComplete="off" {...register(name)} aria-label={label} aria-invalid={!!errors[name]} />
      {stored && <small>Stored default: {initial[name] || 'Not set'}{values[name] !== initial[name] ? ' · Temporary override' : ''}</small>}
      {errors[name] && <span className="field-error" role="alert">{errors[name]?.message}</span>}
    </label>
  }
  return <div className="rate-layout">
    <form className="rate-form" onSubmit={event => void handleSubmit(submit)(event)} onChange={invalidate} noValidate>
      <section className="panel management-form"><h2>Trip information</h2><div className="management-fields">{tripFields.map(([name, label]) => field(name, label))}</div><p className="rate-help">Total trip miles include loaded, deadhead and repositioning miles.</p></section>
      <section className="panel management-form"><h2>Fuel assumptions</h2><div className="management-fields">{field('fuel_price_per_gallon', 'Fuel price per gallon')}{field('average_mpg', 'Average MPG')}</div></section>
      <section className="panel management-form"><h2>Driver compensation</h2><div className="management-fields">
        <label>Compensation method<select {...register('driver_pay_type', { onChange: () => setValue('driver_pay_rate', '', { shouldDirty: true }) })} aria-label="Compensation method" aria-invalid={!!errors.driver_pay_type}>
          <option value="">Select a method</option>{methods.map(method => <option key={method.value} value={method.value}>{method.label}</option>)}
        </select><small>Stored default: {initial.driver_pay_type ? methods.find(method => method.value === initial.driver_pay_type)?.label : 'Not set'}{values.driver_pay_type !== initial.driver_pay_type ? ' · Temporary override' : ''}</small>
          {errors.driver_pay_type && <span className="field-error" role="alert">{errors.driver_pay_type.message}</span>}
        </label>
        {values.driver_pay_type === 'manual' ? field('manual_driver_cost', 'Manual driver cost') : values.driver_pay_type && field('driver_pay_rate', values.driver_pay_type === 'percentage' ? 'Driver share of freight revenue (%)' : `Driver rate (${values.driver_pay_type.replace('_', ' ')})`)}
      </div><p className="rate-help">Percentage compensation depends on freight revenue, not a fixed trip cost. Changing the method requires a new rate.</p></section>
      <section className="panel management-form"><h2>Operating costs</h2><div className="management-fields">{operatingFields.map(([name, label]) => field(name, label))}</div><p className="rate-help">Daily fixed cost is allocated over trip duration unless the allocation is overridden. Maintenance is an estimated reserve, not a recorded expense.</p></section>
      <section className="panel management-form"><h2>Financial assumptions</h2><div className="management-fields">{financialFields.map(([name, label]) => field(name, label))}</div><p className="rate-help">Margin is a percentage of freight revenue, not a markup.</p></section>
      {serverError && <p role="alert" className="field-error">{serverError}</p>}
      <div className="management-actions rate-actions"><Button type="submit" disabled={pending}>{pending ? 'Calculating...' : 'Calculate rate'}</Button><Button type="button" variant="outline" onClick={restore}>Restore truck defaults</Button><Button type="button" variant="outline" onClick={resetAll}>Reset calculation</Button></div>
    </form>
    <aside aria-label="Calculation results" className="rate-results">
      {!result && <section className="panel rate-empty"><h2>No calculation yet</h2><p>Enter trip details and calculate to see an estimate.</p></section>}
      {result && outdated && <section className="panel rate-empty" role="status"><h2>Results out of date</h2><p>Inputs changed. Calculate again to see results for the current assumptions.</p></section>}
      {result && !outdated && <Results result={result} />}
    </aside>
  </div>
}

function Results({ result }: { result: RateResult }) {
  const dollars = (value: string) => money(value, result.currency)
  const rate = (value: string) => money(value, result.currency, 4)
  const row = (label: string, value: string) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
  const offer = result.offer
  const evaluation = { below_break_even: 'Below break-even', negotiate: 'Above break-even, below target', meets_target: 'Meets target' }
  return <>
    <section className="panel detail-section rate-highlights"><h2>Rate estimate</h2><dl>
      {row('Break-even freight rate', dollars(result.break_even_freight_rate))}
      {row('Target freight rate', dollars(result.target_freight_rate))}
      {row('Target per loaded mile', rate(result.target_per_loaded_mile))}
      {row('Target per total mile', rate(result.target_per_total_mile))}
      {row('Break-even per loaded mile', rate(result.break_even_per_loaded_mile))}
      {row('Break-even per total mile', rate(result.break_even_per_total_mile))}
      {row('Total trip miles', result.total_miles)}
      {row('Estimated fuel gallons', result.estimated_fuel_gallons)}
    </dl></section>
    <section className="panel detail-section"><h2>Broker offer evaluation</h2>
      {!offer ? <p>No broker offer provided.</p> : <dl>
        {row('Evaluation', evaluation[offer.evaluation])}
        {row('Broker offer', dollars(offer.offered_freight_rate))}
        {row('Estimated surplus at offer', dollars(offer.estimated_surplus))}
        {row('Estimated margin at offer', offer.estimated_margin_percent === null ? 'Unavailable for a zero offer' : `${offer.estimated_margin_percent}%`)}
        {row('Offer per loaded mile', rate(offer.offer_per_loaded_mile))}
        {row('Offer per total mile', rate(offer.offer_per_total_mile))}
        {row('Factoring cost at offer', dollars(offer.factoring_cost))}
        {row('Driver compensation at offer', dollars(offer.driver_compensation))}
        {row('Total estimated cost at offer', dollars(offer.total_estimated_cost))}
      </dl>}
    </section>
    <section className="panel detail-section"><h2>Base trip cost breakdown</h2><p className="rate-help">Excludes factoring and revenue-dependent driver compensation; those are evaluated at the offer above.</p><dl>
      {row('Fuel cost', dollars(result.breakdown.fuel_cost))}
      {row('Maintenance reserve', dollars(result.breakdown.maintenance_reserve))}
      {row('Driver compensation', result.breakdown.driver_compensation === null ? 'Revenue-dependent' : dollars(result.breakdown.driver_compensation))}
      {row('Allocated fixed cost', dollars(result.breakdown.allocated_fixed_cost))}
      {row('Reefer fuel', dollars(result.breakdown.reefer_fuel_cost))}
      {row('Tolls', dollars(result.breakdown.toll_cost))}
      {row('Other trip costs', dollars(result.breakdown.other_trip_cost))}
      {row('Base trip cost', dollars(result.breakdown.base_trip_cost))}
    </dl></section>
    <p className="rate-help">These are estimates based on the assumptions provided, not a guarantee of profitability. Calculations do not save or change business records.</p>
  </>
}
