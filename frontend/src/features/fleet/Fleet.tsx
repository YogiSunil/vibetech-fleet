import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { EmptyState, ErrorState, LoadingSkeleton, StatusBadge } from '@/components/shared/States'
import { useAuth } from '@/features/auth/auth'
import { ApiError, getAuthGeneration, request } from '@/lib/api'
import { TruckForm } from './TruckForm'
import type { Truck, TruckStatus } from './TruckForm'
import { refreshFleet } from './queries'

interface TruckPage { items: Truck[]; total: number }
type Profile = Pick<Truck, 'average_mpg' | 'fixed_cost_per_day' | 'maintenance_cost_per_mile' | 'driver_pay_type' | 'driver_pay_rate'>

export function Fleet() {
  const { session } = useAuth()
  const navigate = useNavigate()
  const identity = `${session?.organization.id}:${session?.user.id}`
  const admin = session?.user.role === 'admin'
  const [creating, setCreating] = useState(false)
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [equipment, setEquipment] = useState('')
  const [offset, setOffset] = useState(0)
  const params = new URLSearchParams({ limit: '20', offset: String(offset) })
  if (search.trim()) params.set('search', search.trim())
  if (status) params.set('status', status)
  if (equipment) params.set('equipment_type', equipment)
  const query = useQuery({
    queryKey: ['fleet', identity, params.toString()],
    queryFn: ({ signal }) => request<TruckPage>(`/trucks?${params}`, { signal }),
    retry: false,
  })
  return <div className="page">
    <div className="page-heading"><div><span className="eyebrow">OPERATIONS</span><h1>Fleet</h1><p className="muted">Manage and monitor your organization's trucks.</p></div>
      {admin && <Button onClick={() => setCreating(true)}>Add truck</Button>}</div>
    {admin && creating && <TruckForm onCancel={() => setCreating(false)} onSaved={truck => navigate(`/fleet/${truck.id}`)} />}
    <section className="panel" aria-label="Fleet list">
      <div className="management-toolbar">
        <label>Search<input value={search} maxLength={100} onChange={event => { setSearch(event.target.value); setOffset(0) }} placeholder="Search trucks" /></label>
        <label>Status<select value={status} onChange={event => { setStatus(event.target.value); setOffset(0) }}><option value="">All statuses</option><option value="available">Available</option><option value="dispatched">Dispatched</option><option value="maintenance">Maintenance</option><option value="inactive">Inactive</option></select></label>
        <label>Equipment type<select value={equipment} onChange={event => { setEquipment(event.target.value); setOffset(0) }}><option value="">All equipment</option><option value="straight_truck">Straight truck</option><option value="tractor">Tractor</option><option value="cargo_van">Cargo van</option><option value="other">Other</option></select></label>
      </div>
      {query.isLoading ? <LoadingSkeleton label="Loading trucks" /> : query.isError ? <ErrorState message="Fleet is unavailable." retry={() => query.refetch()} /> :
        query.data && (query.data.items.length === 0 ? <EmptyState message="No trucks found." /> :
          <div className="table-scroll"><table><thead><tr><th>Unit</th><th>Make and model</th><th>Year</th><th>Equipment</th><th>Status</th><th>Average MPG</th><th>Reefer</th><th>Liftgate</th><th>Details</th></tr></thead>
            <tbody>{query.data.items.map(truck => <tr key={truck.id}><td><strong>{truck.unit_number}</strong></td><td>{truck.make} {truck.model}</td><td>{truck.year}</td><td>{truck.equipment_type.replaceAll('_', ' ')}</td><td><StatusBadge status={truck.status} /></td><td>{truck.average_mpg ?? '—'}</td><td>{truck.has_reefer ? 'Yes' : 'No'}</td><td>{truck.has_liftgate ? 'Yes' : 'No'}</td><td><Button asChild size="sm" variant="outline"><Link to={`/fleet/${truck.id}`} aria-label={`View ${truck.unit_number}`}>View</Link></Button></td></tr>)}</tbody></table></div>)}
      {query.data && <div className="table-footer"><span>{query.data.items.length ? `${offset + 1}–${offset + query.data.items.length} of ${query.data.total}` : `${query.data.total} total`}</span><div className="pagination">
        <Button size="sm" variant="outline" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - 20))}>Previous</Button>
        <Button size="sm" variant="outline" disabled={offset + query.data.items.length >= query.data.total || !query.data.items.length} onClick={() => setOffset(offset + 20)}>Next</Button>
      </div></div>}
    </section>
  </div>
}

function Display({ label, value }: { label: string; value: string | number | null }) {
  return <div><dt>{label}</dt><dd>{value ?? '—'}</dd></div>
}

export function TruckDetail() {
  const { id = '' } = useParams()
  const { session } = useAuth()
  const client = useQueryClient()
  const identity = `${session?.organization.id}:${session?.user.id}`
  const admin = session?.user.role === 'admin'
  const [editing, setEditing] = useState(false)
  const [newStatus, setNewStatus] = useState<TruckStatus | ''>('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const truck = useQuery({ queryKey: ['truck', identity, id], queryFn: ({ signal }) => request<Truck>(`/trucks/${id}`, { signal }), retry: false })
  const profile = useQuery({ queryKey: ['truck-profile', identity, id], queryFn: ({ signal }) => request<Profile>(`/trucks/${id}/operating-profile`, { signal }), retry: false })
  const mutation = useMutation({ mutationFn: (status: TruckStatus) => request<Truck>(`/trucks/${id}/status`, { method: 'PATCH', body: JSON.stringify({ status }) }) })
  const updateStatus = async () => {
    if (!newStatus || !truck.data || newStatus === truck.data.status) return
    if (!window.confirm(`Change truck status to ${newStatus.replaceAll('_', ' ')}?`)) return
    setError(''); setNotice('')
    const generation = getAuthGeneration()
    try {
      await mutation.mutateAsync(newStatus)
      if (generation !== getAuthGeneration()) return
      await refreshFleet(client, identity)
      if (generation === getAuthGeneration()) { setNewStatus(''); setNotice('Truck status updated.') }
    } catch (failure) {
      if (generation !== getAuthGeneration()) return
      setError(failure instanceof ApiError && failure.status === 409
        ? 'This truck has an active load and cannot leave dispatched status.' : failure instanceof ApiError ? failure.message : 'Unable to update truck status.')
    }
  }
  if (truck.isLoading || profile.isLoading) return <LoadingSkeleton label="Loading truck details" />
  if (truck.isError || profile.isError || !truck.data || !profile.data)
    return <div className="page"><Link to="/fleet">← Back to fleet</Link><ErrorState message="Truck details are unavailable." retry={() => { void truck.refetch(); void profile.refetch() }} /></div>
  const item = truck.data
  const operating = profile.data
  return <div className="page">
    <Link to="/fleet">← Back to fleet</Link>
    <div className="page-heading"><div><span className="eyebrow">FLEET</span><h1>{item.unit_number}</h1><p className="muted">{item.year} {item.make} {item.model}</p></div>{admin && <Button onClick={() => { setNotice(''); setEditing(true) }}>Edit truck</Button>}</div>
    {notice && <p role="status">{notice}</p>}
    {admin && editing && <TruckForm key={item.id} truck={item} onCancel={() => setEditing(false)} onSaved={() => { setEditing(false); setNotice('Truck updated.') }} />}
    <div className="fleet-details">
      <section className="panel detail-section"><h2>Overview</h2><dl><Display label="Unit number" value={item.unit_number} /><Display label="Make" value={item.make} /><Display label="Model" value={item.model} /><Display label="Year" value={item.year} /><Display label="VIN" value={item.vin} /><Display label="License plate" value={item.license_plate} /><Display label="Registration state" value={item.registration_state} /><Display label="Ownership type" value={item.ownership_type} /><Display label="Notes" value={item.notes} /></dl></section>
      <section className="panel detail-section"><h2>Equipment specifications</h2><dl><Display label="Equipment type" value={item.equipment_type.replaceAll('_', ' ')} /><Display label="Fuel type" value={item.fuel_type} /><Display label="GVWR (lbs)" value={item.gvwr_lbs} /><Display label="Payload capacity (lbs)" value={item.payload_capacity_lbs} /><Display label="Odometer (miles)" value={item.odometer_miles != null && !Number.isSafeInteger(item.odometer_miles) ? 'Exceeds browser precision' : item.odometer_miles} /><Display label="Reefer" value={item.has_reefer ? 'Yes' : 'No'} /><Display label="Liftgate" value={item.has_liftgate ? 'Yes' : 'No'} /></dl></section>
      <section className="panel detail-section"><h2>Operating profile</h2><dl><Display label="Average MPG" value={operating.average_mpg} /><Display label="Fixed cost per day" value={operating.fixed_cost_per_day} /><Display label="Maintenance reserve per mile" value={operating.maintenance_cost_per_mile} /><Display label="Driver compensation type" value={operating.driver_pay_type?.replaceAll('_', ' ') ?? null} /><Display label="Driver compensation rate" value={operating.driver_pay_rate} /></dl></section>
      <section className="panel detail-section"><h2>Current status</h2><StatusBadge status={item.status} />
        {admin && <div className="management-actions"><label>New status <select value={newStatus} onChange={event => setNewStatus(event.target.value as TruckStatus | '')}><option value="">Select status</option><option value="available">Available</option><option value="dispatched">Dispatched</option><option value="maintenance">Maintenance</option><option value="inactive">Inactive</option></select></label>
          <Button disabled={!newStatus || newStatus === item.status || mutation.isPending} onClick={updateStatus}>{mutation.isPending ? 'Saving...' : 'Change status'}</Button></div>}
        {error && <p role="alert" className="field-error">{error}</p>}
      </section>
    </div>
  </div>
}
