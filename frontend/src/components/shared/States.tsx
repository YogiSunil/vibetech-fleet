import { AlertCircle, Inbox, RefreshCw } from 'lucide-react'
import { Button } from '@/components/ui/button'

export function ErrorState({ retry, message = 'We could not load this information.' }: { retry: () => void; message?: string }) {
  return <div className="state-box" role="alert"><AlertCircle size={21} /><p>{message}</p><Button variant="outline" size="sm" onClick={retry}><RefreshCw size={14} /> Retry</Button></div>
}

export function EmptyState({ message }: { message: string }) {
  return <div className="state-box"><Inbox size={21} /><p>{message}</p></div>
}

export function LoadingSkeleton({ label = 'Loading data' }: { label?: string }) {
  return <div aria-label={label} role="status" className="skeleton-wrap"><div className="skeleton" /><div className="skeleton short" /><div className="skeleton" /></div>
}

export function StatusBadge({ status }: { status: string }) {
  return <span className={`status-badge status-${status}`}><span />{status.replaceAll('_', ' ')}</span>
}
