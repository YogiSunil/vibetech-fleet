# Rate Calculator and Dashboard Implementation Report

## Summary and baseline

- Starting commit: `4f09dee0692cd6c7f41fefd22eede049f0d75d2e`; worktree clean.
- Baseline: 304 passed against a disposable PostgreSQL instance; Alembic
  `f5e8a1b29c04` (head). No new tables or migrations were introduced.
- Final: **337 passed**, one existing Starlette/httpx deprecation warning, in
  20.41 seconds. All 304 baseline test identifiers were present in the final
  run. The review archive contains the complete sanitized verbose output.

## Operations and permissions

| Method and route | Administrator | Employee |
|---|---|---|
| POST `/api/v1/rate-calculator/calculate` | Yes | Yes |
| GET `/api/v1/dashboard/summary` | Financial and operational | Operational only |
| GET `/api/v1/dashboard/trucks` | Yes | No |
| GET `/api/v1/dashboard/revenue-expenses` | Yes | No |
| GET `/api/v1/dashboard/receivables` | Yes | No |

Authentication, organization-scoped lookups and existing CSRF middleware apply.
Foreign truck IDs return 404. The calculator makes no profile writes; all
dashboard transactions are read-only.

## Calculator decisions

Truck profile values supply MPG, daily fixed cost, maintenance cost, driver pay
type and rate unless explicitly overridden. Missing required inputs fail with
422; zeros remain valid where applicable. Deadhead and repositioning miles,
reefer, tolls, other costs, factoring and desired margin default to zero. Trip
duration, fuel price and loaded mileage are required. Manual pay requires an
explicit amount; allocated fixed-cost overrides replace the daily allocation.
Validation rejects non-finite, negative, excessive-precision and out-of-range
values. Field-specific bounds are published in OpenAPI.

Total miles sum the three mileage inputs. Fuel uses miles / MPG times fuel
price; maintenance uses miles times its rate. Per-mile, per-day, per-load and
manual driver costs are included in base cost. For percentage pay, base cost
excludes driver compensation, and `p` is driver rate / 100 of gross freight.
With factoring `f` and desired margin `m`, break-even is
`base / (1 - f - p)` and target is `base / (1 - f - p - m)`. `p` is zero for
other pay types. Nonpositive denominators are rejected. Offer surplus subtracts
base cost, offer-based percentage driver cost, and factoring. A missing offer
does not invent percentage driver cost; a zero offer has undefined margin.

Decimal arithmetic keeps unrounded intermediates. Ordinary currency displays
round half up to two places. Break-even and target round upward to cents and
offer classifications use those actionable thresholds. Gallons, per-mile
rates and offer percentage margin round half up to four places. Separately
rounded displayed components need not sum exactly to the displayed total.

## Dashboard definitions and aggregation

Earned revenue is delivered-load freight plus charges by actual delivery
timestamp. Invoiced revenue uses non-void invoice issue dates; collected cash
uses payment dates. Expenses use their expense dates and remain separated by
financial classification. Operating surplus is earned revenue minus recorded
operating expenses; cash movement is collected cash less all recorded cash
outflows. These are recorded operational measures, not audited profit or a
bank balance.

Receivables are current, non-void invoice balances less all applied payments;
overdue means due date before today's organization-local business date with
positive balance. Disputed outstanding is an overlapping indicator. Aging
buckets were not introduced. Current truck/load status counts are snapshots,
while completed loads are filtered period activity.

Queries aggregate each financial source independently and aggregate payments
before joining to invoices; no one-to-many joins multiply totals. Expense truck
attribution uses explicit truck first, then the associated load's current
truck, otherwise unallocated. Combined references count once. Unallocated
operating costs are reported separately even when a truck filter is supplied.
Truck contribution excludes company-wide costs. Per-mile metrics are null
unless all delivered loads have complete mileage and the denominator is
positive; known complete mileage and completeness counts remain visible.

Date filters default independently to the current local month start and today,
and allow at most 366 inclusive days from 1900 through 9998. Timestamps use
local midnight boundaries converted to UTC with DST; date-only columns use
inclusive dates. This intentionally differs from UTC load-list date filters.
Charts use daily buckets for up to 91 days, otherwise monthly buckets, and
zero-fill. Each response, including authentication and its aggregates, uses
one read-only repeatable-read PostgreSQL transaction; separate requests may
observe different committed data. Invalid timezones use the existing logged UTC
fallback.

## Files changed

- Added `backend/app/schemas/rate.py`, `backend/app/services/rate_service.py`,
  `backend/app/api/v1/endpoints/rates.py`.
- Added `backend/app/schemas/dashboard.py`,
  `backend/app/services/dashboard_service.py`,
  `backend/app/api/v1/endpoints/dashboard.py`.
- Added `backend/tests/integration/test_rate_api.py` and
  `backend/tests/integration/test_dashboard_api.py`.
- Modified `backend/app/api/v1/router.py`, `README.md`, and `.gitignore`.
- Added this report. Existing migration history and database schemas were not
  modified.

## Verification

- Rebuilt the backend image and restarted only the backend service. Compose
  configuration is valid; backend and database containers became healthy;
  `/health` and `/ready` passed.
- All five new operations appear in OpenAPI. Alembic current is
  `f5e8a1b29c04` and Alembic check reported no new upgrade operations.
- The full suite used an isolated, temporary PostgreSQL 16 instance on a
  private Docker network with explicit testing configuration and non-superuser
  test credentials. Existing test safety guards were not changed.
- New regression tests exercise all five compensation types, missing and zero
  assumptions, fee denominators, rounding thresholds, offer evaluations,
  permissions, CSRF, tenant isolation and unchanged profile data. PostgreSQL
  dashboard tests exercise financial reconciliation, multiple payments and
  invoices, voids, due-today/overdue/disputed receivables, all expense classes,
  truck attribution, incomplete/zero/complete mileage, both DST transitions,
  zero-filled and monthly charts, local date boundaries, role restrictions,
  activity-date independence and consistency across a concurrent commit.
- All eight development table counts and row fingerprints matched the
  pre-change baseline; the development database was not used for tests.
- Tracked and untracked whitespace were checked. Review archive contents and a
  bounded local secret-pattern scan were inspected. The archive uses the
  previously sanitized PRD copy; the source PRD remains unchanged.

## Limitations

No saved quotes, routing, live market rates, GPS, forecasting, formal
accounting or historical receivables reconstruction are provided. Load-only
expenses follow the current load assignment; historic attribution is not
versioned. Separate dashboard requests can legitimately differ after commits.
Performance under production-scale load has not been benchmarked. Decimal
outputs are estimates or recorded figures and do not replace accounting
reconciliation.

## Working tree

No commit or push was made. At report creation the worktree has three modified
tracked files and nine new files including this report. Tracked diff: 109
insertions and 2 deletions; the eight new source/test files contain 1,111 lines
in total, in addition to this report. The generated review ZIP is ignored.
