# Frontend Load Management report

## Baseline and scope

- Baseline commit: `07c37f1`; changes remain uncommitted.
- Load Management only; no backend changes or migrations.
- Routes: `/loads` and `/loads/:id`, within the authenticated application shell.

## Features and integration

The list supports search, backend-supported status, customer, truck and UTC-date
filters, pagination, loading, empty and retry states. The create and edit forms
cover shipment, schedule, temperature, financial, mileage, document flags and
notes fields. They preserve decimal strings, send only changed edit fields and
distinguish omitted fields from explicit nulls. Customer and truck options fetch
all pages; inactive or unavailable new selections are restricted while existing
historical assignments remain visible. Booked loads can reference dispatched
trucks, but the backend decides whether dispatch is allowed.

The detail view displays backend-computed revenue and mileage, including
unavailable values, and supports confirmed dispatch, delivery and cancellation.
Delivered revenue and terminal assignments cannot be edited; in-transit truck
reassignment is unavailable. Delivery accepts an optional actual timestamp and
rejects future values. The backend alone coordinates truck and load status.
Requests use the existing cookie and CSRF mechanisms, identity-scoped TanStack
Query keys, cancellation signals and authentication-generation safeguards.
Mutations invalidate relevant load, fleet and dashboard queries.

Both administrators and employees have the load operations authorized by the
backend. Existing administrator-only fleet mutation and financial-report
restrictions remain unchanged. The UI is not a substitute for backend tenant
isolation or authorization.

Dates are displayed and entered in the organization's timezone, not the
browser's timezone. Invalid, nonexistent and ambiguous new local times are
rejected; unchanged historical timestamps are retained. The API's list filters
use inclusive UTC calendar dates.

## Changed files

- `frontend/src/App.tsx`: routes.
- `frontend/src/features/loads/data.ts`, `datetime.ts`, `LoadForm.tsx`,
  `Loads.tsx`: contracts, reference queries, timezone handling, forms, list,
  detail and lifecycle.
- `frontend/src/features/loads/datetime.test.ts`,
  `frontend/src/test/loads.test.tsx`, `frontend/e2e/loads.spec.ts`: regression
  and isolated browser tests.
- `README.md`, `.gitignore`, and this report: documentation and review packaging.

## Verification

- Frontend tests: **57 passed** across 7 files, including 12 new load/timezone
  cases. TypeScript checking, lint and production build passed. Lint reports
  two pre-existing fast-refresh warnings; Vite reports a chunk-size warning.
- Browser integration: **6 passed** (4 dashboard/auth, 1 customer/fleet,
  1 load lifecycle). A disposable PostgreSQL database and fictional accounts
  exercised create, edit, dispatch, conflicting dispatch, delivery, released
  truck, dashboard totals, refresh persistence, employee actions, cancellation
  and mobile layout. Six load screenshots were captured from that database.
- Docker Compose configuration passed; the frontend image was rebuilt and the
  frontend container recreated. All three services reported healthy. Frontend,
  backend health and backend readiness requests returned HTTP 200.
- Alembic current: `f5e8a1b29c04 (head)`; Alembic check: no new upgrade
  operations. No migration was applied to the development database.
- The previously reported 337 backend tests were not rerun because backend
  source was unchanged. Development business records and database volumes were
  not modified or deleted; browser fixtures used a disposable database.

## Decisions and limitations

- Reference selectors load every page into the browser; very large fleets or
  customer lists may require server-side searchable selectors in future.
- Ambiguous local times require a different, unambiguous entry; there is no UI
  for selecting a daylight-saving offset. Date filters intentionally use UTC.
- Existing backend locking protects lifecycle changes, but stale general edits
  do not have optimistic concurrency control.
- The load list uses the existing horizontally scrollable table on small screens.
  Documents are flags/references only; uploads and invoicing are out of scope.
