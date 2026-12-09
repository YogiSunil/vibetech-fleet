import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Activity, ArrowDownLeft, ArrowUpRight, Banknote, CalendarDays, CircleDollarSign, Truck, Wallet } from 'lucide-react'
import { Area, AreaChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Button } from '@/components/ui/button'
import { EmptyState, ErrorState, LoadingSkeleton, StatusBadge } from '@/components/shared/States'
import { useAuth } from '@/features/auth/auth'
import { api } from '@/lib/api'
import { currentMonth, decimal, localToday, money, previousMonth, validRange } from '@/lib/format'
import type { OperationalMetrics, Receivables, TruckPerformanceResponse } from '@/types/api'

function Metric({ label, value, note, icon: Icon }: { label: string; value: string; note: string; icon: typeof Truck }) {
  return <div className="metric-card"><div className="metric-top"><span>{label}</span><span className="metric-icon"><Icon size={17} /></span></div>
    <strong>{value}</strong><small>{note}</small></div>
}

function Panel({ title, description, children }: { title: string; description?: string; children: React.ReactNode }) {
  return <section className="panel"><div className="panel-head"><div><h2>{title}</h2>{description && <p>{description}</p>}</div></div>{children}</section>
}

function FleetStatus({ data }: { data: OperationalMetrics }) {
  const items = [
    { name: 'Available', value: data.available_trucks, color: '#16a34a' },
    { name: 'Dispatched', value: data.dispatched_trucks, color: '#4f46e5' },
    { name: 'Maintenance', value: data.maintenance_trucks, color: '#d97706' },
    { name: 'Inactive', value: data.inactive_trucks, color: '#94a3b8' },
  ]
  const total = items.reduce((sum, item) => sum + item.value, 0)
  return <Panel title="Fleet status" description="Current snapshot of all trucks">
    {total === 0 ? <EmptyState message="No trucks have been added yet." /> : <div className="distribution">
      <div className="donut"><ResponsiveContainer width="100%" height={170}><PieChart><Pie data={items} dataKey="value" nameKey="name" innerRadius={49} outerRadius={72} paddingAngle={2} stroke="none" isAnimationActive={false}>
        {items.map(item => <Cell key={item.name} fill={item.color} />)}</Pie><Tooltip /></PieChart></ResponsiveContainer><div className="donut-center"><strong>{total}</strong><span>trucks</span></div></div>
      <ul className="legend-list">{items.map(item => <li key={item.name}><span><i style={{ backgroundColor: item.color }} />{item.name}</span><strong>{item.value}</strong></li>)}</ul>
    </div>}
  </Panel>
}

function ReceivablesPanel({ data, currency }: { data: Receivables; currency: string }) {
  const parts = [{ name: 'Not overdue', value: Number(data.not_overdue_receivables), color: '#4f46e5' },
    { name: 'Overdue', value: Number(data.overdue_receivables), color: '#d97706' }]
  return <Panel title="Receivables" description={`Current snapshot · as of ${data.business_date}`}>
    {Number(data.outstanding_receivables) === 0 ? <EmptyState message="No outstanding receivables." /> : <div className="distribution">
      <div className="donut"><ResponsiveContainer width="100%" height={170}><PieChart><Pie data={parts} dataKey="value" nameKey="name" innerRadius={49} outerRadius={72} stroke="none" isAnimationActive={false}>
        {parts.map(item => <Cell key={item.name} fill={item.color} />)}</Pie><Tooltip formatter={(value) => money(String(value), currency)} /></PieChart></ResponsiveContainer></div>
      <ul className="legend-list"><li><span><i style={{ backgroundColor: '#4f46e5' }} />Not overdue</span><strong>{money(data.not_overdue_receivables, currency)}</strong></li>
        <li><span><i style={{ backgroundColor: '#d97706' }} />Overdue</span><strong>{money(data.overdue_receivables, currency)}</strong></li>
        <li><span>Disputed (overlaps)</span><strong>{money(data.disputed_outstanding_balance, currency)}</strong></li></ul>
    </div>}
    <div className="panel-footer">{data.unpaid_invoice_count} unpaid · {data.partially_paid_invoice_count} partially paid · {data.paid_invoice_count} paid</div>
  </Panel>
}

function PerformanceTable({ data, currency, offset, setOffset }: { data: TruckPerformanceResponse; currency: string; offset: number; setOffset: (offset: number) => void }) {
  return <Panel title="Truck performance" description="Selected period · direct contribution excludes unallocated expenses">
    {!data.items.length ? <EmptyState message="No trucks to display." /> : <div className="table-scroll"><table><thead><tr>
      <th>Truck</th><th>Status</th><th>Loads</th><th>Earned revenue</th><th>Operating expenses</th><th>Direct contribution</th><th>Known miles</th><th>Revenue / mi</th><th>Cost / mi</th>
    </tr></thead><tbody>{data.items.map(item => <tr key={item.truck_id}><td><strong>{item.unit_number}</strong></td><td><StatusBadge status={item.status} /></td>
      <td>{item.delivered_load_count}</td><td>{money(item.earned_revenue, currency)}</td><td>{money(item.operating_expenses, currency)}</td>
      <td>{money(item.recorded_direct_contribution, currency)}</td><td>{decimal(item.known_complete_miles)}{item.incomplete_mileage_count > 0 && <span className="incomplete" title={`${item.incomplete_mileage_count} loads have incomplete mileage`}> *</span>}</td>
      <td>{item.revenue_per_mile === null ? 'Unavailable' : money(item.revenue_per_mile, currency, 4)}</td>
      <td>{item.operating_cost_per_mile === null ? 'Unavailable' : money(item.operating_cost_per_mile, currency, 4)}</td></tr>)}</tbody></table></div>}
    <div className="table-footer"><span>* Per-mile metrics are unavailable when mileage is incomplete or zero. Unallocated operating expenses: {money(data.unallocated_operating_expenses, currency)}.</span>
      <div className="pagination"><Button variant="outline" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 20))}>Previous</Button>
        <span>{data.total ? offset + 1 : 0}–{Math.min(offset + data.items.length, data.total)} of {data.total}</span>
        <Button variant="outline" size="sm" disabled={offset + data.items.length >= data.total} onClick={() => setOffset(offset + 20)}>Next</Button></div></div>
  </Panel>
}

export function Dashboard() {
  const { session } = useAuth()
  if (!session) throw new Error('Authenticated session required')
  const today = localToday(session.organization.timezone)
  const [range, setRange] = useState(() => currentMonth(today))
  const [draft, setDraft] = useState(range)
  const [truck, setTruck] = useState('')
  const [offset, setOffset] = useState(0)
  const [rangeError, setRangeError] = useState('')
  const admin = session.user.role === 'admin'
  const identity = `${session.organization.id}:${session.user.id}`
  const query = useMemo(() => {
    const params = new URLSearchParams({ start_date: range.start, end_date: range.end })
    if (truck) params.set('truck_id', truck)
    return params.toString()
  }, [range, truck])
  const receivableQuery = truck ? new URLSearchParams({ truck_id: truck }).toString() : ''
  const summary = useQuery({ queryKey: ['summary', identity, query], queryFn: ({ signal }) => api.summary(query, signal), retry: false })
  const list = useQuery({ queryKey: ['truck-list', identity], queryFn: ({ signal }) => api.trucks(signal), retry: false })
  const performance = useQuery({ queryKey: ['performance', identity, query, offset], queryFn: ({ signal }) => api.performance(`${query}&limit=20&offset=${offset}`, signal), enabled: admin, retry: false })
  const activity = useQuery({ queryKey: ['activity', identity, query], queryFn: ({ signal }) => api.activity(query, signal), enabled: admin, retry: false })
  const receivables = useQuery({ queryKey: ['receivables', identity, receivableQuery], queryFn: ({ signal }) => api.receivables(receivableQuery, signal), enabled: admin, retry: false })
  const apply = () => {
    if (!validRange(draft.start, draft.end)) { setRangeError('Choose a valid date range of at most 366 days.'); return }
    setRangeError(''); setRange(draft); setOffset(0)
  }
  const preset = (next: { start: string; end: string }) => { setDraft(next); setRange(next); setRangeError(''); setOffset(0) }
  const financial = summary.data?.financial
  const operational = summary.data?.operational
  const currency = session.organization.currency
  return <div className="page dashboard">
    <div className="page-heading"><div><span className="eyebrow">OVERVIEW</span><h1>Dashboard</h1><p className="muted">A clear view of your fleet at {session.organization.name}.</p></div>
      <div className="header-chip"><CalendarDays size={15} /> {session.organization.timezone}</div></div>
    <div className="filter-bar">
      <div className="filter-presets"><button type="button" onClick={() => preset(currentMonth(today))}>This month</button><button type="button" onClick={() => preset(previousMonth(today))}>Last month</button></div>
      <div className="filter-fields"><label>From<input type="date" value={draft.start} onChange={event => setDraft({ ...draft, start: event.target.value })} /></label>
        <label>To<input type="date" value={draft.end} onChange={event => setDraft({ ...draft, end: event.target.value })} /></label>
        <Button variant="outline" size="sm" onClick={apply}>Apply</Button>
        <label>Truck<select value={truck} onChange={event => { setTruck(event.target.value); setOffset(0) }}><option value="">All trucks</option>
          {list.data?.map(item => <option value={item.id} key={item.id}>{item.unit_number}</option>)}</select></label></div>
      {rangeError && <p className="field-error" role="alert">{rangeError}</p>}
      {list.isError && <div className="filter-error" role="alert">Truck filter unavailable. <button onClick={() => list.refetch()}>Retry</button></div>}
    </div>
    {summary.isLoading && <LoadingSkeleton label="Loading dashboard" />}
    {summary.isError && <ErrorState retry={() => summary.refetch()} message="Dashboard summary is unavailable." />}
    {summary.data && <>
      {admin && !financial && <ErrorState retry={() => summary.refetch()} message="Financial summary is unavailable." />}
      {admin && financial && <><div className="section-title"><div><h2>Financial overview</h2><p>Activity in the selected period, except where noted.</p></div><span className="section-label">PERIOD ACTIVITY</span></div>
        <div className="metrics-grid"><Metric label="Earned revenue" value={money(financial.earned_revenue, currency)} note="Delivered loads" icon={ArrowUpRight} />
          <Metric label="Invoiced revenue" value={money(financial.invoiced_revenue, currency)} note="Non-void invoices issued" icon={CircleDollarSign} />
          <Metric label="Cash collected" value={money(financial.cash_collected, currency)} note="Payments received" icon={Banknote} />
          <Metric label="Outstanding receivables" value={money(financial.current_outstanding_receivables, currency)} note="Current snapshot" icon={Wallet} /></div>
        <div className="financial-strip"><div><span>Operating expenses</span><strong>{money(financial.operating_expenses, currency)}</strong></div>
          <div><span>Recorded operating surplus</span><strong>{money(financial.recorded_operating_surplus, currency)}</strong></div>
          <div><span>Cash outflows</span><strong>{money(financial.total_recorded_cash_outflows, currency)}</strong></div>
          <div><span>Recorded cash movement</span><strong>{money(financial.recorded_cash_movement, currency)}</strong></div>
          <div><span>Overdue receivables · current</span><strong>{money(financial.current_overdue_receivables, currency)}</strong></div></div></>}
      {operational && <><div className="section-title"><div><h2>Fleet operations</h2><p>Current status snapshot and completed-load activity.</p></div><span className="section-label">CURRENT STATUS</span></div>
        <div className="metrics-grid operational-grid"><Metric label="Active trucks" value={String(operational.total_active_trucks)} note={`${operational.available_trucks} available now`} icon={Truck} />
          <Metric label="Loads in transit" value={String(operational.in_transit_loads)} note="Current snapshot" icon={Activity} />
          <Metric label="Completed loads" value={String(operational.completed_loads_in_period)} note="Selected period" icon={ArrowDownLeft} />
          <Metric label="Booked loads" value={String(operational.booked_loads)} note={`${operational.cancelled_loads} cancelled · current`} icon={CalendarDays} /></div></>}
    </>}
    <div className="dashboard-grid">
      {admin && <Panel title="Revenue and expenses" description="Earned revenue and recorded operating expenses · selected period">
        {activity.isLoading ? <LoadingSkeleton /> : activity.isError ? <ErrorState retry={() => activity.refetch()} /> :
          activity.data && activity.data.buckets.some(bucket => Number(bucket.earned_revenue) !== 0 || Number(bucket.operating_expenses) !== 0) ?
            <div className="chart" role="img" aria-label="Earned revenue and operating expenses over the selected period">
              <ResponsiveContainer width="100%" height={240}><AreaChart data={activity.data.buckets.map(bucket => ({ ...bucket, revenue: Number(bucket.earned_revenue), expenses: Number(bucket.operating_expenses) }))}>
                <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 4" vertical={false} /><XAxis dataKey="date" tickLine={false} axisLine={false} tick={{ fontSize: 11, fill: 'var(--chart-text)' }} minTickGap={20} />
                <YAxis tickLine={false} axisLine={false} tick={{ fontSize: 11, fill: 'var(--chart-text)' }} width={65} />
                <Tooltip formatter={(value) => money(String(value), currency)} /><Legend formatter={(value) => <span className="chart-legend-label">{value}</span>} />
                <Area type="linear" dataKey="revenue" name="Earned revenue" stroke="#4f46e5" fill="#4f46e5" fillOpacity={0.09} strokeWidth={2} isAnimationActive={false} />
                <Area type="linear" dataKey="expenses" name="Operating expenses" stroke="#d97706" fill="#d97706" fillOpacity={0.05} strokeWidth={2} isAnimationActive={false} />
              </AreaChart></ResponsiveContainer>
            </div> : <EmptyState message="No revenue or expense activity in this period." />}
      </Panel>}
      {operational && <FleetStatus data={operational} />}
      {admin && <>{receivables.isLoading ? <Panel title="Receivables"><LoadingSkeleton /></Panel> : receivables.isError ? <Panel title="Receivables"><ErrorState retry={() => receivables.refetch()} /></Panel> :
        receivables.data && <ReceivablesPanel data={receivables.data} currency={currency} />}</>}
    </div>
    {admin && (performance.isLoading ? <Panel title="Truck performance"><LoadingSkeleton /></Panel> :
      performance.isError ? <Panel title="Truck performance"><ErrorState retry={() => performance.refetch()} /></Panel> :
        performance.data && <PerformanceTable data={performance.data} currency={currency} offset={offset} setOffset={setOffset} />)}
    <p className="dashboard-note">Recorded figures are not audited profit or a bank balance. Snapshots can change between requests.</p>
  </div>
}
