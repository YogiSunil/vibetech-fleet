import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { Shell, Placeholder } from '@/components/layout/Shell'
import { LoadingSkeleton } from '@/components/shared/States'
import { Button } from '@/components/ui/button'
import { Login } from '@/features/auth/Login'
import { Customers } from '@/features/customers/Customers'
import { Fleet, TruckDetail } from '@/features/fleet/Fleet'
import { Loads, LoadDetail } from '@/features/loads/Loads'
import { Invoices, InvoiceDetail } from '@/features/invoices/Invoices'
import { Expenses } from '@/features/expenses/Expenses'
import { RateCalculator } from '@/features/rate-calculator/RateCalculator'
import { Settings } from '@/features/settings/Settings'
import { Team } from '@/features/settings/Team'
import { useAuth } from '@/features/auth/auth'

const Dashboard = lazy(() => import('@/features/dashboard/Dashboard').then(module => ({ default: module.Dashboard })))

function ProtectedRoute() {
  const auth = useAuth()
  if (auth.state === 'loading') return <main className="screen-center"><LoadingSkeleton label="Checking your session" /></main>
  if (auth.state === 'error') return <main className="screen-center"><div><p>Unable to check your session.</p><Button onClick={auth.retry}>Try again</Button></div></main>
  if (auth.state === 'anonymous') return <Navigate to="/login" replace />
  return <Shell />
}

function AdminOnly({ children }: { children: React.ReactNode }) {
  const { session } = useAuth()
  return session?.user.role === 'admin' ? children : <div className="page"><div className="panel placeholder"><h1>Access restricted</h1><p>Administrator access is required.</p></div></div>
}

export default function App() {
  return <Routes>
    <Route path="/login" element={<Login />} />
    <Route element={<ProtectedRoute />}>
      <Route index element={<Navigate to="/dashboard" replace />} />
      <Route path="/dashboard" element={<Suspense fallback={<LoadingSkeleton label="Loading dashboard" />}><Dashboard /></Suspense>} />
      <Route path="/fleet" element={<Fleet />} />
      <Route path="/fleet/:id" element={<TruckDetail />} />
      <Route path="/customers" element={<Customers />} />
      <Route path="/loads" element={<Loads />} />
      <Route path="/loads/:id" element={<LoadDetail />} />
      <Route path="/invoices" element={<Invoices />} />
      <Route path="/invoices/:id" element={<InvoiceDetail />} />
      <Route path="/expenses" element={<Expenses />} />
      <Route path="/rate-calculator" element={<RateCalculator />} />
      <Route path="/settings" element={<Settings />} />
      <Route path="/settings/users" element={<AdminOnly><Team /></AdminOnly>} />
      <Route path="*" element={<Placeholder title="Page not found" />} />
    </Route>
  </Routes>
}
