import { zodResolver } from '@hookform/resolvers/zod'
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { Button } from '@/components/ui/button'
import { useAuth } from '@/features/auth/auth'
import { ApiError, getAuthGeneration, request } from '@/lib/api'
import { localToday, money } from '@/lib/format'
import { paymentMarker, positiveMoney, refreshFinancial, type Invoice, type Payment } from './data'

const attempts = new Map<string, { body: string; busy: boolean; identity: string; uncertain: boolean }>()
const schema = z.object({
  amount: z.string().refine(positiveMoney, 'Enter a positive amount with at most two decimal places.'),
  payment_date: z.string().min(1, 'Enter a payment date.'),
  payment_method: z.enum(['ach', 'wire', 'check', 'factoring', 'cash', 'other']),
  transaction_reference: z.string().max(150), notes: z.string().max(4000),
})
type Values = z.infer<typeof schema>

export function PaymentForm({ invoice, onClose, onSaved }: { invoice: Invoice; onClose: () => void; onSaved: () => void }) {
  const { session } = useAuth()
  if (!session) throw new Error('Authenticated session required')
  const identity = `${session.organization.id}:${session.user.id}`
  const marker = paymentMarker(session.organization.id, invoice.id)
  const client = useQueryClient()
  const [revision, setRevision] = useState(0)
  const [error, setError] = useState('')
  const [reviewReady, setReviewReady] = useState(false)
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<Values>({
    resolver: zodResolver(schema), defaultValues: { amount: '', payment_date: localToday(session.organization.timezone),
      payment_method: 'ach', transaction_reference: '', notes: '' },
  })
  let marked = true
  let storageAvailable = true
  try { marked = localStorage.getItem(marker) !== null } catch { storageAvailable = false }
  const storedAttempt = attempts.get(marker)
  const attempt = storedAttempt?.identity === identity ? storedAttempt : undefined
  const send = async (body: string) => {
    if (attempts.get(marker)?.busy) return
    const savedAttempt = attempts.get(marker)
    if (!savedAttempt || savedAttempt.identity !== identity) { setError('Payment recovery information is unavailable. Reconcile before continuing.'); return }
    savedAttempt.busy = true
    setError(''); setRevision(value => value + 1)
    const generation = getAuthGeneration()
    try {
      await request<Payment>(`/invoices/${invoice.id}/payments`, { method: 'POST', body })
      if (generation !== getAuthGeneration()) { savedAttempt.uncertain = true; return }
      localStorage.removeItem(marker)
      attempts.delete(marker)
      await refreshFinancial(client, identity)
      if (generation === getAuthGeneration()) onSaved()
    } catch (failure) {
      if (generation !== getAuthGeneration()) { savedAttempt.uncertain = true; return }
      if (!savedAttempt.uncertain && failure instanceof ApiError && failure.status >= 400 && failure.status < 500 && failure.status !== 408) {
        localStorage.removeItem(marker)
        attempts.delete(marker)
        setError(failure.status === 409
          ? 'Payment conflict: the amount may exceed the balance or the idempotency key may already be in use. Refresh and reconcile before continuing.'
          : failure.message)
      } else {
        savedAttempt.uncertain = true
        setError(failure instanceof ApiError && failure.status === 409
          ? 'The retry conflicted. The earlier outcome is still uncertain; reconcile payment history and external records.'
          : 'The payment outcome is uncertain. Retry the exact same payment, or reconcile payment history before recording another.')
      }
    } finally {
      savedAttempt.busy = false
      setRevision(value => value + 1)
    }
  }
  const submit = async (values: Values) => {
    if (attempts.has(marker)) return
    if (values.payment_date > localToday(session.organization.timezone)) { setError('Payment date cannot be in the future.'); return }
    const body = JSON.stringify({ ...values, transaction_reference: values.transaction_reference.trim() || null,
      notes: values.notes.trim() || null, idempotency_key: crypto.randomUUID() })
    try {
      if (localStorage.getItem(marker) !== null) { setRevision(value => value + 1); return }
      localStorage.setItem(marker, 'pending')
    } catch { setError('Payment safety storage is unavailable. No payment was submitted.'); return }
    attempts.set(marker, { body, busy: false, identity, uncertain: false })
    await send(body)
  }
  const refreshForReview = async () => {
    setError('')
    try {
      await Promise.all([
        client.refetchQueries({ queryKey: ['invoice', identity, invoice.id] }, { throwOnError: true }),
        client.refetchQueries({ queryKey: ['payments', identity, invoice.id] }, { throwOnError: true }),
      ])
      setReviewReady(true)
    } catch { setError('Unable to refresh payment records. Please try again.') }
  }
  const reconcile = () => {
    try {
      if (!window.confirm('Have you reviewed the complete payment history, invoice balance and external payment records, and confirmed it is safe to continue?')) return
      localStorage.removeItem(marker)
      attempts.delete(marker)
      setRevision(value => value + 1)
      setReviewReady(false)
    } catch { setError('Unable to clear the payment safety marker. Please try again.') }
  }
  void revision
  return <section className="panel management-form"><h2>Record payment</h2>
    <p>Outstanding balance: {money(invoice.outstanding_balance, invoice.currency)}. This records money received outside VibeTech Fleet.</p>
    {!storageAvailable ? <p role="alert">Payment safety storage is unavailable. No payment can be submitted.</p> :
      marked ? <div><p role="alert">A payment outcome is uncertain. Do not record a different payment until it is reconciled.</p>
        {attempt && <Button disabled={attempt.busy} onClick={() => void send(attempt.body)}>Retry the same payment</Button>}
        {!attempt && <p>The original request cannot be retried after a page refresh. Review payment history and external records before continuing.</p>}
        <Button variant="outline" disabled={!!storedAttempt?.busy} onClick={() => void refreshForReview()}>Refresh payment history for review</Button>
        {reviewReady && <Button variant="outline" disabled={!!storedAttempt?.busy} onClick={reconcile}>Confirm reconciliation</Button>}
      </div> : <form onSubmit={handleSubmit(submit)} noValidate><fieldset className="management-fields" disabled={isSubmitting}>
        <label>Payment amount *<input inputMode="decimal" {...register('amount')} />{errors.amount && <span role="alert" className="field-error">{errors.amount.message}</span>}</label>
        <label>Payment date *<input type="date" {...register('payment_date')} />{errors.payment_date && <span role="alert" className="field-error">{errors.payment_date.message}</span>}</label>
        <label>Payment method<select {...register('payment_method')}><option value="ach">ACH</option><option value="wire">Wire</option><option value="check">Check</option><option value="factoring">Factoring</option><option value="cash">Cash</option><option value="other">Other</option></select></label>
        <label>Transaction reference<input {...register('transaction_reference')} />{errors.transaction_reference && <span role="alert" className="field-error">{errors.transaction_reference.message}</span>}</label>
        <label>Payment notes<textarea {...register('notes')} />{errors.notes && <span role="alert" className="field-error">{errors.notes.message}</span>}</label>
      </fieldset><Button type="submit" disabled={isSubmitting}>{isSubmitting ? 'Recording...' : 'Record payment'}</Button></form>}
    {error && <p role="alert" className="field-error">{error}</p>}
    <Button variant="outline" disabled={!!attempt?.busy} onClick={onClose}>Close</Button>
  </section>
}
