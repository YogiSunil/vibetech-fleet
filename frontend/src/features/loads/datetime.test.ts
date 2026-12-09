import { describe, expect, it } from 'vitest'
import { toLocalInput, toUtc } from './datetime'

describe('organization-local timestamps', () => {
  it('converts using the organization zone rather than the browser zone', () => {
    expect(toUtc('2026-01-15T12:30', 'America/Chicago')).toBe('2026-01-15T18:30:00.000Z')
    expect(toLocalInput('2026-07-15T17:30:00Z', 'America/Chicago')).toBe('2026-07-15T12:30:00')
  })
  it('rejects daylight-saving gaps and ambiguous local times', () => {
    expect(() => toUtc('2026-03-08T02:30', 'America/Chicago')).toThrow(/does not exist/)
    expect(() => toUtc('2026-11-01T01:30', 'America/Chicago')).toThrow(/ambiguous/)
  })
  it('rejects invalid dates and zones', () => {
    expect(() => toUtc('2026-02-30T12:30', 'UTC')).toThrow(/valid/)
    expect(() => toUtc('2026-01-01T12:30', 'not-a-zone')).toThrow()
  })
})
