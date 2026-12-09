import type { ActivitySeries, AuthSession, Receivables, Summary, TruckList, TruckPerformanceResponse } from '@/types/api'

let authGeneration = 0

export function getAuthGeneration() {
  return authGeneration
}

export function invalidateAuthRequests() {
  authGeneration += 1
  window.dispatchEvent(new Event('fleet:auth-generation'))
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
    this.name = 'ApiError'
  }
}

function message(status: number): string {
  if (status === 401) return 'Your session has expired. Please sign in again.'
  if (status === 403) return 'You do not have permission for this action.'
  if (status === 409) return 'This request conflicts with an existing record.'
  if (status === 422) return 'Please check the information you entered.'
  if (status === 429) return 'Too many attempts. Please wait and try again.'
  return 'The service could not complete your request. Please try again.'
}

async function authenticatedResponse(path: string, init?: RequestInit) {
  const generation = authGeneration
  const authMutation = path === '/auth/login' || path === '/auth/logout'
  const ensureCurrent = () => {
    if ((!authMutation && generation !== authGeneration) || init?.signal?.aborted) {
      throw new DOMException('Request cancelled', 'AbortError')
    }
  }
  let response: Response
  try {
    response = await fetch(`/api/v1${path}`, {
      ...init,
      credentials: 'include',
      headers: { ...(init?.body ? { 'Content-Type': 'application/json' } : {}), ...init?.headers },
    })
  } catch {
    ensureCurrent()
    throw new ApiError(0, 'Unable to reach the service. Check your connection and try again.')
  }
  ensureCurrent()
  if (!response.ok) {
    if (response.status === 401 && !['/auth/login', '/auth/logout', '/auth/me'].includes(path)) {
      window.dispatchEvent(new Event('fleet:unauthorized'))
    }
    throw new ApiError(response.status, message(response.status))
  }
  return { response, ensureCurrent }
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const { response, ensureCurrent } = await authenticatedResponse(path, init)
  if (response.status === 204) return undefined as T
  const body: T = await response.json()
  ensureCurrent()
  return body
}

export async function requestBlob(path: string, init?: RequestInit): Promise<{ blob: Blob; headers: Headers }> {
  const { response, ensureCurrent } = await authenticatedResponse(path, init)
  const blob = await response.blob()
  ensureCurrent()
  return { blob, headers: response.headers }
}

export const api = {
  me: (signal?: AbortSignal) => request<AuthSession>('/auth/me', { signal }),
  login: (email: string, password: string) => request<AuthSession>('/auth/login', {
    method: 'POST', body: JSON.stringify({ email, password }),
  }),
  logout: () => request<{ message: string }>('/auth/logout', { method: 'POST' }),
  summary: (params: string, signal?: AbortSignal) => request<Summary>(`/dashboard/summary?${params}`, { signal }),
  performance: (params: string, signal?: AbortSignal) => request<TruckPerformanceResponse>(`/dashboard/trucks?${params}`, { signal }),
  activity: (params: string, signal?: AbortSignal) => request<ActivitySeries>(`/dashboard/revenue-expenses?${params}`, { signal }),
  receivables: (params: string, signal?: AbortSignal) => request<Receivables>(`/dashboard/receivables?${params}`, { signal }),
  trucks: async (signal?: AbortSignal): Promise<TruckList['items']> => {
    const items: TruckList['items'] = []
    let total: number
    do {
      const page = await request<TruckList>(`/trucks?limit=100&offset=${items.length}`, { signal })
      items.push(...page.items)
      total = page.total
      if (!page.items.length && items.length < total) {
        throw new ApiError(0, 'Unable to load the complete truck list. Please retry.')
      }
    } while (items.length < total)
    return items
  },
}
