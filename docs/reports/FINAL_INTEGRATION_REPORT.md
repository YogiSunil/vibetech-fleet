# Final integration and reliability report

## Status

Baseline commit: `c16517f`. Changes are uncommitted. The isolated integration
workflow and authorized localhost migration/deployment are complete. The
latest backend and frontend are running at `http://localhost:3000`; database
revision is `c84a1f7e28d6`. Successful administrator authentication and
authenticated API access could not be verified: the available localhost
browser remains at the sign-in page, and no administrator password was
provided or requested. No credentials were reset or altered.

## Reliability and migration

- Expense creation supports an optional tenant-scoped UUID idempotency key.
  Migration `c84a1f7e28d6` adds nullable key/hash columns, a paired-null check,
  and tenant-scoped uniqueness. Existing records and keyless clients remain
  compatible; keyless clients cannot rely on idempotency. Identical retries
  return the current expense, including after an edit; conflicting payloads
  or actors receive a conflict. The hash includes the actor and validated
  input. Database conflicts roll back and concurrent retries are tested.
- Payment and expense forms coordinate cooperating tabs with Web Locks when
  available. They retain only a pending marker in local storage and keep the
  request in memory. An uncertain request can reuse its original key while
  that request remains in memory. After reload or identity change, explicit
  reconciliation against application and external records is required.
  Clearing browser storage bypasses the warning. Local storage is not an
  atomic substitute when Web Locks are unavailable; independent devices and
  independently generated keys can still create duplicate business events.
- A committed payment, invoice, or expense followed by a failed financial
  query refresh is distinguished from a failed mutation. Other management
  screens retain their existing query error states and do not all present
  the same explicit post-save refresh warning.
- Password and role changes, revocation, tenant isolation, last-administrator
  protection, CSRF, and employee permissions remain covered by existing
  regression tests. Logout clears the cookie but does not revoke a copied
  token. Rate limits remain process-local and are not distributed.

## Database preservation and backup

A fresh protected custom-format backup was taken during the authorized
maintenance window after stopping the API and frontend containers. Its ACL
grants full control only to the current Windows user, SYSTEM, and local
Administrators. The dump restored into a separate network-isolated,
disposable PostgreSQL container. All nine public-table counts and
deterministic row fingerprints matched the live snapshot after restore, and
all foreign keys were validated. Its captured Alembic revision was
`b721e9f4d830`. The dump and fingerprint file are stored outside the
repository and excluded from the review archive.

The private checkpoint records counts: `alembic_version` 1, `organizations`
1, `users` 1, `trucks` 1, `customers` 1, `loads` 1, `invoices` 1, `payments`
0, and `expenses` 0. The associated deterministic fingerprints are retained
in the protected checkpoint, not reproduced in this report.

An earlier pre-maintenance backup comparison found subsequent additions in
trucks, loads and invoices. Those records were preserved and included in the
fresh maintenance backup. No business records were modified, overwritten,
or seeded into the live organization.

Before live deployment, a downgrade and re-upgrade in disposable PostgreSQL
preserved a fictional existing user and a pre-existing expense, including its
amount, date, and attribution; its new idempotency fields were null. The
migration was then applied to the live development database after the fresh
backup and data comparison. Live and isolated `alembic check` both found no
new upgrade operations.

## Fictional demonstration

`backend/app/scripts/seed_showcase.py` is an explicit development-only command,
not a startup hook. It prompts for separate passwords and creates a dedicated
fictional organization with four trucks, six customers, sixteen loads,
invoices, payments, expenses, and administrator and employee accounts. It
does not overwrite existing records; existing showcase data makes a repeat a
no-op, and conflicting account emails abort. Isolation and repeatability are
covered by tests. See [README](../../README.md) for invocation. The showcase
was not seeded into the live database.

## Isolated end-to-end reconciliation

The actual website, backend, and disposable PostgreSQL were used without API
mocks. The workflow configured a fictional company and employee, created a
truck and customer, calculated a rate and evaluated an offer, dispatched and
delivered a load, invoiced it, made partial and final payments, recorded
expenses, refreshed, and checked employee restrictions. Truck status changed
to dispatched and returned to available. A separately seeded fictional
delivered load contributed $500 in baseline earned revenue.

| Metric | Expected and observed |
|---|---:|
| Earned revenue | $1,600 |
| Invoiced revenue | $1,000 |
| Collected payments | $1,000 |
| Outstanding and overdue receivables | $0 each |
| Operating expenses | $190 |
| Financing principal / capital expenditure | $100 / $200 |
| Total cash outflows | $490 |
| Recorded operating surplus | $1,410 |
| Workflow truck revenue / operating expenses | $1,100 / $160 |
| Unallocated operating expenses | $30 |
| Workflow truck complete miles | 500 |
| Revenue / operating cost per mile | $2.20 / $0.32 |

The load-and-truck expense was counted once. Financing principal and capital
expenditure were excluded from operating expenses. Recorded operating surplus
is not formal accounting net profit.

The browser workflow checked page-level horizontal overflow on the main
screens at 390, 768 and 1440 pixels in light and dark themes. It does not
constitute an exhaustive accessibility or visual audit. Fourteen distinct
fictional screenshots are included in the review archive.

## Verification

- Backend: **351 passed**, isolated PostgreSQL, one Starlette deprecation
  warning. Real concurrency and idempotency tests are included.
- Frontend: TypeScript, lint, production build and **114 tests passed**.
  Lint retains two existing React Fast Refresh warnings in the auth and theme
  providers. One earlier full run timed out waiting for a lazy-loaded
  dashboard while browser tests ran concurrently; the isolated rerun passed.
- Browser: ten existing tests and one new complete-workflow test passed
  against disposable PostgreSQL. Initial new-workflow runs exposed a selector
  issue and a transient chart resize; the final run passed after correcting
  the selector and waiting for reflow. No existing tests were removed.
- Compose configuration and latest backend/frontend image builds passed.
  Their running image IDs were verified as
  `sha256:ca278becb48774498598c2f27df45993be12e5f3e03137e0361008b477f4937e`
  and
  `sha256:9ef65f69e2a1db6a268826dec8477d116108b921e46b36f08ba67775aa15987`
  respectively.
- During maintenance, the frontend and backend were stopped to block
  application writes. The fresh backup was taken, restored and compared
  before migration. Migration `c84a1f7e28d6` was applied with the latest
  backend image. Post-migration row counts and fingerprints across all nine
  tables matched the backup after excluding the two newly added nullable
  expense columns; all historical expenses retained null idempotency fields.
- The backend and frontend containers were recreated without recreating or
  deleting the PostgreSQL volume. PostgreSQL was then safely restarted while
  application writes were stopped. Post-restart fingerprints again matched,
  and the backend/frontend containers returned healthy.
- Final `docker compose ps` reports all three services healthy.
  `/health`, `/ready`, and `/frontend-health` each returned HTTP 200.
  `alembic current` reports `c84a1f7e28d6 (head)` and live `alembic check`
  reports no new upgrade operations.
- Existing user and business rows are preserved by full-row fingerprints,
  and their counts remain unchanged across PostgreSQL restart. Authenticated
  retrieval through the existing administrator account remains unverified;
  the available localhost browser is unauthenticated, as noted above.

Route-level lazy loading reduced the measured main production JavaScript
chunk from 600.93 KB to 471.51 KB; the separate dashboard chunk is 463.24 KB.
These are build sizes, not measured page-load or user-perceived performance.

## Production readiness and remaining work

Production configuration requires HTTPS cookies and exact HTTPS origins;
production API documentation is disabled. The backend image runs as a
non-root user, PostgreSQL has a persistent Compose volume, and health and
readiness endpoints exist. The local frontend listens on HTTP behind Nginx;
production still needs a reviewed TLS reverse proxy, forwarded-header trust,
secret management, encrypted scheduled backups, operational monitoring and
deployment validation. No public deployment, DNS, CI, or monitoring was
implemented. Independent security and accessibility reviews remain advisable.

Deployment is complete, but authenticated administrator login and business
record access through the user-facing API remain unverified. The shared
`localhost:3000` browser page still displays the sign-in screen after reload.
The user confirmed signing in, but no authenticated session was observable in
that localhost page. The signed-in page at a different localhost hostname and
port was not used as evidence for this service. A user with legitimate local
credentials should sign in at `http://localhost:3000` and verify their
expected records. Credentials were neither requested nor accessed.

## Changed files

- Backend: expense endpoint, model, schemas and service; additive Alembic
  revision; showcase seed; financial API/concurrency and showcase tests.
- Frontend: `App.tsx`, financial lock and API client, invoice/payment and
  expense forms/data/pages, focused financial tests, and the complete
  Playwright workflow.
- Documentation and packaging: README, deployment guide, backup/restore
  guide, this report and `.gitignore`. Review screenshots and sanitized
  execution logs are included in the archive, not database backups.
