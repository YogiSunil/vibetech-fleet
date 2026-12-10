# VibeTech Fleet — Deployment Guide

## 1. Deployment Status

Status: Pending implementation.

Proposed production URL: https://fleet.myvibetech.com

The application will use containerized infrastructure for reproducible development and deployment.
The first hosted GitHub Actions run (CI #1, commit `458714f`) failed during
backend Python setup. CI #2 passed the backend and frontend jobs but exposed a
PDF print-popup timeout in the final browser test. CI #3 failed at the same
flow because the popup URL remained blank. A matching Linux headless
reproduction downloaded the PDF instead. The revised test verifies the PDF
and this fallback; its hosted rerun is pending.
CI is not a production deployment.

## 2. Infrastructure

| Service | Technology |
|---|---|
| Frontend | React and Nginx |
| Backend | FastAPI and Uvicorn |
| Database | PostgreSQL |
| Containerization | Docker |
| Local orchestration | Docker Compose |
| DNS | Cloudflare |
| CI | GitHub Actions |
| Monitoring | Uptime Kuma or equivalent |

### Continuous Integration

The workflow at `.github/workflows/ci.yml` runs for pushes and pull requests to
`main`, or by manual dispatch. It uses read-only repository permissions and
immutable action commit SHAs. It does not require production secrets or deploy
images.

The backend job uses Python 3.12 and PostgreSQL 16, creates a disposable
non-superuser test role, checks Alembic migrations/schema, and runs the full
backend suite. The frontend job runs type-check, lint, tests, and build with
Node 24. The Docker/browser job builds both application images, starts an
isolated Compose project, verifies service health/readiness and the API proxy,
then executes the existing Playwright suites against fictional records. The
final integration browser flow gets its own fresh database. Each run removes
only the temporary Compose project and its volume.

Developers can run frontend checks from `frontend` with `npm ci`,
`npm run typecheck`, `npm run lint`, `npm test`, and `npm run build`. After
installing Playwright Chromium with `npx playwright install chromium`, run
`python scripts/ci_compose_smoke.py` from the repository root for isolated
Docker, migration, health, proxy, and browser validation. Backend test setup
and its strict disposable-database requirements are documented in the README
[Tests](../README.md#tests) section.

Linux headless Chromium may download an inline PDF instead of showing its
native viewer. The integration test checks that download and the PDF contents;
it does not establish that a headed browser rendered the document or that
physical printing succeeded. Those require separate manual verification.

## 3. Local Development

Prerequisites:

- Git
- Docker Desktop
- Docker Compose
- Node.js
- Python
- Visual Studio Code

Planned initialization commands:

```bash
git clone https://github.com/YogiSunil/vibetech-fleet.git
cd vibetech-fleet
```

Create a local .env file using .env.example as a template.

Configure secure environment values before starting the application.

Planned startup command:

```bash
docker compose up --build -d
```

Planned local application URL:

http://localhost:3000

These instructions must be verified after the Docker infrastructure is implemented.

## 4. Container Management

View running services:

```bash
docker compose ps
```

View application logs:

```bash
docker compose logs -f
```

Stop services:

```bash
docker compose down
```

Rebuild services:

```bash
docker compose up --build -d
```

Do not remove persistent database volumes unless intentional data deletion is required.

## 5. Database Management

PostgreSQL uses a persistent named Docker volume.

Alembic manages database schema migrations.

Planned migration command:

```bash
docker compose exec backend alembic upgrade head
```

See [BACKUP_RESTORE.md](BACKUP_RESTORE.md) for a local backup and isolated
restore procedure. Production backup scheduling, encrypted off-site storage,
retention, and recovery exercises must be configured separately.

## 6. Production Deployment

### Option A: CapRover

CapRover is the deployment platform specified by the academic project.

Planned deployment process:

1. Provision a compatible cloud server.
2. Install and configure CapRover.
3. Configure the PostgreSQL service.
4. Deploy the backend container.
5. Deploy the frontend container.
6. Configure internal service communication.
7. Configure production environment variables.
8. Run database migrations.
9. Connect the application domain.
10. Enable HTTPS.
11. Verify application functionality.
12. Configure external uptime monitoring.

### Option B: Alternative Hosting

Alternative hosting requires instructor approval.

Cloudflare Pages may host the frontend, but FastAPI and PostgreSQL require compatible hosting infrastructure.

The alternative deployment must preserve secure authentication, database persistence, API connectivity, and tenant isolation.

Final hosting selection is pending.

## 7. Domain Configuration

Proposed domain:

fleet.myvibetech.com

DNS configuration will be completed after the production server is selected.

Production traffic must use HTTPS.

The database must not be publicly exposed.

The checked-in Compose configuration is for local use: its ports are bound to
loopback and the frontend Nginx server listens on HTTP. Production requires a
properly configured TLS reverse proxy, exact HTTPS allowed origins, and a
review of trusted proxy and forwarded-header behavior. Do not expose the local
configuration directly as a production deployment.

## 8. Environment Variables

Production configuration must include:

- APP_NAME
- APP_ENV
- POSTGRES_DB
- POSTGRES_USER
- POSTGRES_PASSWORD
- DATABASE_URL
- JWT_SECRET_KEY
- JWT_ALGORITHM
- ACCESS_TOKEN_EXPIRE_MINUTES
- COOKIE_SECURE

Secrets must be configured through the hosting environment rather than committed to Git.

Production authentication cookies must use secure HTTPS configuration.

## 9. Continuous Integration

GitHub Actions will verify:

- Backend dependency installation.
- Automated backend tests.
- Frontend dependency installation.
- TypeScript validation.
- Frontend production build.
- Docker image builds.

Build status will be displayed in the README after the workflow is implemented.

## 10. Monitoring

Planned endpoints:

- /health — Application liveness.
- /ready — Database readiness.

External monitoring will use Uptime Kuma or an equivalent health check service.

Monitoring should verify public application availability without exposing sensitive information.

## 11. Production Security Checklist

- [ ] HTTPS enabled.
- [ ] Strong production credentials configured.
- [ ] Secure authentication cookies enabled.
- [ ] CSRF protection verified.
- [ ] Login rate limiting verified.
- [ ] Tenant isolation tested.
- [ ] Database access restricted.
- [ ] API documentation restricted.
- [ ] Database backup configured.
- [ ] Database recovery tested.
- [ ] Sensitive information excluded from logs.
- [ ] Public repository reviewed for secrets.

## 12. Deployment Verification

- [ ] Docker images build successfully.
- [ ] All required services start successfully.
- [ ] Database migrations complete.
- [ ] Database persistence verified.
- [ ] Frontend communicates with backend.
- [ ] Authentication works.
- [ ] Public domain resolves.
- [ ] HTTPS works.
- [ ] Health endpoints respond.
- [ ] External uptime monitoring works.
- [ ] README badges display actual status.

## 13. Deployment Notes

This document describes the planned deployment architecture.

Commands, hosting configuration, and recovery procedures must be updated after successful implementation and verification.