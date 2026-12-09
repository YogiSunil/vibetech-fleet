import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { EmptyState, ErrorState, LoadingSkeleton } from '@/components/shared/States'
import { useAuth } from '@/features/auth/auth'
import { displayTime } from '@/features/loads/datetime'
import type { Load, TruckOption } from '@/features/loads/data'
import { request } from '@/lib/api'
import { money } from '@/lib/format'
import { categories, categoryLabel, classifications, classificationLabel, useExpenseReferences, type Expense, type Page } from './data'
import { ExpenseForm } from './ExpenseForm'

function ExpenseDetail({ id, trucks, loads, onClose, onSaved }: {
  id: string; trucks: TruckOption[]; loads: Load[]; onClose: () => void; onSaved: (warning?: string) => void
}) {
  const { session } = useAuth()
  if (!session) throw new Error('Authenticated session required')
  const identity = `${session.organization.id}:${session.user.id}`
  const [editing, setEditing] = useState(false)
  const query = useQuery({ queryKey: ['expense', identity, id], queryFn: ({ signal }) => request<Expense>(`/expenses/${id}`, { signal }), retry: false })
  if (query.isLoading) return <LoadingSkeleton label="Loading expense details" />
  if (query.isError || !query.data) return <section className="panel"><ErrorState message="Expense details are unavailable." retry={() => { void query.refetch() }} /><Button variant="outline" onClick={onClose}>Close</Button></section>
  const item = query.data
  const truck = trucks.find(option => option.id === item.truck_id)
  const effective = trucks.find(option => option.id === item.effective_truck_id)
  const load = loads.find(option => option.id === item.load_id)
  return <section className="panel detail-section"><h2>Expense details</h2>
    {editing && <ExpenseForm expense={item} trucks={trucks} loads={loads} onClose={() => setEditing(false)} onSaved={warning => { setEditing(false); onSaved(warning) }} />}
    <dl><div><dt>Amount</dt><dd>{money(item.amount, session.organization.currency)}</dd></div><div><dt>Expense date</dt><dd>{item.expense_date}</dd></div>
      <div><dt>Category</dt><dd>{categoryLabel(item.category)}</dd></div><div><dt>Financial classification</dt><dd>{classificationLabel(item.financial_classification)}</dd></div>
      <div><dt>Vendor</dt><dd>{item.vendor ?? 'Unavailable'}</dd></div><div><dt>Description</dt><dd>{item.description ?? 'Unavailable'}</dd></div>
      <div><dt>Payment method</dt><dd>{item.payment_method ?? 'Unavailable'}</dd></div><div><dt>Reference number</dt><dd>{item.reference_number ?? 'Unavailable'}</dd></div>
      <div><dt>Explicit truck</dt><dd>{item.truck_id ? truck?.unit_number ?? 'Unavailable' : 'None'}</dd></div>
      <div><dt>Load</dt><dd>{item.load_id ? load?.load_number ?? 'Unavailable' : 'None'}</dd></div>
      <div><dt>Effective truck</dt><dd>{item.effective_truck_id ? effective?.unit_number ?? 'Unavailable' : item.load_id ? 'Unassigned' : 'Company-level'}</dd></div>
      <div><dt>Recorded by user ID</dt><dd>{item.recorded_by}</dd></div>
      <div><dt>Created</dt><dd>{displayTime(item.created_at, session.organization.timezone)}</dd></div><div><dt>Updated</dt><dd>{displayTime(item.updated_at, session.organization.timezone)}</dd></div></dl>
    <div className="management-actions">{item.effective_truck_id && <Button asChild size="sm" variant="outline"><Link to={`/fleet/${item.effective_truck_id}`}>View truck</Link></Button>}
      {item.load_id && <Button asChild size="sm" variant="outline"><Link to={`/loads/${item.load_id}`}>View load</Link></Button>}
      {session.user.role === 'admin' && !editing && <Button size="sm" onClick={() => setEditing(true)}>Edit expense</Button>}
      <Button size="sm" variant="outline" onClick={onClose}>Close details</Button></div>
  </section>
}

export function Expenses() {
  const { session } = useAuth()
  if (!session) throw new Error('Authenticated session required')
  const identity = `${session.organization.id}:${session.user.id}`
  const admin = session.user.role === 'admin'
  const [creating, setCreating] = useState(false)
  const [selected, setSelected] = useState('')
  const [notice, setNotice] = useState('')
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [classification, setClassification] = useState('')
  const [truck, setTruck] = useState('')
  const [load, setLoad] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [recordedBy, setRecordedBy] = useState('')
  const [offset, setOffset] = useState(0)
  const refs = useExpenseReferences(identity)
  const params = new URLSearchParams({ limit: '20', offset: String(offset) })
  for (const [key, value] of Object.entries({ search: search.trim(), category, financial_classification: classification, truck_id: truck,
    load_id: load, expense_from: from, expense_to: to, recorded_by: admin ? recordedBy.trim() : '' })) if (value) params.set(key, value)
  const validDates = !from || !to || from <= to
  const validUser = !admin || !recordedBy.trim() || /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(recordedBy.trim())
  const query = useQuery({ queryKey: ['expenses', identity, params.toString()], enabled: validDates && validUser,
    queryFn: ({ signal }) => request<Page<Expense>>(`/expenses?${params}`, { signal }), retry: false })
  const available = !!refs.trucks.data && !!refs.loads.data
  return <div className="page"><div className="page-heading"><div><span className="eyebrow">FINANCIAL</span><h1>Expenses</h1>
    <p className="muted">{admin ? 'Manage recorded expenses and other cash outflows.' : 'Record expenses and view your own records.'}</p></div>
    <Button disabled={!available} onClick={() => { setNotice(''); setSelected(''); setCreating(true) }}>Add expense</Button></div>
    {notice && <p role="status">{notice}</p>}
    {(refs.trucks.isError || refs.loads.isError) && <ErrorState message="Truck or load options are unavailable." retry={() => { void refs.trucks.refetch(); void refs.loads.refetch() }} />}
    {(refs.trucks.isLoading || refs.loads.isLoading) && <LoadingSkeleton label="Loading expense options" />}
    {available && creating && <ExpenseForm trucks={refs.trucks.data!} loads={refs.loads.data!} onClose={() => setCreating(false)} onSaved={warning => { setCreating(false); setNotice(warning ?? 'Expense recorded.') }} />}
    {available && selected && <ExpenseDetail key={selected} id={selected} trucks={refs.trucks.data!} loads={refs.loads.data!} onClose={() => setSelected('')} onSaved={warning => setNotice(warning ?? 'Expense updated.')} />}
    <section className="panel" aria-label="Expense list"><div className="management-toolbar">
      <label>Search<input value={search} maxLength={100} onChange={event => { setSearch(event.target.value); setOffset(0) }} placeholder="Vendor, description or reference" /></label>
      <label>Category<select value={category} onChange={event => { setCategory(event.target.value); setOffset(0) }}><option value="">All categories</option>{categories.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>Classification<select value={classification} onChange={event => { setClassification(event.target.value); setOffset(0) }}><option value="">All classifications</option>{classifications.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>Truck<select value={truck} onChange={event => { setTruck(event.target.value); setOffset(0) }}><option value="">All trucks</option>{refs.trucks.data?.map(item => <option key={item.id} value={item.id}>{item.unit_number}</option>)}</select></label>
      <label>Load<select value={load} onChange={event => { setLoad(event.target.value); setOffset(0) }}><option value="">All loads</option>{refs.loads.data?.map(item => <option key={item.id} value={item.id}>{item.load_number}</option>)}</select></label>
      <label>From<input type="date" value={from} onChange={event => { setFrom(event.target.value); setOffset(0) }} /></label>
      <label>To<input type="date" value={to} onChange={event => { setTo(event.target.value); setOffset(0) }} /></label>
      {admin && <label>Recorded by user ID<input value={recordedBy} onChange={event => { setRecordedBy(event.target.value); setOffset(0) }} /></label>}
    </div>
    {!validDates ? <p role="alert" className="field-error">The end date must not precede the start date.</p> :
      !validUser ? <p role="alert" className="field-error">Enter a valid user ID.</p> :
        query.isLoading ? <LoadingSkeleton label="Loading expenses" /> : query.isError || !query.data ? <ErrorState message="Expenses are unavailable." retry={() => { void query.refetch() }} /> :
          !query.data.items.length ? <EmptyState message="No expenses found." /> :
            <div className="table-scroll"><table><thead><tr><th>Date</th><th>Category</th><th>Classification</th><th>Amount</th><th>Vendor</th><th>Truck</th><th>Load</th><th>Payment method</th><th>Description</th><th>Recorded by</th><th>Details</th></tr></thead>
              <tbody>{query.data.items.map(item => <tr key={item.id}><td>{item.expense_date}</td><td>{categoryLabel(item.category)}</td><td>{classificationLabel(item.financial_classification)}</td>
                <td>{money(item.amount, session.organization.currency)}</td><td>{item.vendor ?? '—'}</td>
                <td>{item.effective_truck_id ? refs.trucks.data?.find(option => option.id === item.effective_truck_id)?.unit_number ?? 'Unavailable' : item.load_id ? 'Unassigned' : 'Company-level'}</td>
                <td>{item.load_id ? refs.loads.data?.find(option => option.id === item.load_id)?.load_number ?? 'Unavailable' : '—'}</td>
                <td>{item.payment_method ?? '—'}</td><td>{item.description ?? '—'}</td><td>{item.recorded_by}</td><td><Button size="sm" variant="outline" disabled={!available}
                  aria-label={`View expense ${item.id}`} onClick={() => { setCreating(false); setNotice(''); setSelected(item.id) }}>View</Button></td></tr>)}</tbody></table></div>}
    {validDates && validUser && query.data && <div className="table-footer"><span>{query.data.total} total</span><div className="pagination">
      <Button size="sm" variant="outline" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - 20))}>Previous</Button>
      <Button size="sm" variant="outline" disabled={!query.data.items.length || offset + query.data.items.length >= query.data.total} onClick={() => setOffset(offset + 20)}>Next</Button>
    </div></div>}
    </section>
  </div>
}
