import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { EmptyState, ErrorState, LoadingSkeleton, StatusBadge } from '@/components/shared/States'
import { useAuth } from '@/features/auth/auth'
import type { CustomerOption, Load } from '@/features/loads/data'
import { ApiError, getAuthGeneration, request, requestBlob } from '@/lib/api'
import { money } from '@/lib/format'
import { allPages, hasPendingPayment, invoicePdfFilename, refreshFinancial, type Invoice, type Page, type Payment } from './data'
import { InvoiceForm } from './InvoiceForm'
import { PaymentForm } from './PaymentForm'

export function Invoices() {
  const { session } = useAuth()
  if (!session) throw new Error('Authenticated session required')
  const identity = `${session.organization.id}:${session.user.id}`
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const [creating, setCreating] = useState(searchParams.has('load'))
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [voided, setVoided] = useState('')
  const [overdue, setOverdue] = useState('')
  const [disputed, setDisputed] = useState('')
  const [customer, setCustomer] = useState('')
  const [load, setLoad] = useState('')
  const [issueFrom, setIssueFrom] = useState('')
  const [issueTo, setIssueTo] = useState('')
  const [dueFrom, setDueFrom] = useState('')
  const [dueTo, setDueTo] = useState('')
  const [offset, setOffset] = useState(0)
  const params = new URLSearchParams({ limit: '20', offset: String(offset) })
  for (const [key, value] of Object.entries({ search: search.trim(), payment_status: status, void: voided, overdue, disputed,
    customer_id: customer, load_id: load, issue_from: issueFrom, issue_to: issueTo, due_from: dueFrom, due_to: dueTo })) {
    if (value) params.set(key, value)
  }
  const validDates = (!issueFrom || !issueTo || issueFrom <= issueTo) && (!dueFrom || !dueTo || dueFrom <= dueTo)
  const query = useQuery({ queryKey: ['invoices', identity, params.toString()],
    queryFn: ({ signal }) => request<Page<Invoice>>(`/invoices?${params}`, { signal }), retry: false, enabled: validDates })
  const customers = useQuery({ queryKey: ['customers', identity, 'invoice-options'], queryFn: ({ signal }) => allPages<CustomerOption>('/customers', signal), retry: false })
  const loads = useQuery({ queryKey: ['loads', identity, 'invoice-filters'], queryFn: ({ signal }) => allPages<Load>('/loads', signal), retry: false })
  return <div className="page"><div className="page-heading"><div><span className="eyebrow">FINANCIAL</span><h1>Invoices</h1><p className="muted">Track invoices, payments and receivables.</p></div>
    <Button onClick={() => setCreating(true)}>Create invoice</Button></div>
    {creating && <InvoiceForm initialLoad={searchParams.get('load') ?? undefined} onCancel={() => setCreating(false)} onSaved={(item, refreshFailed) => navigate(`/invoices/${item.id}`, { state: { refreshFailed } })} />}
    <section className="panel" aria-label="Invoice list"><div className="management-toolbar">
      <label>Search<input value={search} maxLength={100} onChange={event => { setSearch(event.target.value); setOffset(0) }} /></label>
      <label>Payment status<select value={status} onChange={event => { setStatus(event.target.value); setOffset(0) }}><option value="">All statuses</option><option value="unpaid">Unpaid</option><option value="partially_paid">Partially paid</option><option value="paid">Paid</option></select></label>
      <label>Void<select value={voided} onChange={event => { setVoided(event.target.value); setOffset(0) }}><option value="">All invoices</option><option value="false">Non-void</option><option value="true">Void</option></select></label>
      <label>Overdue<select value={overdue} onChange={event => { setOverdue(event.target.value); setOffset(0) }}><option value="">All</option><option value="true">Overdue</option><option value="false">Not overdue</option></select></label>
      <label>Disputed<select value={disputed} onChange={event => { setDisputed(event.target.value); setOffset(0) }}><option value="">All</option><option value="true">Disputed</option><option value="false">Not disputed</option></select></label>
      <label>Customer<select value={customer} onChange={event => { setCustomer(event.target.value); setOffset(0) }}><option value="">All customers</option>{customers.data?.map(item => <option key={item.id} value={item.id}>{item.company_name}</option>)}</select></label>
      <label>Load<select value={load} onChange={event => { setLoad(event.target.value); setOffset(0) }}><option value="">All loads</option>{loads.data?.map(item => <option key={item.id} value={item.id}>{item.load_number}</option>)}</select></label>
      <label>Issue from<input type="date" value={issueFrom} onChange={event => { setIssueFrom(event.target.value); setOffset(0) }} /></label>
      <label>Issue to<input type="date" value={issueTo} onChange={event => { setIssueTo(event.target.value); setOffset(0) }} /></label>
      <label>Due from<input type="date" value={dueFrom} onChange={event => { setDueFrom(event.target.value); setOffset(0) }} /></label>
      <label>Due to<input type="date" value={dueTo} onChange={event => { setDueTo(event.target.value); setOffset(0) }} /></label>
    </div><p className="muted">Unpaid and partially paid filters exclude void invoices unless void is explicitly selected.</p>
    {(customers.isError || loads.isError) && <ErrorState message="Customer or load filter options are unavailable." retry={() => { void customers.refetch(); void loads.refetch() }} />}
    {!validDates ? <p role="alert" className="field-error">The end date must not precede the start date.</p> : query.isLoading ? <LoadingSkeleton label="Loading invoices" /> : query.isError || !query.data ? <ErrorState message="Invoices are unavailable." retry={() => { void query.refetch() }} /> :
      !query.data.items.length ? <EmptyState message="No invoices found." /> :
        <div className="table-scroll"><table><thead><tr><th>Invoice</th><th>Load</th><th>Customer</th><th>Issue date</th><th>Due date</th><th>Amount</th><th>Received</th><th>Outstanding</th><th>Payment status</th><th>Indicators</th><th>Details</th></tr></thead>
          <tbody>{query.data.items.map(item => <tr key={item.id}><td>{item.invoice_number}</td><td>{item.load_number}</td><td>{item.customer_name}</td><td>{item.issue_date}</td><td>{item.due_date}</td>
            <td>{money(item.amount, item.currency)}</td><td>{money(item.total_paid, item.currency)}</td><td>{money(item.outstanding_balance, item.currency)}</td><td><StatusBadge status={item.payment_status} /></td>
            <td>{item.is_void ? 'Void ' : ''}{item.is_overdue ? 'Overdue ' : ''}{item.is_disputed ? 'Disputed' : ''}</td><td><Button asChild size="sm" variant="outline"><Link to={`/invoices/${item.id}`} aria-label={`View ${item.invoice_number}`}>View</Link></Button></td></tr>)}</tbody></table></div>}
    {validDates && query.data && <div className="table-footer"><span>{query.data.total} total</span><div className="pagination"><Button size="sm" variant="outline" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - 20))}>Previous</Button>
      <Button size="sm" variant="outline" disabled={offset + query.data.items.length >= query.data.total} onClick={() => setOffset(offset + 20)}>Next</Button></div></div>}
    </section>
  </div>
}

function Display({ label, value }: { label: string; value: string }) {
  return <div><dt>{label}</dt><dd>{value}</dd></div>
}

function InvoicePdfActions({ invoice, identity }: { invoice: Invoice; identity: string }) {
  const [action, setAction] = useState<'preview' | 'download' | 'print' | null>(null)
  const [previewUrl, setPreviewUrl] = useState('')
  const [error, setError] = useState('')
  const actionRef = useRef(false)
  const controllerRef = useRef<AbortController | null>(null)
  const urlsRef = useRef(new Set<string>())
  const printWindowRef = useRef<Window | null>(null)

  function revokeUrl(url: string) {
    if (urlsRef.current.delete(url)) URL.revokeObjectURL(url)
  }

  useEffect(() => () => {
    controllerRef.current?.abort()
    printWindowRef.current?.close()
    urlsRef.current.forEach(url => URL.revokeObjectURL(url))
    urlsRef.current.clear()
  }, [identity, invoice.id])

  function openForPrinting(url: string) {
    const printWindow = window.open(url, '_blank')
    if (!printWindow) {
      setError('Allow pop-ups to open the PDF in your browser for printing.')
      return
    }
    printWindow.opener = null
    printWindowRef.current = printWindow
  }

  async function runPdfAction(kind: 'preview' | 'download' | 'print') {
    if (actionRef.current) return
    actionRef.current = true
    setAction(kind)
    setError('')
    const generation = getAuthGeneration()
    const controller = new AbortController()
    controllerRef.current = controller
    let printWindow: Window | null = null

    if (kind === 'print') {
      printWindow = window.open('about:blank', '_blank')
      if (!printWindow) {
        actionRef.current = false
        controllerRef.current = null
        setAction(null)
        setError('Allow pop-ups to open the PDF in your browser for printing.')
        return
      }
      printWindow.opener = null
    }

    try {
      const disposition = kind === 'download' ? 'attachment' : 'inline'
      const pdfPath = `/api/v1/invoices/${invoice.id}/pdf?disposition=${disposition}`
      const { blob } = await requestBlob(
        `/invoices/${invoice.id}/pdf?disposition=${disposition}`,
        { signal: controller.signal },
      )
      const signature = await blob.slice(0, 5).text()
      if (signature !== '%PDF-' || generation !== getAuthGeneration()
        || controller.signal.aborted) {
        throw new DOMException('Request cancelled', 'AbortError')
      }
      if (kind === 'preview') {
        setPreviewUrl(pdfPath)
      } else if (kind === 'download') {
        const url = URL.createObjectURL(blob)
        urlsRef.current.add(url)
        const anchor = document.createElement('a')
        anchor.href = url
        anchor.download = invoicePdfFilename(invoice.invoice_number)
        document.body.append(anchor)
        anchor.click()
        anchor.remove()
        window.setTimeout(() => revokeUrl(url), 1000)
      } else if (printWindow) {
        printWindow.location.replace(new URL(pdfPath, window.location.href).toString())
        printWindowRef.current = null
      }
    } catch (failure) {
      printWindow?.close()
      if (printWindowRef.current === printWindow) printWindowRef.current = null
      if (failure instanceof DOMException && failure.name === 'AbortError') return
      setError(failure instanceof ApiError
        ? failure.message
        : 'Unable to prepare the invoice PDF. Please try again.')
    } finally {
      if (!controller.signal.aborted) setAction(null)
      actionRef.current = false
      if (controllerRef.current === controller) controllerRef.current = null
    }
  }

  function closePreview() {
    if (previewUrl) revokeUrl(previewUrl)
    setPreviewUrl('')
  }

  return <>
    <div className="management-actions invoice-pdf-actions" aria-label="Invoice PDF actions">
      <Button variant="outline" disabled={action !== null} onClick={() => void runPdfAction('preview')}>
        {action === 'preview' ? 'Preparing preview…' : 'Preview PDF'}
      </Button>
      <Button variant="outline" disabled={action !== null} onClick={() => void runPdfAction('download')}>
        {action === 'download' ? 'Preparing download…' : 'Download PDF'}
      </Button>
      <Button variant="outline" disabled={action !== null} onClick={() => void runPdfAction('print')}>
        {action === 'print' ? 'Opening PDF…' : 'Print invoice'}
      </Button>
    </div>
    {error && <p role="alert" className="field-error">{error}</p>}
    {previewUrl && <div className="pdf-preview-backdrop">
      <section className="pdf-preview-panel" role="dialog" aria-modal="true" aria-labelledby="invoice-pdf-title">
        <header className="pdf-preview-header">
          <div><h2 id="invoice-pdf-title">Invoice PDF preview</h2><p className="muted">{invoice.invoice_number}</p></div>
          <div className="management-actions">
            <Button variant="outline" onClick={() => openForPrinting(previewUrl)}>Open to print</Button>
            <Button variant="outline" onClick={closePreview} aria-label="Close PDF preview">Close</Button>
          </div>
        </header>
        <iframe title="Invoice PDF preview" src={previewUrl} />
        <p className="rate-help">If the preview is unavailable, download the PDF or open it in your browser’s PDF viewer.</p>
      </section>
    </div>}
  </>
}

export function InvoiceDetail() {
  const { id = '' } = useParams()
  const location = useLocation()
  const { session } = useAuth()
  if (!session) throw new Error('Authenticated session required')
  const identity = `${session.organization.id}:${session.user.id}`
  const admin = session.user.role === 'admin'
  const client = useQueryClient()
  const [offset, setOffset] = useState(0)
  const [editing, setEditing] = useState(false)
  const [paying, setPaying] = useState(false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState(() => location.state?.refreshFailed === true
    ? 'Invoice saved, but the display could not be refreshed. Reload or retry the refresh; do not create it again.' : '')
  const query = useQuery({ queryKey: ['invoice', identity, id], queryFn: ({ signal }) => request<Invoice>(`/invoices/${id}`, { signal }), retry: false })
  const payments = useQuery({ queryKey: ['payments', identity, id, offset], queryFn: ({ signal }) => request<Page<Payment>>(`/invoices/${id}/payments?limit=20&offset=${offset}`, { signal }), retry: false })
  const voidInvoice = async () => {
    if (pending || !window.confirm('Void this invoice? It will remain in history and is not deleted.')) return
    setPending(true); setError('')
    const generation = getAuthGeneration()
    try {
      await request<Invoice>(`/invoices/${id}/void`, { method: 'POST' })
      if (generation !== getAuthGeneration()) return
      let refreshFailed = false
      try { await refreshFinancial(client, identity) }
      catch { refreshFailed = true }
      if (generation === getAuthGeneration()) setNotice(refreshFailed ? 'Invoice voided, but the display could not be refreshed. Reload or retry the refresh.' : 'Invoice voided.')
    } catch (failure) {
      if (generation === getAuthGeneration()) setError(failure instanceof ApiError && failure.status === 409
        ? 'This invoice cannot be voided because it has payments or its state changed.' : failure instanceof ApiError ? failure.message : 'Unable to void invoice.')
    } finally { setPending(false) }
  }
  if (query.isLoading) return <LoadingSkeleton label="Loading invoice" />
  if (query.isError || !query.data) return <div className="page"><ErrorState message="Invoice is unavailable." retry={() => { void query.refetch() }} /></div>
  const item = query.data
  const hasPayments = item.total_paid !== '0.00'
  const paymentUncertain = admin && hasPendingPayment(session.organization.id, item.id)
  return <div className="page"><Link to="/invoices">← Back to invoices</Link><div className="page-heading"><div><span className="eyebrow">INVOICES</span><h1>{item.invoice_number}</h1><p className="muted">Invoice and payment history.</p></div>
    {admin && <div className="management-actions">{!item.is_void && !editing && <Button onClick={() => setEditing(true)}>Edit invoice</Button>}
      {!paying && (paymentUncertain ? <Button onClick={() => setPaying(true)}>Resolve uncertain payment</Button> :
        !item.is_void && item.payment_status !== 'paid' && <Button onClick={() => setPaying(true)}>Record payment</Button>)}
      {!item.is_void && !hasPayments && !paymentUncertain && <Button variant="outline" disabled={pending || paying} onClick={() => void voidInvoice()}>Void invoice</Button>}</div>}</div>
    <InvoicePdfActions key={`${identity}:${item.id}`} invoice={item} identity={identity} />
    {notice && <p role="status">{notice}</p>}{error && <p role="alert" className="field-error">{error}</p>}
    {editing && <InvoiceForm invoice={item} onCancel={() => setEditing(false)} onSaved={(_, refreshFailed) => { setEditing(false); setNotice(refreshFailed ? 'Invoice updated, but the display could not be refreshed. Reload or retry the refresh.' : 'Invoice updated.') }} />}
    {paying && admin && <PaymentForm invoice={item} onClose={() => setPaying(false)} onSaved={warning => { setPaying(false); setNotice(warning ?? 'Payment recorded.') }} />}
    <div className="fleet-details"><section className="panel detail-section"><h2>Invoice overview</h2><dl>
      <Display label="Customer" value={item.customer_name} /><Display label="Load" value={item.load_number} /><Display label="Issue date" value={item.issue_date} /><Display label="Due date" value={item.due_date} />
      <Display label="Currency" value={item.currency} /><Display label="Payment status" value={item.payment_status.replaceAll('_', ' ')} /><Display label="Overdue" value={item.is_overdue ? 'Yes' : 'No'} />
      <Display label="Disputed" value={item.is_disputed ? 'Yes' : 'No'} /><Display label="Void" value={item.is_void ? 'Yes' : 'No'} /><Display label="Notes" value={item.notes ?? 'Unavailable'} />
    </dl><Link to={`/loads/${item.load_id}`}>View load</Link></section>
    <section className="panel detail-section"><h2>Financial summary</h2><dl><Display label="Invoice amount" value={money(item.amount, item.currency)} /><Display label="Amount received" value={money(item.total_paid, item.currency)} /><Display label="Outstanding balance" value={money(item.outstanding_balance, item.currency)} /></dl></section>
    </div><section className="panel"><h2>Payment history</h2>
      {payments.isLoading ? <LoadingSkeleton label="Loading payments" /> : payments.isError || !payments.data ? <ErrorState message="Payment history is unavailable." retry={() => { void payments.refetch() }} /> :
        !payments.data.items.length ? <EmptyState message="No payments recorded." /> : <div className="table-scroll"><table><thead><tr><th>Date</th><th>Amount</th><th>Method</th><th>Reference</th><th>Notes</th></tr></thead>
          <tbody>{payments.data.items.map(payment => <tr key={payment.id}><td>{payment.payment_date}</td><td>{money(payment.amount, item.currency)}</td><td>{payment.payment_method}</td><td>{payment.transaction_reference ?? '—'}</td><td>{payment.notes ?? '—'}</td></tr>)}</tbody></table></div>}
      {payments.data && <div className="table-footer"><span>{payments.data.total} total</span><div className="pagination"><Button size="sm" variant="outline" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - 20))}>Previous</Button><Button size="sm" variant="outline" disabled={offset + payments.data.items.length >= payments.data.total} onClick={() => setOffset(offset + 20)}>Next</Button></div></div>}
    </section>
  </div>
}
