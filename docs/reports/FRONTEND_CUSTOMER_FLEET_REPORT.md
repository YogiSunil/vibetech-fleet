# Customer and Fleet Frontend Report

## Completed features

- Customers: searchable, filterable and paginated list, create and edit forms,
  active/inactive management, validation, and loading, empty and error states.
  Corrected pagination text when a filtered page becomes empty.
- Fleet: searchable, filterable and paginated list; truck creation, detail and
  editing; operating profile; and confirmed status changes. Duplicate unit
  numbers and active-load status conflicts have safe, actionable messages.
- Nullable fields can be cleared explicitly; unchanged fields are omitted from
  PATCH requests. Decimal profile values are sent as strings.
- The existing authentication generation, cancellation, cookie and CSRF
  mechanisms remain in place. Successful truck changes invalidate fleet and
  related dashboard queries.

## API and permissions

Customers use `GET/POST /api/v1/customers` and
`GET/PATCH /api/v1/customers/{id}`. Both administrators and employees can
create and edit customers. Fleet uses `GET/POST /api/v1/trucks`,
`GET/PATCH /api/v1/trucks/{id}`, `GET /api/v1/trucks/{id}/operating-profile`,
and `PATCH /api/v1/trucks/{id}/status`. Both roles can read fleet data; only
administrators can create or modify trucks and change status. These controls
supplement, rather than replace, backend authorization and tenant scoping.

## Files changed

- `frontend/src/features/customers/Customers.tsx`
- `frontend/src/features/fleet/Fleet.tsx`,
  `frontend/src/features/fleet/TruckForm.tsx`,
  `frontend/src/features/fleet/queries.ts`
- `frontend/src/App.tsx`, `frontend/src/index.css`
- `frontend/src/test/customers.test.tsx`, `frontend/src/test/fleet.test.tsx`
- `frontend/e2e/customer-fleet.spec.ts`, `frontend/e2e/dashboard.spec.ts`
- `README.md`, `.gitignore`, and this report

## Verification

- TypeScript checking: passed.
- Lint: passed with two existing Fast Refresh warnings in the auth and theme
  providers.
- Frontend tests: **45 passed** across five files.
- Production build: passed; Vite reports a chunk-size warning for the main
  bundle.
- Browser integration: **5 passed** (four existing dashboard tests and one
  customer/fleet workflow). The existing deep-link test now expects the real
  truck-detail error for an invalid identifier. The management workflow exercised
  real customer creation/editing, truck creation/editing/status, mobile and
  dark mode, and both roles. Screenshots use only fictional records.
- Browser tests used a separate Docker network, a tmpfs PostgreSQL database,
  a non-superuser application role and fictional accounts. The backend was
  restarted between browser suites to avoid triggering its normal login rate
  limits; rate limiting was not disabled. Test resources were removed after use.
- Docker Compose configuration validation and frontend image rebuild passed.
  Frontend, backend and database services were healthy; frontend health and
  backend health/readiness endpoints responded successfully.
- Backend source and database schema were not changed; the backend suite was
  not rerun in this batch. No development records were used for browser tests.

## Limitations

- Forms do not provide optimistic concurrency/version checks for stale edits.
- Very large odometer values beyond JavaScript's safe integer range cannot be
  displayed precisely. The edit form warns and omits the untouched value rather
  than overwriting it; entering a replacement remains possible.
- Decimal entry accepts ordinary unsigned decimal notation, not scientific
  notation. The backend remains the final validation authority.
- Tables scroll horizontally on narrow screens. Loads, invoices, payments,
  expenses, rate calculator, and settings remain outside this batch.
