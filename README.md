# VibeTech Fleet

[![CI](https://github.com/YogiSunil/vibetech-fleet/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/YogiSunil/vibetech-fleet/actions/workflows/ci.yml)
[![Website status](https://img.shields.io/website?url=https%3A%2F%2Ffleet.myvibetech.com%2Ffrontend-health&label=website)](https://fleet.myvibetech.com/frontend-health)

**Production:** [https://fleet.myvibetech.com](https://fleet.myvibetech.com)

A multi-tenant-ready fleet management platform for trucking operations. The
current backend includes authentication, Fleet, Customer, Load, financial, rate
calculator, dashboard, Settings, and User Management APIs; other
product areas described in the approved design documents remain planned work.

## Technology

| Component | Technology |
|---|---|
| Frontend | React, TypeScript, Vite, Tailwind CSS, shadcn/ui, TanStack Query, Recharts |
| Backend | Python 3.12, FastAPI |
| Database | PostgreSQL 16 |
| ORM and migrations | SQLAlchemy 2.x, Alembic |
| Testing | Pytest, Vitest, React Testing Library, Playwright |
| Containerization | Docker, Docker Compose |

## Architecture and deployment

The browser connects over HTTPS to the `fleet` frontend on Azure. CapRover's
reverse proxy terminates HTTPS; frontend Nginx serves the React application and
forwards same-origin `/api/` requests to `fleet-backend` on port 8000. FastAPI
uses the private `fleet-db` PostgreSQL 16 service and Alembic migrations.
Docker Swarm runs the CapRover services. Spaceship hosts DNS.

The production deployment uses CapRover 1.16.2. UptimeRobot monitors the
application at a five-minute interval (monitor ID `804986172`, reported by the
operator). The website badge above is an independent live HTTP check, not an
UptimeRobot status badge. A working UptimeRobot badge requires a public
status-page or badge URL; the monitor ID alone is insufficient.

The deployment procedure, environment settings, health checks, and operational
limitations are in the [deployment guide](docs/DEPLOYMENT.md).

## Continuous integration

GitHub Actions runs on pushes and pull requests targeting `main`, and can also
be started manually from the repository's Actions tab. The workflow uses
read-only repository permissions, immutable action commit pins, and isolated
test-only databases; it does not deploy the application or use production
credentials.

The backend job runs the complete Python 3.12/PostgreSQL 16 test suite with the
repository's non-superuser database guard and checks Alembic upgrade, current
head, and schema consistency. The frontend job runs type-checking, lint, Vitest,
and the production build on Node 24. The Docker/browser job builds both images,
starts a uniquely named disposable Compose stack, checks health/readiness and
the Nginx API proxy, applies migrations, and runs the existing Playwright suites
against fictional accounts. The ordinary browser suites and final integration
suite use separate fresh databases.

To run the same isolated Docker and browser checks locally, install the
frontend dependencies and Playwright's browser first:

```bash
cd frontend
npm ci
npx playwright install chromium
cd ..
python scripts/ci_compose_smoke.py
```

The script generates temporary test-only credentials and a private environment
file, uses a unique Compose project and database volume, and removes only that
disposable stack. It does not read or overwrite the normal `.env` file or the
development database volume. For the backend test setup and frontend unit
commands, see [Tests](#tests). To inspect a hosted run, open the repository's
Actions tab, select the CI run and job, then review the failed step logs. A
green local run does not imply that GitHub-hosted CI or production deployment
has been verified.

## Settings and user management

Both roles can view company information and update their own name and password
at `/settings`; only administrators can change company details or manage users
at `/settings/users`. Company currency remains read-only. Changing the IANA
timezone affects business-date reporting and date presentation; existing UTC
load-list filters retain their documented behavior.

Administrators manually provision accounts by creating a user with a temporary
password, communicating it through a secure channel, and asking the user to
change it. Passwords must contain 12–128 characters. An administrator-assisted
reset requires the administrator's current password. Email invitations and
password recovery are not implemented. Users cannot change their own email.

User changes are tenant-scoped. Administrators cannot demote or deactivate
themselves, and organization-level transactional locking preserves at least
one active administrator. Changes to a user's role, activation, email, or
password invalidate that user's earlier tokens. Password changes require a
new sign-in. Logging out clears the browser cookie but does not independently
revoke copies of previously issued tokens. Authentication and password attempt
limits are process-local, not shared across instances.

Migration `b721e9f4d830` adds a default-zero authentication version without
changing existing passwords. Apply the normal `alembic upgrade head` before
starting the updated backend. Tokens issued before the migration lack the
version claim and are rejected; users must sign in again. Do not downgrade a
live database merely to test migrations.

## Fleet API

All Fleet routes are under `/api/v1/trucks`. Every route requires an
authenticated user and uses the organization attached to that verified session;
clients cannot set truck ownership. Administrators can create and modify
trucks. Employees have read-only access. Requests that target another
organization's truck return `404`.

| Method | Route | Access |
|---|---|---|
| GET | `/api/v1/trucks` | Administrator, employee |
| POST | `/api/v1/trucks` | Administrator |
| GET | `/api/v1/trucks/{truck_id}` | Administrator, employee |
| PATCH | `/api/v1/trucks/{truck_id}` | Administrator |
| PATCH | `/api/v1/trucks/{truck_id}/status` | Administrator |
| GET | `/api/v1/trucks/{truck_id}/operating-profile` | Administrator, employee |

The list endpoint returns `items`, `total`, `limit`, and `offset`. It supports
`limit` (default 20, maximum 100), `offset` (default 0), substring `search`
(unit number, make, model, VIN, or license plate), `status`, and
`equipment_type` filters. Results have deterministic unit-number/ID ordering.

Supported equipment types are `straight_truck`, `tractor`, `cargo_van`, and
`other`. Supported statuses are `available`, `dispatched`, `maintenance`, and
`inactive`. Setting a truck to `inactive` deactivates it without deleting its
history. Status changes use the dedicated status route.

Truck operating profiles include fuel type, average MPG, fixed cost per day,
maintenance cost per mile, driver compensation type, and driver compensation
rate. Decimal fields are stored using PostgreSQL `NUMERIC` and serialized as
decimal strings in API responses. Compensation types are `per_mile`, `per_day`,
`per_load`, `percentage`, and `manual`.

Truck modifications lock the matching organization-scoped row while validating
and saving. This does not detect stale edits submitted from previously loaded
forms; optimistic concurrency control remains future work.

## Customers and loads

Both administrators and employees can use these authenticated, tenant-scoped
operations:

| Method | Route |
|---|---|
| GET, POST | `/api/v1/customers` |
| GET, PATCH | `/api/v1/customers/{customer_id}` |
| GET, POST | `/api/v1/loads` |
| GET, PATCH | `/api/v1/loads/{load_id}` |
| PATCH | `/api/v1/loads/{load_id}/status` |

Customer types are `broker`, `direct_shipper`, and `other`. Customer PATCH can
activate or deactivate an existing customer; existing loads retain their
associations. Lists accept `limit`, `offset`, `search`, `customer_type`, and
`is_active`.

Loads begin `booked`. Valid transitions are `booked` to `in_transit` or
`cancelled`, and `in_transit` to `delivered` or `cancelled`; terminal states
cannot transition further. Repeating the current status is idempotent. Delivery
accepts a timezone-aware actual timestamp that is not in the future, or records
the current UTC time if omitted. Creation and ordinary PATCH cannot set it;
non-delivered loads cannot have one.

Several booked loads can reference a truck. Dispatch requires an `available`
truck, and a database index prevents two in-transit loads on the same truck.
Assigning an inactive customer or an inactive or maintenance truck is rejected.
Dispatch atomically changes the truck to `dispatched`; delivery or cancellation
of an in-transit load releases it to `available` if no other active assignment
exists. Creating or cancelling a booked load does not change truck status.
Trucks with in-transit loads cannot be manually changed away from `dispatched`.
Delivered/cancelled associations are preserved; delivered revenue and actual
delivery time cannot be edited.

Load lists support `limit`, `offset`, `search`, `status`, `customer_id`,
`truck_id`, `pickup_from`, `pickup_to`, `delivered_from`, and `delivered_to`.
Date filters use inclusive UTC calendar dates, independently of organization
timezone. Both lists order deterministically and return a matching total.

Load revenue is freight rate plus additional charges, not profit. Total mileage
is unknown until loaded, deadhead, and repositioning miles are all known.
Revenue-per-mile values are null when their mileage denominator is unknown or
zero. Decimal responses are serialized as strings.

The authenticated Load Management interface at `/loads` and `/loads/{id}`
supports searching, filtering, pagination, creation, editing, and confirmed
dispatch, delivery, and cancellation for administrators and employees.
Customer and truck choices include all API pages; historical assignments are
preserved when editing. The backend remains authoritative for assignment and
truck status changes. Scheduled and actual timestamps are displayed and entered
in the organization's timezone; ambiguous or nonexistent local input times are
rejected. List date filters use UTC calendar dates as described above.

## Financial management

All financial operations require authentication and tenant-scoped access.
The `/invoices` interface supports delivered-load invoicing, partial billing,
invoice details, payment history, and authenticated PDF preview, download, and
printing from the invoice detail page. Administrators can edit eligible
invoices, void unpaid invoices and record payments received outside the
application; employees can view, create, and generate PDFs for invoices but
cannot modify them or record payments. The PDF endpoint is
`GET /api/v1/invoices/{id}/pdf`; its `disposition` is `inline` by default and
may be set to `attachment` for download. It is tenant-scoped, requires the
existing HTTP-only cookie session, and sends private no-store responses.
The PDF shows the invoice's own amount (not the full load revenue), current
payments and outstanding balance, plus the saved invoice status. A void
invoice retains its original amount and payment history but shows zero
outstanding balance. Printing opens the PDF in the browser's native viewer;
browser pop-up and print behavior varies. Payment amounts remain decimal
strings and balances come from the backend.

Invoice creation saves a tenant-scoped snapshot of company, customer billing,
and shipment identity for later PDF generation, including the organization's
timezone. Shipment timestamps are rendered in that snapshotted timezone;
invoice issue and due dates remain calendar dates. This keeps those displayed
details stable if the source records are edited. Migration
`9c4d2e8a731b` adds the snapshot column and reconstructs snapshots for existing
invoices from current records; those documents are marked
`migration_current_records` because they do not prove what the original
issued invoice contained. Apply it through the normal `alembic upgrade head`
deployment process after a protected backup and migration review. The PDF
renderer uses bundled fonts and in-memory output; it does not persist
generated documents or log customer billing contents.

An uncertain payment can be retried with the same request and idempotency key
while the page remains open or after navigation within the application. After a
browser refresh the original payload is not retained: refresh the payment
history, compare it with external records, and explicitly confirm reconciliation
before recording another payment. A browser-local marker signals this situation;
it contains no payment payload or credentials. Clearing browser storage or
using another browser or device removes this warning, so reconcile independently
before recording a replacement payment.

Expense creation also accepts an optional organization-scoped
`idempotency_key`. The current frontend supplies one; equivalent retries return
the existing expense and conflicting reuse returns 409. Legacy clients may
omit the key and do not receive this protection. A retry after an edit returns
the current expense record. Expense recovery uses the same browser-local
marker and explicit reconciliation policy as payments. The original request
payload is held only in memory and is lost on reload or identity change.
Where available, Web Locks prevent simultaneous submissions in cooperating
tabs. Without Web Locks, local storage is not an atomic cross-tab lock. Neither
mechanism prevents independently keyed transactions from other devices or
browsers. A successful save followed by a failed financial-data refresh is
reported separately; reload or retry the refresh rather than submitting again.

Migration `c84a1f7e28d6` adds nullable expense idempotency fields and preserves
legacy records and requests. Back up the database, verify migrations in an
isolated database, and run `alembic upgrade head` before deploying the updated
backend. See [backup and restore](docs/BACKUP_RESTORE.md).

| Route | Read | Create | Modify |
|---|---|---|---|
| `/api/v1/invoices` and `/api/v1/invoices/{id}` | Admin, employee | Admin, employee | Admin |
| `/api/v1/invoices/{id}/void` | — | Admin | — |
| `/api/v1/invoices/{id}/payments` | Admin, employee | Admin | Not supported |
| `/api/v1/expenses` and `/api/v1/expenses/{id}` | Admin; employees see their own | Admin, employee | Admin |

Invoices require delivered loads. Multiple non-void invoices may partially
bill a load, but their total cannot exceed its freight rate plus approved
additional charges. Payment totals, outstanding balance and `unpaid`,
`partially_paid` or `paid` status are derived from transactions. A void invoice
retains its original amount and payment status but has zero outstanding
receivable balance and is never overdue. An unfiltered invoice list includes
both void and non-void invoices. The `unpaid` and `partially_paid` payment
status filters exclude void invoices unless `void=true` is explicitly supplied;
`void=false` restricts the list to non-void invoices. Overdue is a separate
indicator, true only for a non-void invoice with a positive balance past its due date.
Business dates use the organization's timezone, with logged UTC fallback for
an invalid timezone. A disputed invoice remains independently flagged.

Invoice creation snapshots the company, customer billing identity, and shipment
details used on the PDF. These details do not change when the source records
are later edited. Existing invoices receive a migration-time snapshot from
currently available records; that reconstruction is not evidence of the
original issued document. The invoice's permitted current fields and payment
totals remain authoritative and dynamic; the system does not keep a revision
ledger. A carrier logo and configured payment instructions are not available,
so PDFs use a text-only company header and do not invent remittance details.

Payment POST requires a client-generated UUID `idempotency_key`. A new payment
returns 201; an equivalent retry returns 200 and the original transaction,
including after the invoice is fully paid. Reusing the key for a different
payload returns 409. Payments cannot exceed the remaining balance. Once any
payment exists, the invoice number, amount, currency, issue date and load
association are frozen; notes, dispute state and a valid due date remain
editable by an administrator. An invoice with payments cannot be voided.

Invoice creation and updates lock the parent load before calculating billed
revenue; updates and voids then lock the invoice. Payments lock the invoice,
serializing them against competing payments, amount changes and voids.
Amounts use `NUMERIC(14,2)` and Decimal arithmetic. Incoming non-finite values
and amounts with unsupported precision are rejected; output is formatted to
two decimal places. PostgreSQL checks also reject NaN for load financial,
mileage, weight and temperature values, truck operating values, and financial
amounts.

Expenses can be company-wide, truck-specific or load-specific. When both
references are supplied, the truck must match the load. A load-only expense's
effective truck follows reassignment of a nonterminal load; an explicit
truck/load expense blocks conflicting reassignment. Delivered-load attribution
is preserved. Truck/load matching is enforced transactionally in the service,
not with a cross-table database constraint. Inactive trucks can retain and
receive historical expenses. A combined reference is one expense, not two.

The `/expenses` interface supports expense creation, filtering, details and
administrator editing. Employees can create expenses and view only their own
records; administrators can view organization expenses. Truck and load choices
include all API pages, and the backend validates attribution. Expense amounts
remain decimal strings. If a request's outcome is uncertain, reconcile the
refreshed expense list and external records before submitting another record.

Classifications distinguish operating expenses from `financing_principal`,
`financing_interest`, `capital_expenditure`, and `other_cash_outflow`. Record
known principal and interest splits separately; no split is inferred.
Earned load revenue, invoiced revenue, collected cash, outstanding receivables,
operating expenses and other cash outflows are different measures. This is not
formal accounting or verified net profit. Credit notes, taxes, extra surcharges,
refunds, reversals, payment processing, accounting integrations, amortization
and depreciation are not implemented.

## Fictional showcase

The showcase is optional, development-only, and never runs at startup. It
creates a separate fictional organization with example.com accounts and
synthetic operating and financial records; it does not overwrite existing
accounts. From the project directory, after applying migrations, invoke:

```powershell
docker compose exec -it backend python -m app.scripts.seed_showcase
```

Enter and confirm separate passwords securely at the prompts. The script prints
the fictional account email addresses, not passwords. Repeating the command
does not duplicate or reset the showcase. Existing conflicting account emails
abort creation. Never run this workflow against production; provision any
public demonstration separately.

## Rate calculator

The `/rate-calculator` interface is available to administrators and employees.
Select a truck to load its operating profile, enter trip assumptions and
optionally compare a broker offer. Profile values can be overridden temporarily
or restored without changing the saved truck. The interface displays backend
break-even and target rates, per-mile values, a base cost breakdown and, when
an offer is supplied, offer-dependent costs, surplus, margin and evaluation.
Changing inputs marks previous results out of date. Estimates do not create or
modify business records and are not guarantees of profitability.

`POST /api/v1/rate-calculator/calculate` requires an authenticated administrator or employee
and an allowed Origin. The truck must belong to the authenticated
organization. Calculation reads, but never changes, the truck profile. Omitted
MPG, fixed cost per day, maintenance cost per mile, driver pay type and driver
pay rate use the profile; request overrides, including zero, take precedence.
Missing required assumptions return 422. Manual pay requires `manual_driver_cost`;
an `allocated_fixed_cost_override` replaces daily cost times trip days.
Deadhead and repositioning miles, reefer fuel, tolls, other trip costs,
factoring percent and desired margin default to zero. Loaded miles, trip days
and fuel price are required. Broker offer is optional. Null overrides, negative
costs, non-finite values, excessive precision, nonpositive loaded miles, MPG or
trip days, trip durations over 365 days, and impossible percentage denominators
are rejected. Request Decimal precision and bounds are specified in the API
schema.

For example, with a real organization-owned truck ID:

```json
{
  "truck_id": "00000000-0000-0000-0000-000000000001",
  "loaded_miles": "800", "deadhead_miles": "100", "repositioning_miles": "100",
  "trip_days": "2", "fuel_price_per_gallon": "4", "average_mpg": "10",
  "driver_pay_type": "per_mile", "driver_pay_rate": "0.5",
  "fixed_cost_per_day": "100", "maintenance_cost_per_mile": "0.1",
  "reefer_fuel_cost": "50", "toll_cost": "20", "other_trip_cost": "30",
  "factoring_fee_percent": "5", "desired_margin_percent": "15",
  "broker_offer": "1700"
}
```

The response contains the effective profile and its sources, trip assumptions,
cost breakdown, actionable quotes, per-mile values and optional offer analysis.
For this example the breakdown has `"base_trip_cost": "1300.00"`, the response
has `"break_even_freight_rate": "1368.43"` and
`"target_freight_rate": "1625.00"`, and the offer has
`"estimated_surplus": "315.00"` and `"evaluation": "meets_target"`.

Total miles are loaded plus deadhead plus repositioning. Fuel is total miles
divided by MPG times fuel price; maintenance is total miles times maintenance
rate. Driver compensation is miles times rate, days times rate, a per-load
rate, or the supplied manual cost. Base cost includes these costs, allocated
fixed costs and other trip costs, but excludes factoring. For percentage pay,
driver pay is based on gross freight revenue and base cost excludes this
revenue-dependent amount. With factoring fraction `f`, percentage driver
fraction `p` (zero for other pay types), and desired margin fraction `m`,
break-even is `base / (1 - f - p)` and target is
`base / (1 - f - p - m)`. Offer surplus is the offer less base, factoring and
percentage driver pay. No offer means no invented percentage driver cost.

Calculations use Decimal without intermediate rounding. Display currency uses
two decimals, half up; break-even and target quotes round **up** to cents, and
offer classifications compare against those displayed thresholds. Gallons,
per-mile values and offer margin use four decimals, half up; input mileage is
retained at its supplied precision. An offer of zero has a null margin.
Estimated trip surplus is an estimate, not verified net profit.

## Dashboard

| Route | Access |
|---|---|
| `GET /api/v1/dashboard/summary` | Admin (financial and operational); employee (operational only) |
| `GET /api/v1/dashboard/trucks` | Admin |
| `GET /api/v1/dashboard/revenue-expenses` | Admin |
| `GET /api/v1/dashboard/receivables` | Admin |

Summary, trucks and chart accept inclusive organization-local `start_date` and
`end_date` and optional organization-owned `truck_id`. Defaults are the first
day of the current local month and today, respectively; the maximum range is
366 calendar days (dates from 1900 through 9998). Delivered timestamp
boundaries are local midnight to the next local midnight converted to UTC,
including daylight-saving changes. Financial date columns use inclusive local
dates. Invalid organization timezones use the existing logged UTC fallback.
This differs from the existing load-list UTC calendar-date filters.

Earned revenue is delivered-load freight plus charges during the period;
invoiced revenue is non-void invoice amounts by issue date; collected cash is
payments by payment date. Operating expenses are recorded operating expenses
by expense date; other classifications are separate. Recorded operating
surplus is earned revenue minus operating expenses. Recorded cash movement is
collected cash minus all recorded cash outflows. Neither is audited profit, a
bank balance, or a formal cash-flow statement.

Outstanding and overdue receivables are **current snapshots** of non-void
invoices less all their payments, independent of the selected activity dates.
Due today is not overdue; disputed outstanding amounts overlap other totals.
Mutable invoice data cannot reconstruct historical receivable snapshots.
Operational status counts are also current snapshots, while completed loads
are period activity. Each dashboard response uses one read-only repeatable-read
transaction; separate requests can see different committed data.

An expense belongs to its explicit truck, otherwise its load's current truck,
otherwise it is unallocated. Combined truck/load references count once;
unallocated operating expenses are reported separately and are never assigned
to a truck. Truck direct contribution excludes unallocated costs. Mileage uses
only delivered loads with all three mileage components; aggregate per-mile
metrics are null if any delivered load has incomplete mileage or total mileage
is zero. Truck results paginate with `limit` (default 20, maximum 100) and
`offset`. Charts use zero-filled daily buckets for up to 91 calendar days,
otherwise monthly buckets. These analytics are not live tracking, market-rate
intelligence or a formal accounting system.

## Local Development

Prerequisites: Docker Desktop with Docker Compose and Git.

1. Clone the repository and create local configuration:

   ```powershell
   git clone https://github.com/YogiSunil/vibetech-fleet.git
   cd vibetech-fleet
   Copy-Item .env.example .env
   ```

   Edit `.env`: replace the placeholder database password and JWT secret with
   local values, use a JWT secret of at least 32 characters, and ensure the
   database password in `DATABASE_URL` matches `POSTGRES_PASSWORD`. Never
   commit `.env` or use production credentials locally.
2. Build and start the services:

   ```powershell
   docker compose build
   docker compose up --build -d
   ```

3. Apply database migrations:

   ```powershell
   docker compose exec backend alembic upgrade head
   ```

Stop the stack with `docker compose down`; it preserves the database volume.
Individual image builds, if needed, can be run from the repository root with
`docker build -t vibetech-fleet-backend -f Dockerfile .` and
`docker build -t vibetech-fleet-frontend -f frontend/Dockerfile frontend`.
For normal local use, Compose supplies the required environment and networking.

The numeric-integrity migration `f5e8a1b29c04` requires existing load and
truck numeric values to be free of PostgreSQL NaN. Inspect and resolve any
incompatible records deliberately before applying it; the migration does not
alter business records.

The backend is available at `http://localhost:8000`. Health and readiness
checks are `/health` and `/ready`; development OpenAPI documentation is at
`/docs`.

The application is at **http://localhost:3000**. Sign in with an existing
active account; the application does not create accounts or default passwords.
For a new local development database only, the existing interactive command
`docker compose exec backend python -m app.scripts.seed_demo` can create a demo
administrator after prompting for a password. It does not reset an existing
account. Do not run it in production or against a database containing data you
do not want changed.

For frontend development, run the backend and database with Compose, then:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173. Vite proxies `/api` to the backend at
`127.0.0.1:8000`; Docker Nginx proxies the same paths to `backend:8000`.
Use `localhost` as the browser hostname so the existing origin policy accepts
login and logout. The backend owns authentication, authorization, HTTP-only
session cookies, and origin-based CSRF checks; no authentication token is stored
in browser storage. Only the theme preference is persisted locally.

The login, dashboard, Customers, Fleet, Loads, Invoices, Expenses, and Rate
Calculator pages are functional. Both
administrators and employees can search, filter, create, and edit customers,
including activating or deactivating them. Both roles can view trucks and their
operating profiles; only administrators can create or modify trucks and change
their status. Settings and user management are available to authorized users.
Administrators see operational and
financial analytics; employees see operational metrics only. Dashboard activity
dates use the organization's timezone, while receivables and status counts are
current snapshots. Per-mile metrics are unavailable when mileage is incomplete
or zero. A chart converts decimal strings to JavaScript numbers for plotting;
displayed monetary totals retain string-based precision.

Frontend checks, from `frontend`:

```powershell
npm ci
npm run typecheck
npm run lint
npm test
npm run build
```

The optional `npm run test:browser` requires a separately provisioned,
disposable backend and fictional administrator and employee accounts sharing
a test-only password. Set `E2E_BASE_URL`, `E2E_ADMIN_EMAIL`,
`E2E_EMPLOYEE_EMAIL`, and `E2E_TEST_PASSWORD` in the process environment.
The fixture must include a truck named `DEMO-101` with MPG 10, fixed cost per
day 100, maintenance cost per mile 0.1, and per-mile driver pay 0.5, plus
nonzero activity for the current month. Set `CHROME_PATH` to an installed Chrome executable, or
install Playwright's Chromium with `npx playwright install chromium`.
Optional `E2E_SCREENSHOTS` names an existing output directory. Never point
these tests at production or use real credentials; they sign in and out,
clear browser cookies, and exercise filters.

## Tests

Integration tests require `APP_ENV=testing` and an explicit
`TEST_DATABASE_URL` for the non-superuser `fleet_test`, the database
`vibetech_fleet_test`, and host `fleet-test-db`. The guard sets the application's
database URL before integration modules are imported; it never falls back to
the development URL. The names alone cannot prove a database is disposable:
the operator must create it on a separate private Docker network as below.
Never use an existing development or production database. Concurrent tests
commit fictional records, so use a fresh disposable instance.

From the project root, this PowerShell example creates an isolated in-memory
PostgreSQL container and a test-only role. The sample passwords and signing key
are for this temporary instance only. It stops only the container and network
created by this invocation:

```powershell
$id = [guid]::NewGuid().ToString('N')
$network = "fleet-test-$id"
$container = "fleet-test-db-$id"
$url = 'postgresql+psycopg://fleet_test:temporary-test-only@fleet-test-db/vibetech_fleet_test'
docker compose build backend
if ($LASTEXITCODE -ne 0) { throw 'Backend build failed' }
docker network create $network
if ($LASTEXITCODE -ne 0) { throw 'Test network creation failed' }
try {
    docker run -d --rm --name $container --network $network --network-alias fleet-test-db --tmpfs /var/lib/postgresql/data -e POSTGRES_USER=fleet_test_admin -e POSTGRES_PASSWORD=temporary-admin-only -e POSTGRES_DB=vibetech_fleet_test postgres:16-alpine
    if ($LASTEXITCODE -ne 0) { throw 'Test database start failed' }
    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        docker exec $container pg_isready -U fleet_test_admin -d vibetech_fleet_test
        if ($LASTEXITCODE -eq 0) { $ready = $true; break }
        Start-Sleep -Seconds 1
    }
    if (-not $ready) { throw 'Test database is not ready' }
    docker exec $container psql -v ON_ERROR_STOP=1 -U fleet_test_admin -d vibetech_fleet_test -c "CREATE ROLE fleet_test LOGIN PASSWORD 'temporary-test-only' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION" -c 'ALTER DATABASE vibetech_fleet_test OWNER TO fleet_test'
    if ($LASTEXITCODE -ne 0) { throw 'Test role setup failed' }
    docker run --rm --network $network -e APP_ENV=testing -e "DATABASE_URL=$url" -e JWT_SECRET_KEY=temporary-test-signing-key-0123456789abcdef vibetech-fleet-backend alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Test migration failed' }
    docker run --rm --network $network -v "${PWD}\backend\tests:/app/tests:ro" -e APP_ENV=testing -e "TEST_DATABASE_URL=$url" -e JWT_SECRET_KEY=temporary-test-signing-key-0123456789abcdef vibetech-fleet-backend sh -c 'PYTHONPATH=/app pytest -p no:cacheprovider tests -q'
    if ($LASTEXITCODE -ne 0) { throw 'Tests failed' }
}
finally {
    if (docker ps -q --filter "name=^/$container$") { docker stop $container }
    docker network rm $network
}
```

For unit-only runs, select `tests/unit`; no PostgreSQL connection is required.
Configure the normal required application settings for those tests. The project
also includes PostgreSQL checks for tenant isolation, constraints, concurrent
updates, duplicate creation, and transaction recovery.

Frontend checks run from `frontend`:

```bash
npm ci
npm run typecheck
npm run lint
npm test
npm run build
```

For the isolated Docker and browser integration workflow, install Chromium with
`npx playwright install chromium` from `frontend`, then run
`python scripts/ci_compose_smoke.py` from the repository root. It builds both
images, verifies Compose migrations and health endpoints, and runs all existing
Playwright suites against fresh fictional records. It never uses the normal
development database or `.env`.

## Documentation

- [Product Requirements Document](docs/PRD.md)
- [Database Design](docs/DATABASE_DESIGN.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [UI/UX Design](docs/UI_UX_DESIGN.md)
- [Development Plan](docs/DEVELOPMENT_PLAN.md)
- [Deployment Guide](docs/DEPLOYMENT.md)
- [Fleet Implementation Report](docs/reports/FLEET_IMPLEMENTATION_REPORT.md)

## Project Status

Fleet, Customer, Load, Invoice, Payment, Expense, Rate Calculator, Dashboard,
Settings and User Management workflows are implemented. The application is
deployed on Azure/CapRover; production health and readiness endpoints responded
successfully on December 10, 2026. The hosted CI run for `9f93e17` passed;
later changes require a subsequent hosted run. See
[requirements.md](requirements.md) for submission status and outstanding items.

## Academic Project

Developed as part of ACS 3220 — Docker, DevOps, and Deployments at Dominican
University of California.

## Author

Sunil Nath — [GitHub](https://github.com/YogiSunil)

## License

All rights reserved.
