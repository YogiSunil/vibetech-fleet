# Settings and User Management implementation report

## Baseline and scope

- Baseline commit: `a9934b9` (Rate Calculator).
- Added organization settings, personal profiles and passwords, and
  administrator-controlled team management. No public registration, email
  recovery, invitations, user deletion, or unrelated features were added.

## Functionality and API

- `GET /api/v1/organization` is available to organization members;
  `PATCH /api/v1/organization` requires an administrator. Name, legal name,
  email, phone, address, USDOT/MC numbers and IANA timezone are editable.
  Currency is read-only. Timezone changes affect business-date reporting and
  presentation; existing UTC load-list filters remain unchanged.
- Administrators use `GET/POST /api/v1/users`, `GET/PATCH
  /api/v1/users/{id}`, and `POST /api/v1/users/{id}/reset-password`. Search,
  role/status filters and pagination are supported. Cross-tenant IDs return
  404; response schemas exclude password hashes and authentication versions.
- All users have `GET/PATCH /api/v1/account` and `POST
  /api/v1/account/change-password`. Personal updates allow names only.
- Administrators cannot demote or deactivate themselves. User mutations lock
  the organization first, revalidate the acting administrator under lock, and
  serialize the active-administrator check. Security-sensitive changes ask for
  confirmation in the interface.
- `/settings` provides company, profile, password and browser-local appearance
  controls. `/settings/users` is administrator-only. Team edits submit changed
  fields, reducing accidental overwrites of unrelated security settings.

## Passwords and sessions

Passwords are 12–128 characters and stored using Argon2id. Administrators
manually provision users and communicate initial passwords through a secure
channel; no password email is sent. Reset requires the administrator's current
password. Password verification attempts are rate limited per process.

User password, role, activation and administrator-driven email changes
increment the authentication version transactionally. Protected requests check
the current database version and active state. A password change clears the
browser cookie and requires sign-in; old tokens are rejected. Tokens issued
before this migration have no version claim and are rejected, so all existing
sessions must sign in again. Logout alone clears the cookie; a copied JWT remains
valid until expiry or a version-changing security event. Refresh on window
focus and periodically removes revoked sessions from the UI; server-side
authorization applies to every protected request. Existing HTTP-only cookie,
CSRF and cross-tab synchronization protections remain.

## Database and preservation

Revision `b721e9f4d830` follows `f5e8a1b29c04` and adds a non-null
`users.auth_version` with default zero. No existing password is changed. A
populated fictional user was preserved through isolated upgrade, downgrade and
re-upgrade; Alembic check reported no model drift.

The development PostgreSQL volume was retained. The migration was applied and
no application operation intentionally changed existing business records or
credentials. A pre-migration record fingerprint was computed, but a PowerShell
Docker stderr interruption occurred after the migration ran and before the
fingerprint could be retained for comparison. Thus a before/after fingerprint
comparison cannot be claimed. The updated containers were subsequently started
successfully. Automated browser tests used a separate disposable database and
fictional users, not development accounts.

## Verification

- Backend: **346 passed**, including isolated PostgreSQL authorization,
  password and concurrent-administrator tests. One upstream Starlette
  deprecation warning.
- Frontend: typecheck and lint passed; **108 tests passed**; production build
  passed. Lint reports two Fast Refresh warnings; build reports a chunk-size
  warning. One earlier full test run timed out waiting for a dashboard element
  while images were building concurrently; the subsequent complete run passed.
- Isolated real-browser suite: **10 passed** across dashboard, rate calculator,
  customer/fleet, loads, invoices, expenses and settings workflows. The settings
  flow exercises password changes, stale-token rejection, deactivation and
  reactivation. Nine fictional-data screenshots were captured.
- Docker Compose configuration validation and both image builds passed.
  Database, backend and frontend containers are healthy; backend `/ready` and
  frontend `/frontend-health` returned HTTP 200.
- Development Alembic current: `b721e9f4d830 (head)`; `alembic check`:
  no new upgrade operations.

## Files changed

- Backend: `backend/app/api/dependencies.py`, `backend/app/api/v1/router.py`,
  `backend/app/api/v1/endpoints/settings.py`, `backend/app/core/rate_limit.py`,
  `backend/app/core/security.py`, `backend/app/models/user.py`,
  `backend/app/schemas/settings.py`, `backend/app/services/auth_service.py`,
  `backend/app/services/settings_service.py`, `backend/app/scripts/seed_demo.py`,
  `backend/requirements.txt`, and
  `backend/alembic/versions/b721e9f4d830_add_user_auth_version.py`.
- Tests: `backend/tests/integration/test_auth_api.py`,
  `backend/tests/integration/test_settings_api.py`,
  `backend/tests/unit/test_seed_security.py`, `frontend/e2e/dashboard.spec.ts`,
  `frontend/e2e/settings.spec.ts`, `frontend/src/test/app.test.tsx`,
  `frontend/src/test/auth-races.test.tsx`, and
  `frontend/src/test/settings.test.tsx`.
- Frontend: `frontend/src/App.tsx`, `frontend/src/components/layout/Shell.tsx`,
  `frontend/src/features/auth/auth.tsx`, and
  `frontend/src/features/settings/`.
- Documentation/configuration: `README.md`, `docs/ARCHITECTURE.md`,
  `docs/DATABASE_DESIGN.md`, this report, and `.gitignore`.

## Limitations and decisions

- Rate limiters are in-memory and process-local; multi-instance deployments
  require a shared limiter. Logout is not global JWT revocation.
- Team edits do not provide optimistic concurrency control; submitting changed
  fields reduces but does not eliminate conflicts over the same field.
- Phone validation permits digits and common formatting, including extensions;
  it does not verify that a telephone number exists.
- The browser uses periodic/focus session refresh rather than server push;
  API requests still enforce revocation immediately.
- Production deployment, email verification, full audit logging and distributed
  session infrastructure are outside this batch.
