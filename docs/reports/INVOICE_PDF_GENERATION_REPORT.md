# Invoice PDF Preview, Download, and Print Report

## Status and scope

Batch 18E.1 deployed authenticated invoice PDF generation, preview, download,
and printing to the local application while preserving invoice amounts and
historical billing details. Changes remain uncommitted; no commits or pushes
were made.

## Implementation

- New invoices retain a billing snapshot of company, customer, and shipment
  identity, including the organization's timezone, so later edits to related
  records do not rewrite issued invoice details. Shipment timestamps are
  displayed in the saved timezone. Invoice issue and due dates remain calendar
  dates.
- Additive Alembic revision `9c4d2e8a731b` adds the nullable snapshot and
  backfills existing invoices from current related records. Those legacy
  snapshots are marked `migration_current_records`; they are not represented
  as historically authentic issued documents. The migration was applied to
  development after a protected backup and isolated restoration check.
- The tenant-scoped invoice PDF endpoint authenticates through the existing
  API session and supports inline and attachment dispositions. PDF text is
  escaped, bundled Vera fonts are used, and snapshot text is bounded.
- The frontend checks access through the authenticated API before preview
  and print, then uses the same-origin inline PDF route for Chrome's native
  viewer. Downloads use a Blob URL. This avoids the failed Chrome rendering
  observed when an authenticated Blob URL was embedded in an iframe.
- Showcase seeding and its regression test cover snapshot behavior. No
  fictional data was seeded into the live organization.

## Protected backup and migration

- Application writes were blocked by stopping only the backend and frontend
  containers; PostgreSQL remained running and healthy.
- A fresh custom-format PostgreSQL backup was written to a protected location
  outside the repository. Its ACL was restricted to the current Windows user,
  SYSTEM, and local Administrators. The backup and manifests are not included
  in the review archive.
- Table counts and deterministic row fingerprints matched between development
  and an isolated PostgreSQL restoration before migration. Foreign keys were
  validated.
- Revision `9c4d2e8a731b` was applied to the restored copy first. Backfill
  produced a snapshot for every existing invoice; migration and
  `alembic check` succeeded. The restored copy matched the backup for all
  existing values outside the intentional invoice snapshot column.
- After the restored-copy check, the development database was rechecked
  against the protected backup, migrated to `9c4d2e8a731b`, and verified
  again. All original table counts and fingerprints matched after excluding
  only `invoices.billing_snapshot`. No other business data was changed.
- The running backend reports `9c4d2e8a731b (head)`, and `alembic check`
  reports no new upgrade operations.

## Files changed

- Backend: `backend/app/api/v1/endpoints/invoices.py`,
  `backend/app/models/invoice.py`, `backend/app/scripts/seed_showcase.py`,
  `backend/app/services/invoice_service.py`,
  `backend/app/services/invoice_pdf_service.py`,
  `backend/app/schemas/invoice_pdf.py`, `backend/requirements.txt`, and
  `backend/alembic/versions/9c4d2e8a731b_invoice_billing_snapshots.py`.
- Tests: `backend/tests/integration/test_invoice_pdf.py`,
  `backend/tests/integration/test_showcase_seed.py`,
  `frontend/src/test/invoices.test.tsx`, and
  `frontend/e2e/final-integration.spec.ts`.
- Frontend and documentation: `frontend/src/features/invoices/Invoices.tsx`,
  `frontend/src/features/invoices/data.ts`, `README.md`,
  `docs/ARCHITECTURE.md`, `docs/DATABASE_DESIGN.md`, and `.gitignore`.

## Verification results

- Backend integration suite on isolated PostgreSQL: **357 passed**, with one
  existing Starlette/httpx deprecation warning. The added organization
  timezone regression brings the final result to **358 passed**.
- Frontend typecheck: passed.
- Frontend lint: passed with two existing React Fast Refresh warnings in
  `auth.tsx` and `theme.tsx`.
- Frontend test suite: **121 passed** across 11 files.
- Frontend production build: passed.
- Standalone TypeScript runtime-validation plan: **5 passed, 0 failed**,
  including typecheck, lint, all 121 tests, production build, and the Vite
  `/login` HTTP probe.
- Full isolated browser regression matrix: **10 passed** across calculator,
  dashboard/authentication, customer/fleet, loads, invoices/payments,
  expenses, and settings/team management.
- Final isolated invoice workflow after the latest image build: **1 passed**.
  It verified invoice PDF preview, popup/print rendering, download, partial
  invoice amounts, payment-balance updates, employee access, and persistence
  using fictional records. Backend regression tests verify historical billing
  snapshot stability after related company/customer/shipment records change.
- PDF date regression: UTC shipment timestamps at a timezone boundary display
  on the correct organization-local date. Changing the organization timezone
  after invoice creation does not change the PDF's saved billing timezone.
- Six fictional PDF samples (unpaid, partially paid, paid, partial billing,
  void, and long content) had their amounts and statuses checked. Standard
  examples rendered as one page; the long-content example rendered as eight.
  Final screenshots show inline preview, employee preview, and print view.
- The disposable PostgreSQL migration tests verified legacy snapshot
  backfill, downgrade/re-upgrade, and `alembic check` with no new operations.
  The fresh protected backup was also restored and migrated in an isolated
  network before applying the migration to development.
- The latest backend and frontend Docker images built successfully. Reported
  image IDs: backend
  `sha256:cca88f5f29f5e0800be22aa85b896b70ef8e89a9a899c224743b32307d297801`;
  frontend
  `sha256:8ee5964e45d21f351250ea3d14ec4c21202c32ce216fe23c637f0ce546fb93b7`.
- Backend and frontend containers were recreated from those images. PostgreSQL
  was not recreated and no database volume was deleted. All three services
  report healthy; `/frontend-health`, backend `/health`, and backend `/ready`
  returned HTTP 200.

## Live deployment and data preservation

The current application is running at `http://localhost:3000` with the new
backend and frontend images. Live development login was not attempted because
administrator credentials were unavailable; the user can perform any required
manual login check. Isolated browser verification used separate disposable
PostgreSQL and fictional accounts. The archive contains no credentials,
private invoice contents, or database backup.

## Remaining limitations

- Legacy invoice snapshots can only reflect current related records because
  the old records did not preserve the original billing identities.
- PDF creation is synchronous and in-memory; unusually large snapshot text
  is bounded, but high-volume document generation has not been load-tested.
- Logo uploads, email delivery, and supporting-document uploads remain out of
  scope.
