# VibeTech Fleet — Deployment Guide

## 1. Deployment Status

Status: Deployed on Azure Ubuntu using CapRover 1.16.2 and Docker Swarm.

- Production URL: https://fleet.myvibetech.com
- CapRover dashboard: https://captain.apps.myvibetech.com

On December 10, 2026, `/frontend-health`, `/health`, and `/ready` returned
successful production responses. The operator reports that Alembic is at
`9c4d2e8a731b` (head), `alembic check` found no new upgrade operations, and
the initial administrator was created. Those database and administrator
results were supplied by the operator, not independently re-run here.

The latest [hosted CI run](https://github.com/YogiSunil/vibetech-fleet/actions/runs/48477148421)
passed all three jobs for commit `9f93e17` on `main`; it does not include
subsequent changes or deploy to production.

## 2. Infrastructure

| Service | Technology |
|---|---|
| Frontend | React and Nginx |
| Backend | FastAPI and Uvicorn |
| Database | PostgreSQL |
| Containerization | Docker |
| Local orchestration | Docker Compose |
| Hosting and orchestration | Azure Ubuntu, Docker Swarm, CapRover 1.16.2 |
| DNS | Spaceship |
| CI | GitHub Actions |
| Monitoring | UptimeRobot |

| CapRover app | Swarm service | Internal port |
|---|---|---|
| `fleet` | `srv-captain--fleet` | 80 |
| `fleet-backend` | `srv-captain--fleet-backend` | 8000 |
| `fleet-db` | `srv-captain--fleet-db` | 5432 |

Frontend Nginx forwards `/api/` to `srv-captain--fleet-backend:8000`;
the backend reaches PostgreSQL using `srv-captain--fleet-db`. Browser
authentication remains same-origin.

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

Initialization commands:

```bash
git clone https://github.com/YogiSunil/vibetech-fleet.git
cd vibetech-fleet
```

Create a local .env file using .env.example as a template.

Configure secure environment values before starting the application.

Startup command:

```bash
docker compose up --build -d
```

Local application URL:

http://localhost:3000

The hosted CI run built and exercised an isolated Compose stack. Configure
local `.env` values before starting it; see [README](../README.md#local-development).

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

Local migration command:

```bash
docker compose exec backend alembic upgrade head
```

See [BACKUP_RESTORE.md](BACKUP_RESTORE.md) for a local backup and isolated
restore procedure. Production backup scheduling, encrypted off-site storage,
retention, and recovery exercises must be configured separately.

## 6. Production Deployment

### CapRover 1.16.2

The backend and frontend have separate source archives. The production Nginx
configuration is separate from the local Compose configuration. No secrets,
database records, or dependencies belong in either archive.

Generate archives from the repository root in PowerShell, choosing a local
output directory:

```powershell
py -3.12 scripts\build_caprover_archives.py --output-dir C:\deploy\fleet
```

The initial deployment is complete. For configuration review or a future
redeployment, use the CapRover dashboard at https://captain.apps.myvibetech.com:

1. Check that `fleet-db` has persistent storage and is not publicly exposed.
   Back up any existing database before migrating it.
2. Set `fleet-backend` to **Do not expose as web app**; it remains reachable
   on the Docker network at `srv-captain--fleet-backend:8000`. Set one
   instance and do not publish a host port. Configure its environment below.
3. Configure `fleet` as a web app, set its container HTTP port to `80`, add
   `fleet.myvibetech.com` as a custom domain, enable HTTPS for that domain,
   and enable Force HTTPS. Do not publish a host port. Also enable HTTPS and
   Force HTTPS for any other enabled frontend domain, or disable that domain.
   The production proxy assumes TLS terminates at CapRover and explicitly
   forwards `X-Forwarded-Proto: https`; never expose the frontend container
   directly over HTTP.
4. Configure the backend environment in the dashboard, using the existing
   database's actual name, user and password:

   | Key | Value |
   |---|---|
   | `APP_ENV` | `production` |
   | `APP_NAME` | `VibeTech Fleet` |
   | `DATABASE_URL` | `postgresql+psycopg://USER:PASSWORD@srv-captain--fleet-db:5432/DBNAME` |
   | `JWT_SECRET_KEY` | Independently generated random secret, at least 32 characters |
   | `JWT_ALGORITHM` | `HS256` |
   | `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` |
   | `COOKIE_SECURE` | `true` |
   | `ALLOWED_ORIGINS` | `https://fleet.myvibetech.com` |

   Percent-encode reserved characters in the database username, password and
   database name. A password can be encoded interactively with
   `python3 -c 'from getpass import getpass; from urllib.parse import quote; print(quote(getpass("Database password: "), safe=""))'`.
   Treat the output as a secret. Generate a JWT key with
   `python3 -c 'import secrets; print(secrets.token_urlsafe(48))'` in a private
   terminal. Paste secrets into CapRover, not the shell command line, Git, or
   an archive. Protect CapRover configuration and backups, which contain them.

Install the CapRover CLI on the deployment workstation if needed
(`npm install -g caprover`), then run these PowerShell commands. The CLI
prompts for the dashboard password without placing it in shell history:

```powershell
caprover deploy -u https://captain.apps.myvibetech.com -a fleet-backend -t C:\deploy\fleet\fleet-backend.tar
caprover deploy -u https://captain.apps.myvibetech.com -a fleet -t C:\deploy\fleet\fleet-frontend.tar
```

Alternatively upload each tar file under the corresponding app's Deployment
tab. If an archive build fails, check CapRover build logs before continuing.

For a future migration, on the Ubuntu Docker Swarm manager after the backend
starts, select its single running container and run migrations. `docker exec`
does not work on a task located on another Swarm node; run these commands on
the node hosting it.

```bash
docker service ps srv-captain--fleet-backend
BACKEND_ID=$(docker ps --filter label=com.docker.swarm.service.name=srv-captain--fleet-backend --format '{{.ID}}' | head -n 1)
test -n "$BACKEND_ID" || { echo "Backend container not found on this node" >&2; exit 1; }
docker exec "$BACKEND_ID" alembic upgrade head
docker exec "$BACKEND_ID" alembic current
```

The production administrator already exists. On a **new, empty** database
only, create the initial organization and administrator interactively. The
command refuses non-production environments and databases already containing
an organization or user; it does not overwrite existing data. It requires an
interactive TTY and prompts twice for a password of 12–128 characters. Never
use the development seed scripts in production.

```bash
docker exec -it "$BACKEND_ID" python -m app.scripts.bootstrap_admin
```

Verify over HTTPS, then sign in using the administrator credentials in a
browser. The health and readiness URLs are intentionally proxied to the
backend; readiness checks PostgreSQL connectivity, not migration state.

```bash
curl -fsS https://fleet.myvibetech.com/frontend-health
curl -fsS https://fleet.myvibetech.com/health
curl -fsS https://fleet.myvibetech.com/ready
curl -fsS -o /dev/null -w 'HTTP %{http_code}\n' https://fleet.myvibetech.com/
curl -sS -o /dev/null -w 'Unauthenticated HTTP %{http_code}\n' https://fleet.myvibetech.com/api/v1/auth/me
curl -sS -o /dev/null -w 'Cross-origin HTTP %{http_code}\n' -X POST -H 'Origin: https://example.invalid' https://fleet.myvibetech.com/api/v1/auth/logout
curl -sSI http://fleet.myvibetech.com/
docker service logs --tail 100 srv-captain--fleet-backend
docker service logs --tail 100 srv-captain--fleet
```

Expected results: `healthy`, backend JSON status `healthy`, readiness JSON
status `ready`, frontend HTTP 200, unauthenticated API HTTP 401, and
cross-origin POST HTTP 403. The HTTP response should redirect to HTTPS. In the
browser verify that the login cookie is `Secure`, `HttpOnly`, and `SameSite=Lax`,
and that authenticated requests and sign-out work.

Uvicorn's default proxy trust does not trust the frontend container, so it
does not consume forwarded client IP or protocol headers; Nginx rewrites
backend HTTP redirects to HTTPS. The in-memory IP login limit can therefore
be shared across users behind that proxy (and is per process, not global
across replicas). Configure a properly isolated, explicitly trusted proxy
network and validate client IPs before changing `FORWARDED_ALLOW_IPS`; never
blindly trust all forwarded headers. HTTPS termination or another reverse
proxy such as Cloudflare also requires separately validated client-IP handling.

## 7. Domain Configuration

Spaceship provides DNS for `fleet.myvibetech.com`; the production application
responded over HTTPS on December 10, 2026.

Production traffic must use HTTPS.

The database must not be publicly exposed.

On December 10, 2026, connections from the reviewing network to public ports
8000 and 5432 timed out. The default backend and database app hostnames returned
the CapRover catch-all page, not the application health endpoint. These tests
do not establish firewall rules, alternate published ports, or access from
other networks. On the Swarm manager, inspect published ports without printing
service environment variables:

```bash
docker service ls --format '{{.Name}}'
docker service inspect srv-captain--fleet-backend --format '{{json .Endpoint.Spec.Ports}}'
docker service inspect srv-captain--fleet-db --format '{{json .Endpoint.Spec.Ports}}'
```

Confirm that neither service has published ports and review Azure network
security groups and host firewall rules, including IPv6 and alternate ports.

The checked-in Compose configuration is for local use: its ports are bound to
loopback and the frontend Nginx server listens on HTTP. Do not expose the local
configuration directly as a production deployment.

## 8. Environment Variables

Production configuration must include:

- APP_NAME
- APP_ENV
- DATABASE_URL
- JWT_SECRET_KEY
- JWT_ALGORITHM
- ACCESS_TOKEN_EXPIRE_MINUTES
- COOKIE_SECURE
- ALLOWED_ORIGINS

Secrets must be configured through the hosting environment rather than committed to Git.

Production authentication cookies must use secure HTTPS configuration.

## 9. Continuous Integration

GitHub Actions verifies:

- Backend dependency installation.
- Automated backend tests.
- Frontend dependency installation.
- TypeScript validation.
- Frontend production build.
- Docker image builds.

The README links the dynamic CI badge. The cited hosted run passed, but does
not cover later revisions.

## 10. Monitoring

Endpoints:

- /health — Application liveness.
- /ready — Database readiness.

The operator reports UptimeRobot monitor `804986172` is operational at a
five-minute interval. The README website badge is a separate live HTTP check;
the monitor ID alone does not provide a valid UptimeRobot badge. A suitable
public UptimeRobot status-page or badge URL is still needed for that badge.

Monitoring should verify public application availability without exposing sensitive information.

## 11. Production Security Checklist

- [x] HTTPS responds and HTTP redirects to HTTPS.
- [ ] Strong production credentials configured.
- [ ] Secure authentication cookies enabled.
- [x] A cross-origin POST was rejected with HTTP 403.
- [ ] Login rate limiting verified.
- [ ] Tenant isolation tested.
- [ ] Database access restricted.
- [ ] API documentation restricted.
- [ ] Database backup configured.
- [ ] Database recovery tested.
- [ ] Sensitive information excluded from logs.
- [x] Tracked files and locally reachable history reviewed for common secret patterns; no real secret confirmed.

## 12. Deployment Verification

- [x] Docker Compose images built in hosted CI.
- [x] Public frontend and backend health/readiness endpoints respond.
- [x] Operator reports migrations at `9c4d2e8a731b` and a clean Alembic check.
- [ ] Database persistence verified.
- [ ] Frontend communicates with backend.
- [ ] Authentication works.
- [x] Public domain resolves.
- [x] HTTPS works.
- [x] Health endpoints respond.
- [x] Operator reports external uptime monitoring is active.
- [x] CI and independent website-status badges return live results.

## 13. Deployment Notes

Complete production backup scheduling, encrypted off-site storage, retention,
and recovery testing separately; local backup instructions are not a production
backup strategy.