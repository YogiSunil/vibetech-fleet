import { useEffect, useRef, useState } from 'react'
import { ApiError, getAuthGeneration, request } from '@/lib/api'

export interface Organization {
  id: string; name: string; legal_name: string | null; email: string | null; phone: string | null
  address: string | null; usdot_number: string | null; mc_number: string | null; timezone: string; currency: string
}
export interface User {
  id: string; organization_id: string; first_name: string; last_name: string; email: string
  role: 'admin' | 'employee'; is_active: boolean; created_at: string; last_login_at: string | null
}
export interface UserPage { items: User[]; total: number; offset: number; limit: number }

export function useAction() {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => { active.current?.abort() }, [])
  async function send<T>(path: string, method: 'POST' | 'PATCH', body: object): Promise<T | undefined> {
    if (active.current) return
    const controller = new AbortController()
    const generation = getAuthGeneration()
    active.current = controller
    setPending(true)
    setError('')
    try {
      return await request<T>(path, { method, body: JSON.stringify(body), signal: controller.signal })
    } catch (problem) {
      if (!controller.signal.aborted && generation === getAuthGeneration()) {
        setError(problem instanceof ApiError && problem.status === 400 ? 'Password verification failed.' :
          problem instanceof ApiError && problem.status === 409 ? 'This change conflicts with an existing account or a protected administrator.' :
            problem instanceof ApiError ? problem.message : 'The request could not be completed. Please try again.')
      }
    } finally {
      if (!controller.signal.aborted) { active.current = null; setPending(false) }
    }
  }
  return { send, pending, error, clearError: () => setError('') }
}
