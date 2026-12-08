# Financial Management Backend Implementation Report

**Status:** Implemented for human source-code review; not a production deployment.

## Summary and baseline

Implemented tenant-scoped Invoice, Payment, and Expense APIs with partial
billing, derived balances, idempotent payments, and financial row locking.
The clean starting branch was `main` at
`24626ae99fbc720cf6382e6d4678d65c9b0a3ea4`. Compose was valid, both services
were healthy, Alembic was at `a6c39d821ef0`, and the baseline isolated
PostgreSQL suite passed **198 tests** with one existing deprecation warning.

## Files and schema

- `backend/app/models/invoice.py`, `payment.py`, and `expense.py`: tenant
  keys, numeric amounts, indexes, checks, and restricted relationships.
- `backend/app/schemas/invoice.py`, `payment.py`, `expense.py`, and
  `financial.py`: request validation, response shapes, decimal values, and
  organization business-date handling.
- `backend/app/services/invoice_service.py`, `payment_service.py`,
  `expense_service.py`, and `financial.py`: scoped operations, derived
  balances, attribution, lock ordering, and transaction rules.
- `backend/app/api/v1/endpoints/invoices.py`, `payments.py`, and `expenses.py`:
  the eleven operations below.
- `backend/app/models/__init__.py` and `backend/app/api/v1/router.py`: model
  and router registration. `backend/app/services/load_service.py` prevents
  reassignment conflicting with an explicitly attributed expense.
- `backend/alembic/versions/a3d2c4c125e1_create_financial_tables.py`: additive
  migration from `a6c39d821ef0`; it creates invoices before payments and
  removes payments before invoices on downgrade.
- `backend/alembic/versions/d8f21390b4e1_reject_nan_financial_amounts.py`:
  additive checks rejecting PostgreSQL numeric NaN in financial amounts.
- `backend/tests/integration/test_financial_api.py`,
  `backend/tests/integration/test_financial_concurrency.py`, and
  `backend/tests/unit/test_financial_dates.py`: financial behavior, tenant
  constraints, concurrency, and timezone tests.
- `README.md`, `.gitignore`, and this report document the new behavior and
  exclude the review archive.

The new tables have per-organization identity keys and tenant-composite
foreign keys. Invoice numbers and payment idempotency keys are unique per
organization. Database checks enforce positive amounts, invoice date order
and currency format, payment methods, expense categories and classifications.
Indexes cover invoice due dates/load, payment invoice/date, and expense
date/truck/load. Load IDs are deliberately not unique on invoices.
The financial migrations were reviewed and downgrade/re-upgrade executed only on the
disposable test database. They were then applied to development. Before the
second migration, all three financial tables had zero NaN amounts. All eight
planned tables exist; `alembic current` reports `f5e8a1b29c04` and
`alembic check` reports no new operations.

## API and permissions

| Method | Route | Permission |
|---|---|---|
| GET, POST | `/api/v1/invoices` | Admin or employee |
| GET | `/api/v1/invoices/{invoice_id}` | Admin or employee |
| PATCH | `/api/v1/invoices/{invoice_id}` | Admin |
| POST | `/api/v1/invoices/{invoice_id}/void` | Admin |
| GET | `/api/v1/invoices/{invoice_id}/payments` | Admin or employee |
| POST | `/api/v1/invoices/{invoice_id}/payments` | Admin |
| GET, POST | `/api/v1/expenses` | Admin or employee; employee reads are self-only |
| GET | `/api/v1/expenses/{expense_id}` | Admin or recording employee |
| PATCH | `/api/v1/expenses/{expense_id}` | Admin |

Authentication, organization scoping, CSRF, existing rate limiting, and
server-side role checks remain in force. Inaccessible tenant resources return
404. Employee expense reads use the conservative self-recorded-only policy
because the approved documents do not specify a more precise scope. No
conflict with the approved architecture was identified.

## Financial rules and locking

Invoices require delivered loads. The load row is locked before checking that
the sum of non-void invoices, including the proposed invoice or change, does
not exceed freight rate plus additional charges. Partial invoices are allowed;
void invoices free billing capacity. Invoice updates and voids acquire the
load lock followed by the invoice lock. Payments acquire the same invoice
lock, preventing overpayment and races with voids or amount changes.

Total paid is the sum of payment records; a non-void invoice's outstanding
balance is invoice amount less that sum. A void invoice retains its amount
but has zero outstanding receivable balance. Payment status is unpaid,
partially paid, or paid and remains separate from the void flag.
Voided invoices are excluded from receivables; overdue is
independently derived from a positive balance, non-void state, and a due date
before the organization's current business date. Due today is not overdue;
dispute is a separate flag. Invalid organization timezones use UTC with an
internal warning. Financial integrity failures are not silently clamped.

New payment requests return 201; equivalent idempotent retries return 200 and
the existing payment. A key reused with different payload or invoice returns
409, including concurrent conflicts after rollback and re-fetch. Once a
payment exists, the invoice number, amount, currency, issue date, and load
association cannot change. Administrators may change notes, dispute flag,
and a valid due date; invoices with payments cannot be voided. Payment
records are immutable through the API. Input money must have valid precision;
Decimal calculations use exact amounts and response money uses two decimal
places, without rounding invalid input.

Expenses can be company-wide, truck-only, load-only, or both truck and load.
Explicit truck and load references must agree. Load-only expense attribution
follows the assigned truck if a nonterminal load is reassigned; explicit
truck/load expenses block incompatible reassignment. Expense writes lock the
load before its expense row as needed; load reassignment locks the same load.
The cross-table match is enforced in application transactions rather than a
database trigger. Inactive trucks can retain and receive historical expenses.
Each expense remains a single record even when it references both resources.

Operating expenses are distinct from financing principal, financing interest,
capital expenditures, and other cash outflows. No principal/interest split is
invented. Earned load revenue, invoiced revenue, collected cash, receivables,
operating expenses, and other outflows are separate measures.

## Verification

- Final full suite: **304 passed, 0 failed, 0 skipped**, one existing
  Starlette/httpx deprecation warning. All 244 pre-review test identifiers
  were compared with the final run and remain present. Complete sanitized
  verbose output is included in the review ZIP.
- Real independent PostgreSQL sessions exercised concurrent overbilling,
  duplicate retries, competing overpayments, reused keys on different
  invoices, payment versus void/amount change, and expense creation versus
  load reassignment. Persisted invariants were checked in fresh sessions.
- Tests checked each financial composite tenant foreign key, database rejection
  of numeric NaN, validation,
  role restrictions, CSRF, billing and payment behavior, expense attribution,
  date/timezone behavior, and rollback following database errors.
- Tests ran using the existing fail-closed guard on a dedicated PostgreSQL 16
  container, private network, temporary storage, and non-superuser test role.
  Final command: `PYTHONPATH=/app pytest -p no:cacheprovider tests -vv -ra --color=no`.
- Backend image rebuilt; Compose config was valid; backend and database
  reported healthy; `/health` and `/ready` returned 200. OpenAPI contained
  all eleven new operations. PostgreSQL remains internal to Compose.
- Existing development organization, user, truck, customer, and load counts
  and row fingerprints matched the baseline after migration. No existing data
  was modified to run tests.
- Tracked and untracked text files were checked for whitespace and common
  high-confidence credential patterns; such a limited scan cannot prove all
  secrets are absent. The archive excludes actual environment files and
  redacts the initial customer name in its copy of the PRD; the approved
  source document is unchanged.

## Limitations

No credit notes, tax calculation, adjustments outside approved load revenue,
refunds, reversals, payment processing, bank/accounting integration,
amortization, depreciation, dashboard, or formal general ledger is included.
There is no full audit/reversal workflow or optimistic locking for stale forms.
The existing Starlette/httpx warning remains. Cross-table expense attribution
and aggregate billing/payment invariants depend on application transaction
paths and are not protected from arbitrary direct database writes.

## Git status

No commit or push was made. Before this report was added, tracked changes
were five files with 75 insertions and 5 deletions; 19 new implementation,
migration, and test files were untracked. This report is also untracked. The
archive is ignored. Git reported a Windows line-ending conversion warning for
`.gitignore`.

## Independent review corrections

- **Void receivables:** A void invoice now returns a zero outstanding balance
  while retaining its amount, historical data, and payment-based status.
  It is never overdue, cannot receive payments, and remains excluded from
  non-void billing totals. Voiding remains idempotent and releases billing
  capacity. Invoice and payment locking is unchanged.
- **Invoice filtering:** To preserve the unfiltered-list contract, lists with
  no void filter still include all invoices. Ordinary `unpaid` and
  `partially_paid` status filters exclude void invoices unless `void=true` is
  explicitly requested; explicit `void=false` and `void=true` remain
  available. Filters are applied before pagination and total calculation.
- **Numeric integrity:** Additive migration `f5e8a1b29c04`, parent
  `d8f21390b4e1`, adds named NaN checks on all eight load Decimal columns and
  four truck Decimal columns without changing their existing range, precision,
  or nullability rules. Invoice, payment, and expense amounts already had NaN
  checks. The request schemas reject NaN and positive/negative infinity.
- **Development data:** Pre-migration checks found zero incompatible NaN
  values in the twelve load/truck fields and all three financial amount
  fields. No data correction was required or performed. All eight existing
  tables retained their pre-migration counts and row fingerprints. The
  migration was downgraded and re-upgraded only on isolated PostgreSQL.
- **Review tests:** Void behavior, repeat requests, retrieval, filtering,
  pagination totals and rebilling are covered by the financial API regression.
  Direct PostgreSQL tests cover each affected load/truck field, valid nulls,
  zeros, and negative temperatures; schema tests cover non-finite values.
  The full isolated run passed **304 tests** with one existing warning.
- **Files modified for review:** `backend/app/services/invoice_service.py`,
  `backend/app/models/load.py`, `backend/app/models/truck.py`,
  `backend/alembic/versions/f5e8a1b29c04_reject_nan_operating_values.py`,
  `backend/tests/integration/test_financial_api.py`,
  `backend/tests/integration/test_customer_load_concurrency.py`,
  `backend/tests/integration/test_truck_database.py`,
  `backend/tests/unit/test_nonfinite_numeric.py`, `README.md`, and this report.
