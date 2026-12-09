# Frontend Invoice and Payment Management report

## Baseline and changes

- Baseline: `a2e8ef2`. No backend changes, migrations, commits or pushes.
- Changed: `frontend/src/App.tsx`, `frontend/src/features/loads/Loads.tsx`,
  `README.md`, `.gitignore`, and this report.
- Added: `frontend/src/features/invoices/data.ts`, `InvoiceForm.tsx`,
  `Invoices.tsx`, `PaymentForm.tsx`, `frontend/src/test/invoices.test.tsx`
  and `frontend/e2e/invoices.spec.ts`.

## Functionality and integration

The authenticated invoice list and detail pages use existing invoice and
payment APIs, show derived balances and independent payment, overdue, dispute
and void states, and provide supported filters and pagination. Both roles can
create partial invoices for delivered loads; the delivered load detail links to
the preselected creation form. The backend determines remaining billable
capacity and handles conflicts. Administrators can edit eligible invoices,
manage disputes, void unpaid invoices with confirmation and record payments.
Payment history is paginated. Employees cannot access administrator actions.

Amounts are submitted as decimal strings and displayed using backend totals,
without calculating financial balances in JavaScript. Payment dates use the
organization's local business date. No payment gateway is involved. Mutations
invalidate invoice, payment, load and relevant dashboard queries. Existing
cookie authentication, CSRF, tenant isolation, request cancellation and
authentication-generation safeguards remain in use.

## Payment idempotency and recovery

Each payment attempt generates a UUID once. The exact payload and key remain
in memory during navigation and ambiguous failures; retry resubmits exactly
those bytes. A browser-local pending marker contains no financial payload or
credentials. Concurrent submissions from the form are blocked. A definite
initial rejection permits correction; an uncertain outcome requires retry or
explicit reconciliation, including when a subsequent retry is rejected.

After browser refresh, the original payload is intentionally unavailable.
The marker blocks another payment until the user refreshes payment history,
reviews all history and external records, and explicitly confirms
reconciliation. The marker is browser-local, not a cross-device lock: clearing
storage or using another browser removes the warning. Users must independently
reconcile before submitting a replacement. Backend idempotency and locking
remain authoritative.

## Verification

- **69 frontend tests passed** in 8 files, including 12 new financial cases.
  TypeScript checking, lint and production build passed. Lint reports two
  pre-existing fast-refresh warnings; Vite reports a chunk-size warning.
- **7 isolated browser tests passed**: four dashboard/auth, one customer/fleet,
  one load and one invoice/payment workflow. The financial workflow exercised
  creation, partial payment, rejected overpayment, full payment, dashboard
  collected revenue and receivables, persistence, voiding, employee restrictions
  and employee creation via delivered load detail. Seven screenshots use
  fictional data in a disposable PostgreSQL database.
- Docker Compose configuration passed; the frontend image was rebuilt and the
  container replaced. Frontend and backend health/readiness endpoints returned
  HTTP 200. Alembic current: `f5e8a1b29c04 (head)`; check: no new operations.
- Backend tests were not rerun because backend code was unchanged; the baseline
  previously reported 337 passing tests. Development credentials, business
  records and database volumes were not modified or deleted.

## Limitations and decisions

- Customer and load selector options load all API pages into the browser;
  exceptionally large organizations may need server-side searchable selectors.
- A payment request cannot be retried with its original payload after a full
  reload; the explicit reconciliation workflow above is required. Browser
  storage is not a distributed lock and cannot warn other devices.
- Existing backend locking governs concurrent billing and payments; general
  invoice edits do not add optimistic concurrency control.
- The mobile invoice table uses horizontal scrolling. PDF generation, email,
  refunds, payment reversals and external payment processing are out of scope.
