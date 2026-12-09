import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { EmptyState, ErrorState, LoadingSkeleton, StatusBadge } from '@/components/shared/States'
import { useAuth } from '@/features/auth/auth'
import { ApiError, getAuthGeneration, request } from '@/lib/api'
import { money } from '@/lib/format'
import { displayTime, toUtc } from './datetime'
import { refreshLoads, useLoadReferences, type Load, type LoadStatus, type Page } from './data'
import { LoadForm } from './LoadForm'

function validZone(zone: string) {
  try { new Intl.DateTimeFormat('en', { timeZone: zone }); return !!zone }
  catch (error) { if (error instanceof RangeError) return false; throw error }
}

export function Loads() {
  const { session } = useAuth()
  const identity = `${session?.organization.id}:${session?.user.id}`
  const zone = session?.organization.timezone ?? ''
  const currency = session?.organization.currency ?? ''
  const navigate = useNavigate()
  const [creating, setCreating] = useState(false)
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [customer, setCustomer] = useState('')
  const [truck, setTruck] = useState('')
  const [pickupFrom, setPickupFrom] = useState('')
  const [pickupTo, setPickupTo] = useState('')
  const [deliveredFrom, setDeliveredFrom] = useState('')
  const [deliveredTo, setDeliveredTo] = useState('')
  const [offset, setOffset] = useState(0)
  const refs = useLoadReferences(identity)
  const params = new URLSearchParams({ limit: '20', offset: String(offset) })
  for (const [key, value] of Object.entries({ search: search.trim(), status, customer_id: customer, truck_id: truck,
    pickup_from: pickupFrom, pickup_to: pickupTo, delivered_from: deliveredFrom, delivered_to: deliveredTo })) {
    if (value) params.set(key, value)
  }
  const validDates = (!pickupFrom || !pickupTo || pickupFrom <= pickupTo) && (!deliveredFrom || !deliveredTo || deliveredFrom <= deliveredTo)
  const query = useQuery({ queryKey: ['loads', identity, params.toString()],
    queryFn: ({ signal }) => request<Page<Load>>(`/loads?${params}`, { signal }), retry: false, enabled: validDates })
  const busy = query.isLoading || refs.customers.isLoading || refs.trucks.isLoading
  const failed = query.isError || refs.customers.isError || refs.trucks.isError
  if (!validZone(zone)) return <div className="page"><p role="alert">The organization timezone is invalid. Contact an administrator.</p></div>
  return <div className="page">
    <div className="page-heading"><div><span className="eyebrow">OPERATIONS</span><h1>Loads</h1><p className="muted">Manage shipments and their lifecycle.</p></div>
      <Button disabled={!refs.customers.data || !refs.trucks.data} onClick={() => setCreating(true)}>Create load</Button></div>
    {creating && refs.customers.data && refs.trucks.data && <LoadForm customers={refs.customers.data} trucks={refs.trucks.data} onCancel={() => setCreating(false)} onSaved={load => navigate(`/loads/${load.id}`)} />}
    <section className="panel" aria-label="Load list"><div className="management-toolbar">
      <label>Search<input value={search} maxLength={100} onChange={event => { setSearch(event.target.value); setOffset(0) }} placeholder="Search loads" /></label>
      <label>Status<select value={status} onChange={event => { setStatus(event.target.value); setOffset(0) }}><option value="">All statuses</option><option value="booked">Booked</option><option value="in_transit">In transit</option><option value="delivered">Delivered</option><option value="cancelled">Cancelled</option></select></label>
      <label>Customer<select value={customer} onChange={event => { setCustomer(event.target.value); setOffset(0) }}><option value="">All customers</option>{refs.customers.data?.map(item => <option key={item.id} value={item.id}>{item.company_name}</option>)}</select></label>
      <label>Truck<select value={truck} onChange={event => { setTruck(event.target.value); setOffset(0) }}><option value="">All trucks</option>{refs.trucks.data?.map(item => <option key={item.id} value={item.id}>{item.unit_number}</option>)}</select></label>
      <label>Pickup from (UTC)<input type="date" value={pickupFrom} onChange={event => { setPickupFrom(event.target.value); setOffset(0) }} /></label>
      <label>Pickup to (UTC)<input type="date" value={pickupTo} onChange={event => { setPickupTo(event.target.value); setOffset(0) }} /></label>
      <label>Delivered from (UTC)<input type="date" value={deliveredFrom} onChange={event => { setDeliveredFrom(event.target.value); setOffset(0) }} /></label>
      <label>Delivered to (UTC)<input type="date" value={deliveredTo} onChange={event => { setDeliveredTo(event.target.value); setOffset(0) }} /></label>
    </div>
      {!validDates ? <p role="alert" className="field-error">The end date must not precede the start date.</p> : busy ? <LoadingSkeleton label="Loading loads" /> : failed ? <ErrorState message="Loads or assignment options are unavailable." retry={() => { void query.refetch(); void refs.customers.refetch(); void refs.trucks.refetch() }} /> :
        query.data && (query.data.items.length === 0 ? <EmptyState message="No loads found." /> :
          <div className="table-scroll"><table><thead><tr><th>Load</th><th>Broker load</th><th>Customer</th><th>Truck</th><th>Driver</th><th>Pickup</th><th>Delivery</th><th>Scheduled pickup</th><th>Scheduled delivery</th><th>Freight rate</th><th>Status</th><th>Details</th></tr></thead>
            <tbody>{query.data.items.map(item => <tr key={item.id}><td><strong>{item.load_number}</strong></td><td>{item.broker_load_number ?? '—'}</td>
              <td>{refs.customers.data?.find(option => option.id === item.customer_id)?.company_name ?? 'Unavailable'}</td><td>{item.truck_id ? refs.trucks.data?.find(option => option.id === item.truck_id)?.unit_number ?? 'Unavailable' : 'Unassigned'}</td>
              <td>{item.driver_name ?? '—'}</td><td>{item.pickup_address}</td><td>{item.delivery_address}</td><td>{displayTime(item.pickup_at, zone)}</td><td>{displayTime(item.delivery_at, zone)}</td>
              <td>{money(item.freight_rate, currency)}</td><td><StatusBadge status={item.status} /></td><td><Button asChild size="sm" variant="outline"><Link to={`/loads/${item.id}`} aria-label={`View ${item.load_number}`}>View</Link></Button></td></tr>)}</tbody></table></div>)}
      {validDates && query.data && <div className="table-footer"><span>{query.data.items.length ? `${offset + 1}–${offset + query.data.items.length} of ${query.data.total}` : `${query.data.total} total`}</span><div className="pagination">
        <Button size="sm" variant="outline" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - 20))}>Previous</Button>
        <Button size="sm" variant="outline" disabled={!query.data.items.length || offset + query.data.items.length >= query.data.total} onClick={() => setOffset(offset + 20)}>Next</Button>
      </div></div>}
    </section>
  </div>
}

function Display({ label, value }: { label: string; value: string | null }) {
  return <div><dt>{label}</dt><dd>{value ?? 'Unavailable'}</dd></div>
}

export function LoadDetail() {
  const { id = '' } = useParams()
  const { session } = useAuth()
  const identity = `${session?.organization.id}:${session?.user.id}`
  const zone = session?.organization.timezone ?? ''
  const currency = session?.organization.currency ?? ''
  const client = useQueryClient()
  const refs = useLoadReferences(identity)
  const query = useQuery({ queryKey: ['load', identity, id], queryFn: ({ signal }) => request<Load>(`/loads/${id}`, { signal }), retry: false })
  const [editing, setEditing] = useState(false)
  const [deliveryTime, setDeliveryTime] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const mutation = useMutation({ mutationFn: (body: { status: LoadStatus; actual_delivery_at?: string }) => request<Load>(`/loads/${id}/status`, { method: 'PATCH', body: JSON.stringify(body) }) })
  const transition = async (status: LoadStatus) => {
    setError(''); setNotice('')
    let delivery: string | undefined
    if (status === 'delivered' && deliveryTime) {
      try { delivery = toUtc(deliveryTime, zone) }
      catch (failure) { setError(failure instanceof RangeError ? 'Invalid organization timezone.' : failure instanceof Error ? failure.message : 'Invalid delivery time.'); return }
      if (Date.parse(delivery) > Date.now()) { setError('Actual delivery time cannot be in the future.'); return }
    }
    if (!window.confirm(`Change load status to ${status.replaceAll('_', ' ')}?`)) return
    const generation = getAuthGeneration()
    try {
      await mutation.mutateAsync({ status, ...(delivery && { actual_delivery_at: delivery }) })
      if (generation !== getAuthGeneration()) return
      await refreshLoads(client, identity)
      if (generation === getAuthGeneration()) { setDeliveryTime(''); setNotice('Load status updated.') }
    } catch (failure) {
      if (generation !== getAuthGeneration()) return
      setError(failure instanceof ApiError && failure.status === 409
        ? 'This transition conflicts with the load or truck assignment. Check that the truck is available and the load is in the expected state.'
        : failure instanceof ApiError ? failure.message : 'Unable to update load status.')
    }
  }
  if (!validZone(zone)) return <div className="page"><p role="alert">The organization timezone is invalid. Contact an administrator.</p></div>
  if (query.isLoading || refs.customers.isLoading || refs.trucks.isLoading) return <LoadingSkeleton label="Loading load details" />
  if (query.isError || refs.customers.isError || refs.trucks.isError || !query.data || !refs.customers.data || !refs.trucks.data)
    return <div className="page"><Link to="/loads">← Back to loads</Link><ErrorState message="Load details are unavailable." retry={() => { void query.refetch(); void refs.customers.refetch(); void refs.trucks.refetch() }} /></div>
  const item = query.data
  const customer = refs.customers.data.find(option => option.id === item.customer_id)
  const truck = refs.trucks.data.find(option => option.id === item.truck_id)
  return <div className="page"><Link to="/loads">← Back to loads</Link>
    <div className="page-heading"><div><span className="eyebrow">LOADS</span><h1>{item.load_number}</h1><p className="muted">Shipment details and lifecycle.</p></div><div className="management-actions">{item.status === 'delivered' && <Button asChild><Link to={`/invoices?load=${item.id}`}>Create invoice</Link></Button>}<Button onClick={() => { setNotice(''); setEditing(true) }}>Edit load</Button></div></div>
    {notice && <p role="status">{notice}</p>}
    {editing && <LoadForm key={item.id} load={item} customers={refs.customers.data} trucks={refs.trucks.data} onCancel={() => setEditing(false)} onSaved={() => { setEditing(false); setNotice('Load updated.') }} />}
    <div className="fleet-details">
      <section className="panel detail-section"><h2>Shipment overview</h2><dl><Display label="Load number" value={item.load_number} /><Display label="Broker load number" value={item.broker_load_number} /><Display label="Customer" value={customer?.company_name ?? 'Unavailable'} /><Display label="Truck" value={item.truck_id ? truck?.unit_number ?? 'Unavailable' : 'Unassigned'} /><Display label="Driver" value={item.driver_name} /><Display label="Notes" value={item.notes} /></dl></section>
      <section className="panel detail-section"><h2>Pickup and delivery</h2><dl><Display label="Pickup" value={item.pickup_address} /><Display label="Delivery" value={item.delivery_address} /><Display label="Scheduled pickup" value={displayTime(item.pickup_at, zone)} /><Display label="Scheduled delivery" value={displayTime(item.delivery_at, zone)} /><Display label="Actual delivery" value={displayTime(item.actual_delivery_at, zone)} /></dl></section>
      <section className="panel detail-section"><h2>Commodity and temperature</h2><dl><Display label="Commodity" value={item.commodity} /><Display label="Weight (lbs)" value={item.weight_lbs} /><Display label="Minimum temperature (°F)" value={item.temperature_min_f} /><Display label="Maximum temperature (°F)" value={item.temperature_max_f} /></dl></section>
      <section className="panel detail-section"><h2>Financial information</h2><dl><Display label="Freight rate" value={money(item.freight_rate, currency)} /><Display label="Additional charges" value={money(item.additional_charges, currency)} /><Display label="Total revenue" value={money(item.total_revenue, currency)} /><Display label="Revenue per loaded mile" value={item.revenue_per_loaded_mile ? `${currency} ${item.revenue_per_loaded_mile}` : null} /><Display label="Revenue per total mile" value={item.revenue_per_total_mile ? `${currency} ${item.revenue_per_total_mile}` : null} /></dl></section>
      <section className="panel detail-section"><h2>Mileage</h2><dl><Display label="Loaded miles" value={item.loaded_miles} /><Display label="Deadhead miles" value={item.deadhead_miles} /><Display label="Repositioning miles" value={item.repositioning_miles} /><Display label="Total mileage" value={item.total_mileage} /></dl></section>
      <section className="panel detail-section"><h2>Documents</h2><dl><Display label="Rate confirmation reference" value={item.rc_reference} /><Display label="Rate confirmation" value={item.rc_received ? 'Received' : 'Not received'} /><Display label="Bill of lading" value={item.bol_received ? 'Received' : 'Not received'} /><Display label="Proof of delivery" value={item.pod_received ? 'Received' : 'Not received'} /></dl></section>
      <section className="panel detail-section"><h2>Load status</h2><StatusBadge status={item.status} />
        {item.status === 'in_transit' && <label>Actual delivery time ({zone}, optional)<input type="datetime-local" step="1" value={deliveryTime} onChange={event => setDeliveryTime(event.target.value)} /></label>}
        <div className="management-actions">{item.status === 'booked' && <Button disabled={mutation.isPending} onClick={() => transition('in_transit')}>Dispatch</Button>}
          {item.status === 'in_transit' && <Button disabled={mutation.isPending} onClick={() => transition('delivered')}>Deliver</Button>}
          {(item.status === 'booked' || item.status === 'in_transit') && <Button variant="outline" disabled={mutation.isPending} onClick={() => transition('cancelled')}>Cancel load</Button>}</div>
        {error && <p role="alert" className="field-error">{error}</p>}
      </section>
    </div>
  </div>
}
