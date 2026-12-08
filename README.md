# VibeTech Fleet

A multi-tenant-ready fleet management platform for trucking operations. The
current backend includes authentication, Fleet, Customer, Load, and financial APIs; other
product areas described in the approved design documents remain planned work.

## Technology

| Component | Technology |
|---|---|
| Frontend | React, TypeScript, Vite |
| Backend | Python 3.12, FastAPI |
| Database | PostgreSQL 16 |
| ORM and migrations | SQLAlchemy 2.x, Alembic |
| Testing | Pytest |
| Containerization | Docker, Docker Compose |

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

## Financial management

All financial operations require authentication and tenant-scoped access.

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

Classifications distinguish operating expenses from `financing_principal`,
`financing_interest`, `capital_expenditure`, and `other_cash_outflow`. Record
known principal and interest splits separately; no split is inferred.
Earned load revenue, invoiced revenue, collected cash, outstanding receivables,
operating expenses and other cash outflows are different measures. This is not
formal accounting or verified net profit. Credit notes, taxes, extra surcharges,
refunds, reversals, payment processing, accounting integrations, amortization
and depreciation are not implemented.

## Local Development

Prerequisites: Docker Desktop with Docker Compose and Git.

1. Copy `.env.example` to `.env` and set secure local values.
2. Start the services:

   ```powershell
   docker compose up --build -d
   ```

3. Apply database migrations:

   ```powershell
   docker compose exec backend alembic upgrade head
   ```

The numeric-integrity migration `f5e8a1b29c04` requires existing load and
truck numeric values to be free of PostgreSQL NaN. Inspect and resolve any
incompatible records deliberately before applying it; the migration does not
alter business records.

The backend is available at `http://localhost:8000`. Health and readiness
checks are `/health` and `/ready`; development OpenAPI documentation is at
`/docs`.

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

## Documentation

- [Product Requirements Document](docs/PRD.md)
- [Database Design](docs/DATABASE_DESIGN.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [UI/UX Design](docs/UI_UX_DESIGN.md)
- [Development Plan](docs/DEVELOPMENT_PLAN.md)
- [Deployment Guide](docs/DEPLOYMENT.md)
- [Fleet Implementation Report](docs/reports/FLEET_IMPLEMENTATION_REPORT.md)

## Project Status

Fleet, Customer, Load, Invoice, Payment, and Expense backend functionality is
implemented and verified locally. Financial reports and frontend workflows
are not implemented.
Production deployment, monitoring, and academic submission requirements remain
pending; no deployment or uptime-monitoring status is claimed here.

## Academic Project

Developed as part of ACS 3220 — Docker, DevOps, and Deployments at Dominican
University of California.

## Author

Sunil Nath — [GitHub](https://github.com/YogiSunil)

## License

All rights reserved.
