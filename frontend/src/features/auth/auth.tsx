import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api, ApiError, getAuthGeneration, invalidateAuthRequests } from '@/lib/api'
import type { AuthSession } from '@/types/api'

type AuthState = 'loading' | 'anonymous' | 'authenticated' | 'error'
interface AuthContextValue {
  session: AuthSession | null
  state: AuthState
  login: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
  retry: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [session, setSession] = useState<AuthSession | null>(null)
  const [state, setState] = useState<AuthState>('loading')
  const [attempt, setAttempt] = useState(0)
  const channel = useRef<BroadcastChannel | null>(null)
  const verification = useRef<AbortController | null>(null)

  const cancelInFlight = useCallback(() => {
    invalidateAuthRequests()
    verification.current?.abort()
    void queryClient.cancelQueries()
  }, [queryClient])

  const clearIdentity = useCallback(() => {
    cancelInFlight()
    queryClient.clear()
  }, [cancelInFlight, queryClient])

  const reverifyIdentity = useCallback((notify = false) => {
    clearIdentity()
    setSession(null)
    setState('loading')
    setAttempt(n => n + 1)
    if (notify) channel.current?.postMessage('changed')
  }, [clearIdentity])

  useEffect(() => {
    let active = true
    const controller = new AbortController()
    const generation = getAuthGeneration()
    verification.current = controller
    api.me(controller.signal).then(user => {
      if (active && generation === getAuthGeneration()) { queryClient.clear(); setSession(user); setState('authenticated') }
    }).catch(error => {
      if (!active || controller.signal.aborted || generation !== getAuthGeneration()) return
      queryClient.clear()
      setSession(null)
      setState(error instanceof ApiError && error.status === 401 ? 'anonymous' : 'error')
    })
    return () => {
      active = false
      controller.abort()
      if (verification.current === controller) verification.current = null
    }
  }, [attempt, queryClient])

  useEffect(() => {
    const expire = () => { clearIdentity(); setSession(null); setState('anonymous') }
    window.addEventListener('fleet:unauthorized', expire)
    return () => window.removeEventListener('fleet:unauthorized', expire)
  }, [clearIdentity])

  useEffect(() => {
    if (typeof BroadcastChannel === 'undefined') return
    const connection = new BroadcastChannel('vibetech-auth')
    channel.current = connection
    connection.onmessage = () => reverifyIdentity()
    return () => { channel.current = null; connection.close() }
  }, [reverifyIdentity])

  const login = useCallback(async (email: string, password: string) => {
    cancelInFlight()
    const generation = getAuthGeneration()
    let user: AuthSession
    try {
      user = await api.login(email, password)
    } catch (error) {
      if (generation === getAuthGeneration()) {
        if (state === 'loading') setAttempt(n => n + 1)
        void queryClient.invalidateQueries()
      }
      throw error
    }
    if (generation !== getAuthGeneration()) {
      reverifyIdentity(true)
      return
    }
    clearIdentity()
    setSession(user)
    setState('authenticated')
    channel.current?.postMessage('changed')
  }, [cancelInFlight, clearIdentity, queryClient, reverifyIdentity, state])

  const logout = useCallback(async () => {
    const generation = getAuthGeneration()
    await api.logout()
    if (generation !== getAuthGeneration()) {
      reverifyIdentity(true)
      return
    }
    clearIdentity()
    setSession(null)
    setState('anonymous')
    channel.current?.postMessage('changed')
  }, [clearIdentity, reverifyIdentity])

  const value = useMemo(() => ({
    session, state, login, logout, retry: () => { setState('loading'); setAttempt(n => n + 1) },
  }), [session, state, login, logout])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const value = useContext(AuthContext)
  if (!value) throw new Error('AuthProvider is required')
  return value
}
