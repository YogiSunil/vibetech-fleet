# CI Correction Report

Date: 2026-12-09  
Repository: `YogiSunil/vibetech-fleet`  
Failed commit: `458714f8ebcd3453969bbc8b23ddb33915d29a6c`  
Workflow run: [CI #1](https://github.com/YogiSunil/vibetech-fleet/actions/runs/48449537918)

## Summary

The first hosted run failed in the backend job's **Set up Python** step, before
dependency installation, database-role setup, migrations, or backend tests.
GitHub CLI was authenticated and the backend job log was retrieved through
GitHub's Actions job-log API. The failure was caused by setup-python's pip cache
trying to execute a runner tool-cache path from inside the job container.

The backend job already uses `python:3.12-slim`. The correction removes the
unnecessary setup-python and pip-cache configuration from that container job,
then verifies its Python 3.12 interpreter and module-invoked pip before package
installation. The PostgreSQL 16 service, restricted test role, database guard,
and test commands remain unchanged. The follow-up hosted run passed backend and
frontend, but exposed a separate timeout in the final PDF-print browser test.
The first test correction then failed in CI #3 on the popup URL assertion.
The subsequent correction and its evidence are documented in
`CI_BROWSER_CORRECTION_REPORT.md`; a new hosted rerun is pending.

## Hosted failure evidence

The failed backend job was `Backend tests (Python 3.12 / PostgreSQL 16)`,
job `148821874084`. The GitHub job metadata identified step 4, **Set up
Python**, as the failed step. Dependency installation, role creation,
migration/schema verification, and the complete backend suite were skipped.
The frontend job passed, including 121 tests; the Docker/Playwright job was
skipped because it depends on the backend job.

Sanitized excerpt from the hosted job log:

```text
##[group]Run actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0
python-version: 3.12
cache: pip
cache-dependency-path: backend/requirements.txt
Successfully set up CPython (3.12.16)
[command]/__t/Python/3.12.16/x64/bin/pip cache dir
##[error]There was an error when attempting to execute the process '/__t/Python/3.12.16/x64/bin/pip'. This may indicate the process failed to start. Error: spawn /__t/Python/3.12.16/x64/bin/pip ENOENT
```

The excerpt contains no credentials or private application data.

## Follow-up hosted run and browser correction

The corrected Python workflow ran as [CI #2](https://github.com/YogiSunil/vibetech-fleet/actions/runs/48452292883)
on commit `cd5ab088cb1391e2289677bb0f730b35fc95ccb8`. The backend job passed,
including all **358 tests**; the frontend job passed, including all **121
tests**. Compose image builds, migrations, health checks, and the first seven
browser suites passed. The final integration test timed out after 180 seconds
at `printPage.waitForLoadState('domcontentloaded')` after opening the inline PDF
in a popup. The log reported `networkidle` but not `domcontentloaded`.

The popup is displaying a PDF, whose browser/plugin load lifecycle is not a
reliable `domcontentloaded` signal in headless CI. The test now waits for the
popup's navigation response and asserts its expected URL, HTTP 200 status, and
`application/pdf` content type instead. It retains the existing separate
assertion that the PDF endpoint returns a `%PDF-` body signature. No
application behavior was changed.

Sanitized hosted failure excerpt:

```text
Test timeout of 180000ms exceeded.
Error: page.waitForLoadState: Test timeout of 180000ms exceeded.
"networkidle" event fired
> 155 |   await printPage.waitForLoadState('domcontentloaded')
```

That revision passed locally in **51.9 seconds** using installed Windows
Chrome, but CI #3 failed at the popup URL assertion. A matching Linux headless
reproduction handled the inline PDF as a download instead. See
`CI_BROWSER_CORRECTION_REPORT.md` for the subsequent correction.

## Root cause

The backend job runs inside the `python:3.12-slim` container, so it does not
need setup-python to install/select another interpreter. With `cache: pip`,
setup-python attempted to determine the pip cache directory by spawning
`/__t/Python/3.12.16/x64/bin/pip`. That runner tool-cache executable was not
available at that path in the container, producing `ENOENT` during the setup
step. The workflow therefore failed before its existing `python -m pip`
dependency installation could run.

The fix uses the Python interpreter and pip already provided by the job
container. Calling pip as `python -m pip` also binds the installer to the
verified interpreter rather than relying on a standalone executable path.

## Changes made

- `.github/workflows/ci.yml`
  - Removed setup-python and pip caching from the backend container job.
  - Added an explicit Python 3.12 version assertion and `python -m pip
    --version` check before dependency installation.
  - Kept `python -m pip install`, the PostgreSQL 16 service, the guarded
    non-superuser test role, Alembic checks, and the complete pytest command.
  - Kept SHA-pinned actions, read-only workflow/job permissions, and the
    frontend and Docker/Playwright jobs unchanged.
  - setup-python remains pinned in the Docker/browser host job, where the
    workflow uses host Python to run its Compose smoke script.
- `frontend/e2e/final-integration.spec.ts` now verifies the PDF print popup by
  its navigation response and URL rather than waiting on the PDF viewer's
  `domcontentloaded` event.
- `docs/DEPLOYMENT.md` and `requirements.md` now record the failed first hosted
  run, the follow-up browser failure, and the pending hosted rerun.
- `docs/reports/CI_IMPLEMENTATION_REPORT.md` now describes the current Python
  setup and latest hosted results.
- This report records the hosted error and verification evidence.

No application code, backend tests, database safety code, or migrations were
modified. The final-integration Playwright test was updated.

## Verification results

- **Workflow YAML and safeguards:** parsed with PyYAML and structurally
  checked. The backend container remains `python:3.12-slim`; the Python
  preflight is before installation; PostgreSQL 16 and the restricted-role
  guard remain present. All six `uses:` references remain pinned to full
  40-character commit SHAs. `git diff --check` passed.
- **Python container:** `python` reported 3.12.16 and `python -m pip --version`
  reported pip 25.0.1.
- **Backend, isolated PostgreSQL 16:** used a uniquely named temporary Docker
  network and disposable PostgreSQL container, with no host database port.
  Created `fleet_test` with `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, and
  `NOREPLICATION`; the repository's strict `APP_ENV=testing` and
  `TEST_DATABASE_URL` guard remained active. Alembic upgrade/current/check
  passed at head `9c4d2e8a731b`, with no new upgrade operations. The full
  backend suite passed: **358 passed**, with one existing Starlette/httpx
  deprecation warning.
- **Hosted CI #2 Docker/browser run:** image builds, migrations/schema checks,
  service health, backend readiness, frontend health/API proxy, and invoice-PDF
  import passed. Ten browser tests passed; the final-integration print popup
  timed out at the PDF load-state wait. The first revised test passed locally,
  but failed the popup URL check in CI #3. See the browser correction report
  for the newer revision and its regression results.
- **Earlier full local browser run:** all **11 tests across 8 specs** passed
  before the latest hosted run exposed the browser-specific load-state
  difference. No claim is made that the full local suite has been rerun after
  the final-integration assertion change.
- **Development environment:** the existing development database was not used
  for tests or modified. Its database, backend, and frontend services remained
  healthy; `/health`, `/ready`, and `/frontend-health` returned HTTP 200.
- **Hosted frontend result:** all three hosted runs passed their frontend job;
  CI #3 reported all **121 frontend tests** passing. No frontend application
  code changed; the final-integration Playwright spec was updated.

`actionlint` is not installed in the local environment; YAML parsing and
structural checks were used instead.

## Remaining limitations

The Python workflow correction has passed on GitHub. CI #3 still failed at the
final PDF-print test. The newer browser correction has not yet been run on
GitHub; hosted confirmation remains pending.
