# VibeTech Fleet — Database Design

## 1. Database Overview

| Property | Value |
|---|---|
| Database | PostgreSQL |
| ORM | SQLAlchemy 2.x |
| Database Driver | Psycopg 3 |
| Migration Tool | Alembic |
| Architecture | Multi-tenant relational database |
| Primary Key Type | UUID |
| Monetary Data Type | NUMERIC |
| Timestamp Standard | UTC |
| Schema Version | 1.0 |
| Status | Approved design |

## 2. Design Principles

- Maintain relational data integrity.
- Isolate records by organization.
- Use UUID primary keys.
- Use decimal arithmetic for financial calculations.
- Prevent duplicate financial transactions.
- Preserve historical operational records.
- Enforce constraints at the database and application levels.
- Manage schema changes through Alembic migrations.
- Avoid storing derived financial values unnecessarily.

## 3. Entity Relationship Diagram

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ USERS : contains
    ORGANIZATIONS ||--o{ TRUCKS : owns
    ORGANIZATIONS ||--o{ CUSTOMERS : manages
    ORGANIZATIONS ||--o{ LOADS : manages
    ORGANIZATIONS ||--o{ INVOICES : issues
    ORGANIZATIONS ||--o{ PAYMENTS : receives
    ORGANIZATIONS ||--o{ EXPENSES : records

    CUSTOMERS ||--o{ LOADS : requests
    TRUCKS o|--o{ LOADS : transports
    LOADS ||--o{ INVOICES : generates
    INVOICES ||--o{ PAYMENTS : receives
    TRUCKS o|--o{ EXPENSES : incurs
    LOADS o|--o{ EXPENSES : incurs
    USERS ||--o{ PAYMENTS : records
    USERS ||--o{ EXPENSES : records
```

## 4. Database Tables

### 4.1 Organizations

Stores company information and establishes the tenant boundary.

| Column | Type | Constraint |
|---|---|---|
| id | UUID | Primary key |
| name | VARCHAR(200) | Required |
| legal_name | VARCHAR(255) | Nullable |
| email | VARCHAR(255) | Nullable |
| phone | VARCHAR(30) | Nullable |
| usdot_number | VARCHAR(20) | Nullable |
| mc_number | VARCHAR(20) | Nullable |
| address | TEXT | Nullable |
| timezone | VARCHAR(50) | Required |
| currency | CHAR(3) | Default USD |
| is_active | BOOLEAN | Default true |
| created_at | TIMESTAMPTZ | Required |
| updated_at | TIMESTAMPTZ | Required |

### 4.2 Users

Stores authentication information and organization membership.

| Column | Type | Constraint |
|---|---|---|
| id | UUID | Primary key |
| organization_id | UUID | Foreign key, required |
| first_name | VARCHAR(100) | Required |
| last_name | VARCHAR(100) | Required |
| email | VARCHAR(255) | Unique, required |
| password_hash | TEXT | Required |
| auth_version | INTEGER | Required, default 0; authentication-token version |
| role | VARCHAR(20) | Required |
| is_active | BOOLEAN | Default true |
| last_login_at | TIMESTAMPTZ | Nullable |
| created_at | TIMESTAMPTZ | Required |
| updated_at | TIMESTAMPTZ | Required |

Supported roles:

- admin
- employee

Email addresses must be normalized before storage.

Passwords must be hashed using Argon2id. Plaintext passwords must never be stored.

Migration `b721e9f4d830` adds `auth_version` with a safe default for existing
users. Password, role, activation and administrator-driven email changes
increment it transactionally. A JWT must contain the matching version; tokens
without the claim are rejected. Organization-row locking serializes user
administration and the active-administrator invariant.

The MVP supports one organization per user. Multi-organization membership may be introduced later.

### 4.3 Trucks

Stores vehicle specifications and individual operating profiles.

| Column | Type | Constraint |
|---|---|---|
| id | UUID | Primary key |
| organization_id | UUID | Foreign key, required |
| unit_number | VARCHAR(30) | Unique per organization |
| make | VARCHAR(100) | Required |
| model | VARCHAR(100) | Required |
| year | SMALLINT | Required |
| vin | VARCHAR(17) | Nullable |
| license_plate | VARCHAR(20) | Nullable |
| registration_state | VARCHAR(10) | Nullable |
| equipment_type | VARCHAR(40) | Required |
| ownership_type | VARCHAR(20) | Nullable |
| fuel_type | VARCHAR(20) | Default diesel |
| gvwr_lbs | INTEGER | Nullable |
| payload_capacity_lbs | INTEGER | Nullable |
| odometer_miles | BIGINT | Nullable |
| status | VARCHAR(30) | Required |
| average_mpg | NUMERIC(6,2) | Positive, nullable |
| fixed_cost_per_day | NUMERIC(12,2) | Nonnegative |
| maintenance_cost_per_mile | NUMERIC(8,4) | Nonnegative |
| driver_pay_type | VARCHAR(20) | Nullable |
| driver_pay_rate | NUMERIC(12,4) | Nonnegative, nullable |
| has_liftgate | BOOLEAN | Default false |
| has_reefer | BOOLEAN | Default false |
| notes | TEXT | Nullable |
| created_at | TIMESTAMPTZ | Required |
| updated_at | TIMESTAMPTZ | Required |

Equipment types:

- straight_truck
- tractor
- cargo_van
- other

Truck statuses:

- available
- dispatched
- maintenance
- inactive

Driver compensation types:

- per_mile
- per_day
- per_load
- percentage
- manual

### 4.4 Customers

Stores brokers, direct shippers, and other business customers.

| Column | Type | Constraint |
|---|---|---|
| id | UUID | Primary key |
| organization_id | UUID | Foreign key, required |
| company_name | VARCHAR(200) | Required |
| customer_type | VARCHAR(30) | Required |
| mc_number | VARCHAR(20) | Nullable |
| usdot_number | VARCHAR(20) | Nullable |
| contact_name | VARCHAR(150) | Nullable |
| email | VARCHAR(255) | Nullable |
| phone | VARCHAR(30) | Nullable |
| billing_address | TEXT | Nullable |
| payment_terms_days | INTEGER | Default 30 |
| notes | TEXT | Nullable |
| is_active | BOOLEAN | Default true |
| created_at | TIMESTAMPTZ | Required |
| updated_at | TIMESTAMPTZ | Required |

Customer types:

- broker
- direct_shipper
- other

Payment terms must be nonnegative.

### 4.5 Loads

Stores freight shipment information.

| Column | Type | Constraint |
|---|---|---|
| id | UUID | Primary key |
| organization_id | UUID | Foreign key, required |
| truck_id | UUID | Foreign key, nullable |
| customer_id | UUID | Foreign key, required |
| load_number | VARCHAR(50) | Unique per organization |
| broker_load_number | VARCHAR(100) | Nullable |
| driver_name | VARCHAR(150) | Nullable |
| status | VARCHAR(20) | Required |
| pickup_address | TEXT | Required |
| delivery_address | TEXT | Required |
| pickup_at | TIMESTAMPTZ | Nullable |
| delivery_at | TIMESTAMPTZ | Nullable |
| actual_delivery_at | TIMESTAMPTZ | Nullable |
| commodity | VARCHAR(150) | Nullable |
| weight_lbs | NUMERIC(12,2) | Nullable |
| temperature_min_f | NUMERIC(6,2) | Nullable |
| temperature_max_f | NUMERIC(6,2) | Nullable |
| freight_rate | NUMERIC(14,2) | Nonnegative, required |
| additional_charges | NUMERIC(14,2) | Default 0 |
| loaded_miles | NUMERIC(10,2) | Nullable |
| deadhead_miles | NUMERIC(10,2) | Nullable |
| repositioning_miles | NUMERIC(10,2) | Nullable |
| rc_reference | TEXT | Nullable |
| rc_received | BOOLEAN | Default false |
| bol_received | BOOLEAN | Default false |
| pod_received | BOOLEAN | Default false |
| notes | TEXT | Nullable |
| created_at | TIMESTAMPTZ | Required |
| updated_at | TIMESTAMPTZ | Required |

Supported statuses:

- booked
- in_transit
- delivered
- cancelled

Valid transitions:

- booked to in_transit
- booked to cancelled
- in_transit to delivered
- in_transit to cancelled

Delivered loads must have an assigned truck and an actual delivery timestamp.

Mileage and weight cannot be negative. Minimum temperature cannot exceed maximum temperature.

Historical truck attribution must be preserved.

### 4.6 Invoices

Stores invoices associated with completed freight loads.

| Column | Type | Constraint |
|---|---|---|
| id | UUID | Primary key |
| organization_id | UUID | Foreign key, required |
| load_id | UUID | Foreign key, required |
| invoice_number | VARCHAR(50) | Unique per organization |
| issue_date | DATE | Required |
| due_date | DATE | Required |
| amount | NUMERIC(14,2) | Positive, required |
| currency | CHAR(3) | Default USD |
| is_disputed | BOOLEAN | Default false |
| is_void | BOOLEAN | Default false |
| notes | TEXT | Nullable |
| billing_snapshot | JSONB | Nullable; captured party and shipment details |
| created_at | TIMESTAMPTZ | Required |
| updated_at | TIMESTAMPTZ | Required |

Business rules:

- Customer information is obtained through the associated load.
- `billing_snapshot` preserves organization identity, customer billing details,
  and shipment details for customer-facing invoice documents. It contains no
  authentication data, operating costs, or payment transactions.
- New invoices snapshot those details at creation. Migration
  `9c4d2e8a731b` backfills existing invoices from currently available related
  records and marks them `migration_current_records`; those reconstructed
  values are not proof of what appeared on the original invoice.
- The snapshot is immutable after creation. Permitted current invoice fields
  and derived payment balances remain authoritative; invoice edits are not
  retained as a revision history.
- Due date cannot precede issue date.
- A load may have multiple invoices.
- Duplicate billing must be prevented.
- An invoice with applied payments cannot be voided without an appropriate correction process.
- Invoice amount cannot be reduced below the amount already collected.
- Voided invoices are excluded from active receivable calculations.

Derived values:

Total Paid = Sum of Applied Payments

Outstanding Balance = Invoice Amount - Total Paid

Payment status:

- unpaid: no payments recorded
- partially_paid: payments greater than zero but less than invoice amount
- paid: outstanding balance equals zero

Overdue status:

An active invoice is overdue when its due date precedes the organization's current local date and its outstanding balance is positive.

Payment status and overdue status are calculated rather than stored.

The authenticated `GET /api/v1/invoices/{id}/pdf` endpoint renders an in-memory
PDF using the invoice's actual amount and current derived payment balance.
Partial invoices do not inherit the full load revenue. Inline preview is the
default; `disposition=attachment` requests a download. The response is
private/no-store and remains organization-scoped.

### 4.7 Payments

Stores individual payment transactions.

| Column | Type | Constraint |
|---|---|---|
| id | UUID | Primary key |
| organization_id | UUID | Foreign key, required |
| invoice_id | UUID | Foreign key, required |
| recorded_by | UUID | User foreign key, required |
| amount | NUMERIC(14,2) | Positive, required |
| payment_date | DATE | Required |
| payment_method | VARCHAR(30) | Required |
| transaction_reference | VARCHAR(150) | Nullable |
| idempotency_key | UUID | Unique per organization |
| notes | TEXT | Nullable |
| created_at | TIMESTAMPTZ | Required |
| updated_at | TIMESTAMPTZ | Required |

Payment methods:

- ach
- wire
- check
- factoring
- cash
- other

Business rules:

- Only administrators may record payments.
- Payment amounts must be positive.
- Payments cannot exceed the outstanding invoice balance.
- Payments cannot be applied to voided invoices.
- Duplicate submissions must be prevented using idempotency keys.
- Reusing an idempotency key with a different transaction payload must be rejected.
- Payment creation must occur within a database transaction.
- Invoice rows must be locked during payment creation and conflicting invoice updates.

### 4.8 Expenses

Stores operating expenses and other business cash outflows.

| Column | Type | Constraint |
|---|---|---|
| id | UUID | Primary key |
| organization_id | UUID | Foreign key, required |
| truck_id | UUID | Foreign key, nullable |
| load_id | UUID | Foreign key, nullable |
| recorded_by | UUID | User foreign key, required |
| category | VARCHAR(40) | Required |
| financial_classification | VARCHAR(30) | Required |
| amount | NUMERIC(14,2) | Positive, required |
| expense_date | DATE | Required |
| vendor | VARCHAR(200) | Nullable |
| description | TEXT | Nullable |
| payment_method | VARCHAR(30) | Nullable |
| reference_number | VARCHAR(150) | Nullable |
| created_at | TIMESTAMPTZ | Required |
| updated_at | TIMESTAMPTZ | Required |

Expense categories:

- diesel
- reefer_fuel
- def
- driver_compensation
- insurance
- equipment_financing
- maintenance
- repairs
- tires
- tolls
- parking
- factoring
- load_board
- registration
- office
- other

Financial classifications:

- operating
- financing_principal
- financing_interest
- capital_expenditure
- other_cash_outflow

Expense attribution:

| Truck ID | Load ID | Attribution |
|---|---|---|
| Present | Null | Truck-specific expense |
| Null | Present | Load-specific expense |
| Present | Present | Truck and load expense |
| Null | Null | Company-wide expense |

When both truck and load are specified, the truck must match the assigned truck on the load.

When only a load is specified, truck-level reporting may derive the truck from the load's preserved assignment.

An expense must be counted only once in aggregate reports.

## 5. Multi-Tenant Data Isolation

Every business table contains an organization_id.

The authenticated user's organization determines which records can be accessed.

The organization identifier must not be trusted from client-provided request bodies.

Each tenant-owned table must have a unique constraint on:

(organization_id, id)

Tenant-owned relationships must use composite foreign keys.

Example:

A load references a customer using:

(organization_id, customer_id)

This prevents a load belonging to one organization from referencing a customer belonging to another organization.

Application queries must also enforce organization-level filtering.

Database constraints alone do not replace application authorization.

## 6. Unique Constraints

| Table | Unique Columns |
|---|---|
| users | email |
| trucks | organization_id, unit_number |
| loads | organization_id, load_number |
| invoices | organization_id, invoice_number |
| payments | organization_id, idempotency_key |

All tenant-owned tables additionally enforce uniqueness on organization_id and id.

## 7. Database Indexes

| Table | Indexed Columns |
|---|---|
| trucks | organization_id, status |
| customers | organization_id, company_name |
| loads | organization_id, status |
| loads | organization_id, truck_id |
| loads | organization_id, actual_delivery_at |
| invoices | organization_id, due_date |
| invoices | organization_id, load_id |
| payments | organization_id, invoice_id |
| payments | organization_id, payment_date |
| expenses | organization_id, expense_date |
| expenses | organization_id, truck_id, expense_date |
| expenses | organization_id, load_id |

Existing primary key and unique constraint indexes should not be unnecessarily duplicated.

Additional indexes must be evaluated using actual query performance.

## 8. Financial Data Integrity

All monetary values use PostgreSQL NUMERIC and Python Decimal.

Floating-point arithmetic must not be used for authoritative financial calculations.

Financial API responses should represent decimal monetary values as strings to preserve precision.

The application must distinguish:

- Earned revenue.
- Invoiced revenue.
- Cash collected.
- Operating expenses.
- Financing principal.
- Other cash outflows.

The MVP is an operational financial management tool rather than a complete accounting system.

## 9. Record Lifecycle

Organizations, users, trucks, and customers should be deactivated rather than permanently deleted when historical records exist.

Loads should be cancelled when appropriate.

Invoices should be voided subject to payment restrictions.

Financial transactions require controlled corrections rather than unrestricted deletion.

Foreign key constraints must prevent accidental deletion of referenced historical records.

A comprehensive audit log and financial reversal system are future enhancements.

## 10. Derived Data

The following values are calculated from existing records:

- Invoice outstanding balance.
- Invoice payment status.
- Overdue status.
- Truck revenue.
- Truck operating expenses.
- Truck operating contribution.
- Revenue per mile.
- Operating cost per mile.
- Accounts receivable.
- Freight rate estimates.
- Dashboard statistics.

Separate dashboard and freight calculator tables are not required for the MVP.

Saved freight quotes may be introduced in a future release.

## 11. Migration Strategy

Alembic manages database schema changes.

Migration requirements:

- Version-controlled migration files.
- Reproducible schema creation.
- Explicit upgrade procedures.
- Tested migrations.
- Backup before destructive production migrations.

Production schema changes must not rely on automatic SQLAlchemy create_all execution.

## 12. Database Testing

Integration tests must use PostgreSQL to verify:

- Foreign key constraints.
- Unique constraints.
- Tenant isolation.
- Cross-organization relationship rejection.
- Financial precision.
- Duplicate payment prevention.
- Concurrent payment protection.
- Transaction rollback.
- Invoice balance calculations.
- Expense aggregation.
- Database migrations.

## 13. Security and Privacy

- Database credentials must be stored in environment variables.
- PostgreSQL must not be publicly exposed.
- Password hashes must never appear in API responses.
- Public demonstrations must use fictional data.
- Database backups must be excluded from Git.
- Production database access must follow least-privilege principles.

## 14. Future Database Extensions

Potential future tables:

- drivers
- maintenance_records
- documents
- saved_rate_quotes
- notifications
- audit_logs
- organization_memberships
- subscriptions
- compliance_records
- fuel_transactions

These tables are outside the initial MVP.

## 15. Approval

Database architecture approved for VibeTech Fleet version 0.1.0.

Author: Sunil Nath
![alt text](diagrams/image.png)
