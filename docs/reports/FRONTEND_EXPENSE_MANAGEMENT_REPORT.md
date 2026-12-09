# Frontend Expense Management report

## Baseline and files

- Baseline commit: `a2f920b`. No backend changes, migrations, commits or pushes.
- Changed: `frontend/src/App.tsx`, `README.md`, `.gitignore`, and this report.
- Added: `frontend/src/features/expenses/data.ts`, `ExpenseForm.tsx`,
  `Expenses.tsx`, `frontend/src/test/expenses.test.tsx`, and
  `frontend/e2e/expenses.spec.ts`.

## Functionality and integration

The authenticated `/expenses` page supports the backend's search, category,
classification, truck, load, date and administrator recorded-by filters, with
pagination, loading, empty and retry states. Details use the expense endpoint
and link to associated loads and effective trucks. Administrators may edit;
employees can create expenses and view only their own backend-authorized
records. The UI does not request administrator-only financial endpoints for
employees. Identity-scoped queries, cancellation and authentication-generation
checks preserve existing session safeguards.

The form supports every backend category and classification, exact decimal
strings, organization-local business dates, and optional vendor, description,
payment method and reference. It distinguishes operating costs from financing
principal, interest, capital expenditure and other cash outflows; known loan
principal and interest can be entered separately. No financial aggregates are
calculated in the browser.

Truck and load selectors fetch all pages. A load-only expense follows its
effective truck; company-level, truck-only and combined associations are also
supported. A conflicting explicit truck is blocked and the backend remains
authoritative. Editing sends only modified fields, including explicit nulls
when optional associations are cleared. Expense mutations invalidate expense,
dashboard, activity, performance, truck and load queries.

## Verification

- **81 frontend tests passed** across 9 files, including 12 expense cases.
  TypeScript checking, lint and production build passed. Lint reports two
  pre-existing fast-refresh warnings and Vite reports a chunk-size warning.
- **8 isolated browser tests passed**: four dashboard/auth and one each for
  customer/fleet, loads, invoices/payments and expenses. The expense workflow
  used fictional data and verified company, truck, load and combined attribution,
  all five financial classifications, search, filters, editing, persistence,
  employee visibility, light/dark themes and mobile layout.
- In the fictional workflow, operating expenses were $190, cash outflows $530,
  and operating surplus $1,544. Truck operating expenses were $160 and
  company-level unallocated operating expenses $30. After editing a truck
  expense, operating expenses became $200 and outflows $540. These values
  came from existing backend dashboard calculations.
- Docker Compose configuration passed; the frontend image was rebuilt and the
  frontend container replaced. Frontend and backend health/readiness endpoints
  returned HTTP 200. Alembic current: `f5e8a1b29c04 (head)`; check: no new
  operations. The services remained healthy.
- Backend tests were not rerun because backend source was unchanged; the
  baseline previously reported 337 passing tests. Browser fixtures used a
  disposable PostgreSQL database. Development credentials, business records
  and database volumes were not modified or deleted.

## Limitations and decisions

- The API does not provide an idempotency key for expense creation. A network
  failure can leave the outcome uncertain; the form blocks resubmission and
  requests list review, but users must reconcile before creating another record.
- Recorded-by is displayed and filtered by user ID because the expense response
  contains no user name. No administrator-only user endpoint is requested.
- Reference options load all pages into the browser; very large organizations
  may require server-side searchable selectors. The mobile table scrolls
  horizontally. Receipt uploads and accounting integrations are out of scope.
