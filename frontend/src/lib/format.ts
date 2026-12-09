export function money(value: string, currency: string, digits = 2): string {
  const match = /^(-?)(\d+)(?:\.(\d+))?$/.exec(value)
  if (!match) return 'Unavailable'
  const [, sign, integer, fraction = ''] = match
  if (fraction.length > digits) return 'Unavailable'
  const whole = BigInt(integer)
  const negative = sign === '-'
  const formatted = new Intl.NumberFormat('en-US', {
    style: 'currency', currency, minimumFractionDigits: digits, maximumFractionDigits: digits,
  }).formatToParts(negative && whole !== 0n ? -whole : whole)
  const result = formatted.map(part => part.type === 'fraction' ? fraction.padEnd(digits, '0') : part.value).join('')
  return negative && whole === 0n ? `-${result}` : result
}

export function decimal(value: string | null, digits = 2): string {
  if (value === null) return 'Unavailable'
  const parsed = Number(value)
  return Number.isFinite(parsed) ? new Intl.NumberFormat('en-US', { maximumFractionDigits: digits }).format(parsed) : 'Unavailable'
}

export function localToday(zone: string, now = new Date()): string {
  let formatter: Intl.DateTimeFormat
  try {
    formatter = new Intl.DateTimeFormat('en-CA', { timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit' })
  } catch {
    formatter = new Intl.DateTimeFormat('en-CA', { timeZone: 'UTC', year: 'numeric', month: '2-digit', day: '2-digit' })
  }
  const parts = formatter.formatToParts(now)
  const part = (type: string) => parts.find(item => item.type === type)?.value
  return `${part('year')}-${part('month')}-${part('day')}`
}

export function currentMonth(today: string) {
  return { start: `${today.slice(0, 7)}-01`, end: today }
}

export function previousMonth(today: string) {
  const [year, month] = today.split('-').map(Number)
  const previous = new Date(Date.UTC(year, month - 2, 1))
  const last = new Date(Date.UTC(year, month - 1, 0)).getUTCDate()
  const start = `${previous.getUTCFullYear()}-${String(previous.getUTCMonth() + 1).padStart(2, '0')}-01`
  return { start, end: `${start.slice(0, 8)}${String(last).padStart(2, '0')}` }
}

export function validRange(start: string, end: string): boolean {
  function parseDate(value: string): number {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return NaN
    const [year, month, day] = value.split('-').map(Number)
    if (year < 1900 || year > 9998) return NaN
    const timestamp = Date.UTC(year, month - 1, day)
    const date = new Date(timestamp)
    return date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day ? timestamp : NaN
  }
  const first = parseDate(start)
  const last = parseDate(end)
  return Number.isFinite(first) && Number.isFinite(last) && first <= last && last - first <= 365 * 86400000
}
