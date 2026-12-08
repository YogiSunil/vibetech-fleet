# Customer and Load Management Implementation Report

**Status:** Implemented for human review; not a production deployment.

## Executive summary and baseline

Customer and Load management were added to the existing modular backend with
tenant-scoped APIs, database constraints, lifecycle validation, and tests.
The starting branch was `main`, commit `e595ddebaec1bdb360322ab3be223e37c92e3127`,
with a clean Git worktree. Compose configuration was valid, backend and
PostgreSQL were healthy, Alembic was at `f062ccb2f560`, and the baseline
isolated PostgreSQL suite passed **149 tests**, with one existing warning.

## Files created and modified

- `backend/app/models/customer.py` and `backend/app/models/load.py`: typed
  SQLAlchemy models, tenant keys, constraints, and indexes.
- `backend/app/schemas/customer.py` and `backend/app/schemas/load.py`: request
  and response validation, partial updates, and Decimal-derived values.
- `backend/app/services/customer_service.py` and
  `backend/app/services/load_service.py`: scoped queries, locking, business
  rules, and transaction handling.
- `backend/app/api/v1/endpoints/customers.py` and
  `backend/app/api/v1/endpoints/loads.py`: the nine operations below.
- `backend/alembic/versions/8545b8aa2ec3_create_customers_and_loads.py`:
  additive migration.
- `backend/alembic/versions/a6c39d821ef0_require_delivery_status_for_timestamp.py`:
  additive delivery-timestamp constraint.
- `backend/app/db/errors.py`: shared, safely logged database operation wrapper.
- `backend/tests/unit/test_customer_load_schema.py`,
  `backend/tests/integration/test_customer_load_api.py`, and
  `backend/tests/integration/test_customer_load_concurrency.py`: validation,
  API, database integrity, and independent-session concurrency tests.
- `backend/app/models/__init__.py` and `backend/app/api/v1/router.py`: register
  the new models and routers.
- `backend/app/services/truck_service.py`: prevent manual status changes away
  from dispatched while the truck has an in-transit load.
- `backend/tests/unit/test_fleet_db_errors.py`: exercise the shared wrapper.
- `README.md`: operations, permissions, workflow, and test documentation.
- `.gitignore`: exclude local customer/load review archives.
- `docs/reports/CUSTOMERS_LOADS_IMPLEMENTATION_REPORT.md`: this report.

Previously committed migrations and approved project documentation were not
modified. The Fleet test database guard was not changed.

## Schema and migration

Migration `8545b8aa2ec3`, parent `f062ccb2f560`, creates customers before
loads and removes loads before customers on downgrade. Additive migration
`a6c39d821ef0`, parent `8545b8aa2ec3`, prohibits actual delivery timestamps
outside delivered status. The development database is at this head;
`alembic check` reports no new operations.
Downgrade and re-upgrade were tested only on a disposable PostgreSQL database.

Customers have the specified contact, billing, activation, and timestamp
fields. Their organization FK uses restricted deletion, `(organization_id,
id)` is unique, customer type and nonnegative payment terms are checked, and
`(organization_id, company_name)` is indexed. Company names are not unique.

Loads have all requested identifiers, shipment, financial, document, and
timestamp fields. They enforce tenant-composite customer and truck foreign
keys, unique `(organization_id, id)` and `(organization_id, load_number)`,
valid status, nonnegative revenue/mileage, positive weight, temperature and
schedule ordering, and required truck/delivery time in delivered state.
In-transit loads require a truck. Indexes cover tenant/status, tenant/truck,
tenant/customer, and tenant/actual delivery. A PostgreSQL partial unique index
allows at most one in-transit load for each tenant/truck.
The new check supplements the existing delivered-load check requiring a truck
and timestamp. Future timestamp rejection is enforced by the API rather than
a time-dependent database check.

## API and permissions

All operations require an authenticated administrator or employee; writes
remain subject to existing CSRF protection. Create returns 201, reads/updates
return 200, and missing or cross-organization resources return 404.

| Method | Route |
|---|---|
| GET, POST | `/api/v1/customers` |
| GET, PATCH | `/api/v1/customers/{customer_id}` |
| GET, POST | `/api/v1/loads` |
| GET, PATCH | `/api/v1/loads/{load_id}` |
| PATCH | `/api/v1/loads/{load_id}/status` |

Customer lists filter by type and active state, with search over company,
contact, MC, USDOT, and email. Load search covers internal/broker numbers,
driver, addresses, and customer; filters cover status, customer, truck,
scheduled pickup dates, and actual delivery dates. Both lists support
pagination, total counts, and deterministic ordering. Date bounds are
inclusive UTC calendar dates, not organization-local dates.

## Isolation, workflow, and transactions

The verified authentication context supplies the organization; request
schemas reject tenant IDs, primary keys, timestamps, and unknown fields.
Tenant-composite FKs also prevent cross-organization associations.

Loads begin booked; valid transitions are booked to in-transit or cancelled,
and in-transit to delivered or cancelled. Repeating the current status is
idempotent unless it attempts to change the delivery timestamp. Only the
delivery status operation accepts an actual timestamp; it must be timezone
aware and no later than the current time, and defaults to current UTC when
omitted. Terminal status cannot transition further.
Delivered/cancelled customer and truck attribution is immutable; delivered
revenue and actual delivery time are also immutable. These are explicit
historical-integrity decisions, not a complete future invoice audit system.

Multiple booked loads may reference one truck. New assignments reject inactive
customers and inactive or maintenance trucks. Dispatch requires the truck
status to be available, and the partial unique index additionally enforces
one in-transit load per truck. Dispatch changes the truck to dispatched;
delivery or cancellation releases it to available if no other active load
exists. Booking and booked cancellation leave truck status unchanged. Manual
changes away from dispatched are rejected while an in-transit load exists.
Future booking-overlap detection is not included.

Read-modify-write customer/load operations use row locks and refresh the
locked record before merged validation. Operations acquiring more than one
kind of lock acquire customer, then truck, then load; dispatch and truck
status changes lock the truck before the load. Failed writes roll back.
Duplicate numbers and conflicting active assignments return 409, recognized
database check violations return 422, and unexpected database failures return
safe 500 responses without SQL or parameters. A shared database utility rolls
back and logs unexpected SQLAlchemy errors without their SQL or values.
Row locking does not detect
edits submitted from a stale browser form.

Revenue is freight rate plus additional charges, not profit. Total mileage
is null unless loaded, deadhead, and repositioning miles are all known.
Revenue-per-mile values are null for unknown or zero denominators. Decimal
values are serialized as strings.

## Verification

- Full isolated suite: **198 passed, 0 failed, 0 skipped**, with one existing
  Starlette/httpx deprecation warning. All 187 prior test identifiers were
  compared against the final run and remain covered; 11 new cases exercise the
  review corrections. The complete sanitized
  verbose output is included in the review archive.
- Independent PostgreSQL sessions exercised duplicate load creation, competing
  dispatches for one truck, competing terminal transitions, deactivation
  versus dispatch, delivery versus manual status changes, repeated terminal
  transitions after reassignment, and locked merged-profile validation.
  Database tests exercised cross-tenant foreign keys, the new timestamp
  constraint, and rollback after both records were flushed.
- The test database was a separately networked, disposable PostgreSQL 16
  instance with in-memory storage and a non-superuser test role. Existing
  safeguards were used unchanged.
- Docker backend image rebuilt, development migration applied, both services
  reported healthy, `/health` and `/ready` passed, and OpenAPI contained all
  nine new operations. PostgreSQL remains internal to Compose.
- Before applying the new constraint, development data had zero incompatible
  timestamps and zero in-transit loads with non-dispatched trucks. No data
  correction was made. Organization, user, truck, customer, and load counts
  and fingerprints matched before and after the migration.
- Compose configuration and tracked whitespace checks passed. Included
  untracked source files were also scanned for trailing whitespace and common
  credential patterns; this limited scan cannot prove the absence of all
  secrets. No actual environment files were included in the review archive.
- Final suite command inside the backend image:
  `PYTHONPATH=/app pytest -p no:cacheprovider tests -vv -ra --color=no`.
  The README documents disposable database provisioning and migration.

## Limitations and decisions

- Employee customer deactivation is allowed: the approved PRD says employees
  manage customers and the architecture marks customer PATCH authenticated;
  no conflicting deactivation-specific restriction was found.
- No future booking-overlap detection, optimistic version checking, document
  uploads, invoice/payment
  processing, frontend, or production deployment/monitoring is included.
- API tests use real PostgreSQL through transactional session overrides;
  existing authentication API tests retain their established mocks.
- The review archive redacts the initial customer name from its copy of the
  PRD to avoid including private business information. The approved source
  document remains unchanged.
- The existing Starlette/httpx deprecation warning remains.

## Git status

All work remains uncommitted and unpushed. Tracked changes cover `.gitignore`,
`README.md`, router/model registration, and Fleet truck coordination; the new
model, schema, service, endpoint, migration, test, and report files listed
above are untracked pending review. Local review ZIPs are ignored.
Git emitted a Windows line-ending conversion warning for `.gitignore`.
