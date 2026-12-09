# Frontend Rate Calculator Implementation Report

## Scope and baseline

- Baseline commit: `b8e713e` (expense management).
- Added the stateless, protected `/rate-calculator` interface; no backend code,
  database migrations, or unrelated product modules were changed.
- Changed: `frontend/src/App.tsx`, `frontend/src/index.css`,
  `frontend/src/test/app.test.tsx`, `frontend/e2e/dashboard.spec.ts`,
  `README.md`, and `.gitignore`.
- Added: `frontend/src/features/rate-calculator/RateCalculator.tsx`,
  `frontend/src/features/rate-calculator/data.ts`,
  `frontend/src/test/rate-calculator.test.tsx`, and
  `frontend/e2e/rate-calculator.spec.ts`.

## Functionality and integration

Both authorized roles can select trucks across all list pages. The interface
loads `GET /api/v1/trucks/{id}/operating-profile`, displays stored defaults,
and allows temporary overrides without writing the profile. Missing required
assumptions are explicitly identified; a zero override is retained. Reset
clears the trip, while restore replaces only the profile assumptions. Changing
driver compensation method clears the old rate to avoid silently reusing a
value in different units. Per-mile, per-day, per-load, percentage, and manual
methods are supported.

The form submits decimal strings to
`POST /api/v1/rate-calculator/calculate`; the backend is the sole pricing
engine. Validation covers precision, finite nonnegative values, positive
loaded miles, MPG and trip days, the 365-day cap, required profile assumptions,
and combined revenue-dependent percentages below 100%. Fixed allocation
overrides replace rather than add to allocated daily fixed costs.

Results use backend values, with separate base trip costs and offer-dependent
factoring and driver costs. A missing offer has no evaluation; a zero offer
has an unavailable margin. Breakdown values are presented as accessible
text and estimates rather than guaranteed profit. No financial record or
calculation history is created.

Identity-scoped queries and the existing credentialed API client are reused.
Profile requests consume query cancellation signals; calculation requests
are aborted on input edits, selection changes, or unmount. Sequence and auth
generation checks prevent stale responses from replacing current results.
Existing HTTP-only cookie, CSRF, cross-tab, and tenant safeguards are unchanged.

## Verification

- TypeScript check: passed.
- Lint: passed with two existing Fast Refresh warnings in theme and auth.
- Full frontend suite: **97 passed** in 10 files, including all 81 prior tests
  and 16 calculator cases. Tests cover all driver methods, decimal strings,
  missing assumptions, explicit zero, validation, offers, errors, pagination,
  stale responses, identity changes, duplicate submission and employee access.
- Production build: passed; Vite reports a chunk-size warning above 500 kB.
- Isolated real-API browser suite: **9 passed**: one calculator flow plus eight
  existing dashboard, customer/fleet, load, invoice/payment and expense tests.
  Fictional administrator and employee accounts and tmpfs PostgreSQL were used.
- Independent fixture checks: base trip cost $1,300.00, break-even $1,368.43,
  target $1,625.00 and $315.00 surplus on a $1,700.00 offer. With 20%
  percentage driver pay, base is $800.00, break-even $1,066.67 and target
  $1,333.34. An MPG override changed the calculation but not the saved profile.
  Fixture business-record counts and the stored profile matched before/after
  the calculator flow. Browser tests also exercised mobile and dark layouts.
- Docker Compose configuration passed; frontend image rebuilt and only its
  service recreated. Frontend, backend and PostgreSQL are healthy; frontend
  health and backend health/readiness endpoints returned 200. Alembic current
  is `f5e8a1b29c04 (head)` and `alembic check` found no upgrade operations.
- Backend suite was not rerun because backend code was unchanged; the prior
  337-test result is not represented as a new run.

Tests and screenshots used only isolated fictional records. The development
database, its credentials and volumes were not modified by the tests or the
frontend deployment. Eight requested screenshots and sanitized verification
logs are included in the review archive.

## Limitations

Rates are estimates based on entered assumptions, not live fuel or freight
market prices. No quote history, route planning, expense creation, load creation,
or accounting integration is included. The truck selector loads all pages
rather than providing server-side search, which may be less convenient for
very large fleets. Monetary output is formatted without floating-point
calculations; authoritative rounding and calculations remain backend-owned.
