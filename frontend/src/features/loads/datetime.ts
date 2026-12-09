function formatter(zone: string) {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: zone, calendar: 'gregory', numberingSystem: 'latn', hourCycle: 'h23',
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit',
  })
}

function parts(date: Date, zone: string) {
  const values = formatter(zone).formatToParts(date)
  const get = (type: Intl.DateTimeFormatPartTypes) => values.find(part => part.type === type)?.value
  const year = get('year'), month = get('month'), day = get('day')
  const hour = get('hour'), minute = get('minute'), second = get('second')
  if (!year || !month || !day || !hour || !minute || !second) throw new Error('Unable to format the organization time.')
  return `${year.padStart(4, '0')}-${month}-${day}T${hour}:${minute}:${second}`
}

export function toLocalInput(value: string | null, zone: string): string {
  if (!value) return ''
  const date = new Date(value)
  if (!Number.isFinite(date.getTime())) throw new Error('Invalid timestamp returned by the service.')
  return parts(date, zone)
}

export function toUtc(value: string, zone: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?$/.exec(value)
  if (!match) throw new Error('Enter a valid local date and time.')
  const [, y, mo, d, h, mi, sec = '00'] = match
  const base = new Date(0)
  base.setUTCFullYear(Number(y), Number(mo) - 1, Number(d))
  base.setUTCHours(Number(h), Number(mi), Number(sec), 0)
  const local = `${y}-${mo}-${d}T${h}:${mi}:${sec}`
  if (base.toISOString().slice(0, 19) !== local) throw new Error('Enter a valid local date and time.')
  const wall = base.getTime()
  const offsets = new Set<number>()
  for (let hours = -48; hours <= 48; hours += 6) {
    const sample = wall + hours * 3600000
    const shown = parts(new Date(sample), zone)
    offsets.add(Date.parse(`${shown}Z`) - sample)
  }
  const matches = [...offsets].map(offset => wall - offset)
    .filter(candidate => parts(new Date(candidate), zone) === local)
  if (matches.length === 0) throw new Error('This local time does not exist in the organization timezone.')
  if (matches.length > 1) throw new Error('This local time is ambiguous in the organization timezone. Choose a different time.')
  return new Date(matches[0]).toISOString()
}

export function displayTime(value: string | null, zone: string): string {
  if (!value) return 'Unavailable'
  return `${toLocalInput(value, zone).replace('T', ' ')} (${zone})`
}
