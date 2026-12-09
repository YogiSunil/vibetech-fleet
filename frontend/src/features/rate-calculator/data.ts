import { z } from 'zod'
import type { DriverPay, Truck } from '@/features/fleet/TruckForm'

export type Profile = Pick<Truck, 'id' | 'unit_number' | 'make' | 'model' | 'average_mpg' | 'fixed_cost_per_day' | 'maintenance_cost_per_mile' | 'driver_pay_type' | 'driver_pay_rate'>
export interface RateResult {
  unit_number: string; currency: string; total_miles: string; estimated_fuel_gallons: string
  effective_profile: { sources: Record<string, 'request' | 'truck_profile' | 'not_required'> }
  breakdown: { fuel_cost: string; maintenance_reserve: string; driver_compensation: string | null; allocated_fixed_cost: string
    reefer_fuel_cost: string; toll_cost: string; other_trip_cost: string; base_trip_cost: string }
  break_even_freight_rate: string; target_freight_rate: string
  break_even_per_loaded_mile: string; break_even_per_total_mile: string; target_per_loaded_mile: string; target_per_total_mile: string
  offer: null | { offered_freight_rate: string; offer_per_loaded_mile: string; offer_per_total_mile: string
    factoring_cost: string; driver_compensation: string; total_estimated_cost: string; estimated_surplus: string
    estimated_margin_percent: string | null; evaluation: 'meets_target' | 'negotiate' | 'below_break_even' }
}

function decimal(precision: number, scale: number, positive = false, required = false) {
  return z.string().trim().refine(value => {
    if (!value) return !required
    const match = /^(\d+)(?:\.(\d+))?$/.exec(value)
    if (!match) return false
    return match[1].replace(/^0+/, '').length <= precision - scale &&
      (match[2] ?? '').replace(/0+$/, '').length <= scale && (!positive || /[1-9]/.test(value))
  }, `Enter ${required ? 'a required ' : 'a '}${positive ? 'positive' : 'non-negative'} decimal with up to ${scale} decimal places.`)
}
function scaled(value: string) {
  if (!/^\d+(?:\.\d+)?$/.test(value)) return null
  const [whole, fraction = ''] = value.split('.')
  const significant = whole.replace(/^0+/, '') || '0'
  if (significant.length > 12 || fraction.replace(/0+$/, '').length > 4) return null
  return BigInt(significant) * 10000n + BigInt((fraction.slice(0, 4)).padEnd(4, '0'))
}
export const schema = z.object({
  loaded_miles: decimal(10, 2, true, true), deadhead_miles: decimal(10, 2), repositioning_miles: decimal(10, 2),
  trip_days: decimal(7, 2, true, true), fuel_price_per_gallon: decimal(12, 4, false, true),
  average_mpg: decimal(6, 2, true, true), fixed_cost_per_day: decimal(12, 2),
  maintenance_cost_per_mile: decimal(12, 4, false, true),
  driver_pay_type: z.enum(['', 'per_mile', 'per_day', 'per_load', 'percentage', 'manual']),
  driver_pay_rate: decimal(12, 4), manual_driver_cost: decimal(12, 2),
  allocated_fixed_cost_override: decimal(12, 2), reefer_fuel_cost: decimal(12, 2),
  toll_cost: decimal(12, 2), other_trip_cost: decimal(12, 2),
  factoring_fee_percent: decimal(7, 4), desired_margin_percent: decimal(7, 4), broker_offer: decimal(12, 2),
}).superRefine((values, ctx) => {
  const issue = (field: keyof Values, message: string) => ctx.addIssue({ code: 'custom', path: [field], message })
  if (scaled(values.trip_days) !== null && scaled(values.trip_days)! > 3650000n) issue('trip_days', 'Trip duration cannot exceed 365 days.')
  if (!values.fixed_cost_per_day && !values.allocated_fixed_cost_override) issue('fixed_cost_per_day', 'Enter a daily cost or an allocated fixed cost override.')
  if (!values.driver_pay_type) issue('driver_pay_type', 'Select a driver compensation method.')
  if (values.driver_pay_type === 'manual' && !values.manual_driver_cost) issue('manual_driver_cost', 'Enter the manual driver cost.')
  if (values.driver_pay_type && values.driver_pay_type !== 'manual' && !values.driver_pay_rate) issue('driver_pay_rate', 'Enter a driver compensation rate.')
  const fee = scaled(values.factoring_fee_percent || '0'), margin = scaled(values.desired_margin_percent || '0')
  const pay = values.driver_pay_type === 'percentage' ? scaled(values.driver_pay_rate) : 0n
  if (fee !== null && fee > 1000000n) issue('factoring_fee_percent', 'Percentage cannot exceed 100.')
  if (margin !== null && margin > 1000000n) issue('desired_margin_percent', 'Percentage cannot exceed 100.')
  if (pay !== null && pay > 1000000n) issue('driver_pay_rate', 'Percentage cannot exceed 100.')
  if (fee !== null && margin !== null && pay !== null && fee + margin + pay >= 1000000n)
    issue('desired_margin_percent', 'Factoring, percentage driver pay and margin must total less than 100%.')
})
export type Values = z.infer<typeof schema>

export function defaults(profile: Profile): Values {
  return { loaded_miles: '', deadhead_miles: '0', repositioning_miles: '0', trip_days: '', fuel_price_per_gallon: '',
    average_mpg: profile.average_mpg ?? '', fixed_cost_per_day: profile.fixed_cost_per_day ?? '',
    maintenance_cost_per_mile: profile.maintenance_cost_per_mile ?? '', driver_pay_type: profile.driver_pay_type ?? '',
    driver_pay_rate: profile.driver_pay_rate ?? '', manual_driver_cost: '', allocated_fixed_cost_override: '',
    reefer_fuel_cost: '0', toll_cost: '0', other_trip_cost: '0', factoring_fee_percent: '0', desired_margin_percent: '0', broker_offer: '' }
}

export const methods: { value: DriverPay; label: string }[] = [
  { value: 'per_mile', label: 'Per mile' }, { value: 'per_day', label: 'Per day' },
  { value: 'per_load', label: 'Per load' }, { value: 'percentage', label: 'Percentage of freight revenue' }, { value: 'manual', label: 'Manual' },
]
