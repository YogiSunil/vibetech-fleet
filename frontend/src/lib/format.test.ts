import { describe, expect, it } from 'vitest'
import { currentMonth, localToday, money, previousMonth, validRange } from './format'

describe('financial and date formatting', () => {
  it('formats decimal strings without losing large or negative cents', () => {
    expect(money('12345678901234567.89', 'USD')).toBe('$12,345,678,901,234,567.89')
    expect(money('-0.05', 'USD')).toBe('-$0.05')
    expect(money('1.2345', 'USD', 4)).toBe('$1.2345')
    expect(money('not-a-number', 'USD')).toBe('Unavailable')
  })

  it('uses organization-local dates around a UTC day boundary', () => {
    expect(localToday('America/Los_Angeles', new Date('2024-03-01T04:30:00Z'))).toBe('2024-02-29')
    expect(currentMonth('2024-02-29')).toEqual({ start: '2024-02-01', end: '2024-02-29' })
    expect(previousMonth('2024-03-10')).toEqual({ start: '2024-02-01', end: '2024-02-29' })
  })

  it('rejects reversed and excessively long date ranges', () => {
    expect(validRange('2024-03-10', '2024-03-09')).toBe(false)
    expect(validRange('2023-01-01', '2024-01-02')).toBe(false)
    expect(validRange('2024-02-30', '2024-03-01')).toBe(false)
    expect(validRange('2024-03-01', '2024-03-31')).toBe(true)
  })
})
