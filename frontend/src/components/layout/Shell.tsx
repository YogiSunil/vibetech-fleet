import { useRef, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { BarChart3, Calculator, ChevronDown, ChevronLeft, ChevronRight, CircleDollarSign,
  ClipboardList, CreditCard, LayoutDashboard, LogOut, Menu, Settings, Truck, Users, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useAuth } from '@/features/auth/auth'
import { useTheme } from '@/providers/theme'

const groups = [
  { title: 'OVERVIEW', links: [{ name: 'Dashboard', to: '/dashboard', icon: LayoutDashboard }] },
  { title: 'OPERATIONS', links: [
    { name: 'Fleet', to: '/fleet', icon: Truck }, { name: 'Loads', to: '/loads', icon: ClipboardList },
    { name: 'Customers', to: '/customers', icon: Users },
  ] },
  { title: 'FINANCE', links: [
    { name: 'Invoices', to: '/invoices', icon: CreditCard }, { name: 'Expenses', to: '/expenses', icon: CircleDollarSign },
    { name: 'Rate Calculator', to: '/rate-calculator', icon: Calculator },
  ] },
  { title: 'ADMINISTRATION', links: [{ name: 'Settings', to: '/settings', icon: Settings, admin: true }] },
]

function Navigation({ collapsed, onNavigate }: { collapsed?: boolean; onNavigate?: () => void }) {
  const { session } = useAuth()
  return <nav aria-label="Main navigation" className="nav-groups">
    {groups.map(group => {
      const links = group.links.filter(link => !('admin' in link && link.admin) || session?.user.role === 'admin')
      if (!links.length) return null
      return <div className="nav-group" key={group.title}>
        {!collapsed && <div className="nav-heading">{group.title}</div>}
        {links.map(({ name, to, icon: Icon }) => <NavLink key={to} to={to} onClick={onNavigate}
          title={collapsed ? name : undefined} className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
          <Icon size={18} /><span className={collapsed ? 'sr-only' : ''}>{name}</span>
        </NavLink>)}
      </div>
    })}
  </nav>
}

function Brand({ collapsed = false }: { collapsed?: boolean }) {
  return <div className="brand shell-brand"><span className="brand-mark">V</span>{!collapsed && <span>VibeTech <strong>Fleet</strong></span>}</div>
}

function ThemeToggle() {
  const { theme, setTheme } = useTheme()
  return <label className="theme-control"><span className="sr-only">Appearance</span>
    <select value={theme} onChange={event => setTheme(event.target.value as 'light' | 'dark' | 'system')} aria-label="Appearance">
      <option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option>
    </select>
  </label>
}

export function Shell() {
  const { session, logout } = useAuth()
  const [collapsed, setCollapsed] = useState(false)
  const [logoutError, setLogoutError] = useState('')
  const drawer = useRef<HTMLDialogElement>(null)
  const location = useLocation()
  const name = location.pathname.split('/')[1]?.replaceAll('-', ' ') || 'dashboard'
  if (!session) return null
  const closeDrawer = () => drawer.current?.close()
  const signOut = async () => {
    setLogoutError('')
    try { await logout() } catch { setLogoutError('Sign out failed. Please try again.') }
  }
  return <div className={`app-shell ${collapsed ? 'sidebar-collapsed' : ''}`}>
    <aside className="sidebar"><Brand collapsed={collapsed} /><Navigation collapsed={collapsed} />
      <div className="sidebar-footer">{!collapsed && <div><BarChart3 size={15} /><span>OPERATIONS PLATFORM</span></div>}
        <button type="button" className="collapse-button" aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} onClick={() => setCollapsed(!collapsed)}>
          {collapsed ? <ChevronRight size={17} /> : <ChevronLeft size={17} />}
        </button>
      </div>
    </aside>
    <dialog ref={drawer} className="mobile-drawer" aria-label="Navigation">
      <div className="drawer-top"><Brand /><button type="button" aria-label="Close navigation" onClick={closeDrawer}><X /></button></div>
      <Navigation onNavigate={closeDrawer} />
    </dialog>
    <div className="main-column">
      <header className="topbar"><div className="topbar-left"><button className="mobile-menu" type="button" aria-label="Open navigation" onClick={() => drawer.current?.showModal()}><Menu size={21} /></button>
        <span className="breadcrumb">Workspace</span><span className="breadcrumb-separator">/</span><span className="breadcrumb-current">{name}</span></div>
        <div className="topbar-actions"><ThemeToggle /><div className="topbar-divider" />
          <details className="user-menu"><summary><span className="avatar">{session.user.first_name.charAt(0)}{session.user.last_name.charAt(0)}</span>
            <span className="user-meta"><strong>{session.user.first_name} {session.user.last_name}</strong><small>{session.user.role}</small></span><ChevronDown size={15} /></summary>
            <div className="user-dropdown"><strong>{session.organization.name}</strong><span>{session.user.email}</span><button type="button" onClick={signOut}><LogOut size={15} /> Sign out</button>{logoutError && <p role="alert">{logoutError}</p>}</div>
          </details></div>
      </header>
      <main className="page-content"><Outlet /></main>
    </div>
  </div>
}

export function Placeholder({ title }: { title: string }) {
  return <div className="page"><div className="page-heading"><div><span className="eyebrow">WORKSPACE</span><h1>{title}</h1><p className="muted">This section is under development.</p></div></div>
    <div className="panel placeholder"><span className="placeholder-icon"><Settings size={24} /></span><h2>{title} is coming soon</h2><p>Management features for this section will be added in a future release.</p>
      <Button variant="outline" asChild><NavLink to="/dashboard">Back to dashboard</NavLink></Button></div></div>
}
