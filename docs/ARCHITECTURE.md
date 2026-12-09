# VibeTech Fleet — System Architecture

## 1. Document Information

| Property | Value |
|---|---|
| Product | VibeTech Fleet |
| Architecture Version | 1.0 |
| Product Version | 0.1.0 |
| Author | Sunil Nath |
| Status | Approved design |
| Architecture Pattern | Three-tier modular monolith |

## 2. Architecture Objectives

- Maintain separation of concerns.
- Support independent frontend and backend development.
- Protect sensitive business and financial information.
- Enforce organization-level data isolation.
- Provide reproducible containerized environments.
- Support automated testing and continuous integration.
- Establish a maintainable foundation for future SaaS development.
- Avoid unnecessary infrastructure complexity.

## 3. High-Level Design (HLD)

VibeTech Fleet follows a three-tier architecture consisting of:

1. Presentation layer.
2. Application layer.
3. Data layer.

The frontend communicates with the backend through a REST API. The backend processes business operations and communicates with PostgreSQL through SQLAlchemy.

The backend follows a modular monolith architecture. Business modules remain logically separated while operating within a single backend application.

Settings endpoints enforce organization-scoped access. Administrative
mutations lock the organization first, then revalidate and lock the acting
administrator before changing user state. Authentication JWTs include a
database-backed user version; security-sensitive user changes invalidate older
tokens. HTTP-only cookies and CSRF protection remain in use. Logout clears the
cookie but does not revoke a copied token; rate limits are process-local.

Microservices are outside the initial MVP scope.

### 3.1 System Architecture Diagram

```mermaid
flowchart TD
    U[User Browser] -->|HTTPS| CF[Cloudflare]
    CF --> N[Nginx Frontend]
    N --> R[React Application]
    N -->|API Requests| F[FastAPI Backend]
    F --> S[Business Services]
    S --> O[SQLAlchemy ORM]
    O --> P[(PostgreSQL)]
    P --> V[Persistent Docker Volume]
    G[GitHub Actions] --> B[Build and Test]
    M[Uptime Monitor] -->|Health Check| CF
```

Cloudflare represents the proposed production DNS and HTTPS proxy configuration. Final hosting infrastructure remains subject to deployment approval.

## 4. Technology Stack

| Layer | Technology |
|---|---|
| Frontend Framework | React |
| Frontend Language | TypeScript |
| Build Tool | Vite |
| Styling | Tailwind CSS |
| UI Components | shadcn/ui |
| Routing | React Router |
| Server State | TanStack Query |
| Forms | React Hook Form |
| Frontend Validation | Zod |
| Charts | Recharts |
| Icons | Lucide |
| Backend Language | Python |
| Backend Framework | FastAPI |
| Application Server | Uvicorn |
| Data Validation | Pydantic |
| ORM | SQLAlchemy 2.x |
| Database Driver | Psycopg 3 |
| Database | PostgreSQL |
| Migrations | Alembic |
| Password Hashing | Argon2id |
| Authentication | JWT |
| Reverse Proxy | Nginx |
| Containerization | Docker |
| Container Orchestration | Docker Compose |
| Backend Testing | Pytest |
| Continuous Integration | GitHub Actions |
| Version Control | Git and GitHub |
| Monitoring | Uptime Kuma or equivalent |

## 5. Backend Architecture

### 5.1 Backend Layers

The backend is organized into the following layers.

#### API Layer

Responsible for:

- Receiving HTTP requests.
- Validating request structures.
- Resolving authentication dependencies.
- Enforcing endpoint permissions.
- Calling business services.
- Returning standardized responses.

#### Service Layer

Responsible for:

- Business rules.
- Financial calculations.
- Load status transitions.
- Payment processing.
- Transaction management.
- Organization-level access validation.
- Dashboard aggregation.

#### Data Access Layer

Responsible for:

- SQLAlchemy queries.
- Database sessions.
- Relational data persistence.
- Transaction execution.
- Database model relationships.

SQLAlchemy is used directly through focused service functions. A generic repository abstraction is not required for the MVP.

#### Database Layer

Responsible for:

- Persistent storage.
- Foreign key constraints.
- Unique constraints.
- Financial precision.
- Transaction consistency.
- Tenant relationship integrity.

### 5.2 Backend Request Lifecycle

```mermaid
flowchart TD
    A[HTTP Request] --> B[FastAPI Router]
    B --> C[Authentication Dependency]
    C --> D[Permission Validation]
    D --> E[Pydantic Validation]
    E --> F[Business Service]
    F --> G[SQLAlchemy Session]
    G --> H[(PostgreSQL)]
    H --> I[Response Schema]
    I --> J[JSON Response]
```

This diagram represents the logical request-processing flow. FastAPI may resolve dependencies and validation in a different execution order.

### 5.3 Backend Modules

| Module | Responsibility |
|---|---|
| Auth | Login, logout, authentication |
| Organizations | Company settings and tenant management |
| Users | User management and permissions |
| Fleet | Truck records and operating profiles |
| Customers | Brokers and direct shippers |
| Loads | Freight shipment management |
| Invoices | Invoice lifecycle and receivables |
| Payments | Payment transactions |
| Expenses | Business cost management |
| Rate Calculator | Freight pricing calculations |
| Dashboard | Financial and operational analytics |
| Health | Application and database health |

The modules share a common PostgreSQL database while maintaining clearly defined responsibilities.

## 6. Frontend Architecture

The frontend is a React single-page application built using TypeScript and Vite.

### 6.1 Frontend Responsibilities

- Render application interfaces.
- Handle user interaction.
- Validate forms.
- Manage server-state caching.
- Display financial and operational information.
- Provide responsive navigation.
- Handle authentication state.
- Display loading, error, and empty states.

The frontend must not be treated as the authoritative security boundary.

All protected business operations require backend authorization.

### 6.2 Frontend Layers

- Routes and pages.
- Feature-specific components.
- Shared UI components.
- Application layout components.
- Custom hooks.
- API client.
- Type definitions.
- Application providers.

### 6.3 State Management

TanStack Query manages:

- API requests.
- Server-state caching.
- Query invalidation.
- Loading states.
- Mutation states.
- Request errors.

React Context manages lightweight application-wide state such as appearance preferences.

React Hook Form and Zod manage form state and client-side validation.

Redux is not required for the MVP.

### 6.4 Frontend Routes

| Route | Purpose |
|---|---|
| /login | Authentication |
| /dashboard | Application overview |
| /fleet | Fleet management |
| /fleet/:id | Truck details |
| /customers | Customer management |
| /loads | Load management |
| /loads/:id | Load details |
| /invoices | Invoice management |
| /invoices/:id | Invoice details and payments |
| /expenses | Expense management |
| /rate-calculator | Freight pricing calculator |
| /settings | Application settings |
| /settings/users | User administration |
| /404 | Page not found |

Protected routes require a valid authenticated session.

Administrative routes require administrator permissions.

## 7. REST API Design

### 7.1 API Versioning

Base API path:

/api/v1

Example:

GET /api/v1/trucks

The API uses JSON request and response bodies.

Financial decimal values are serialized as strings to preserve precision.

UUID values are represented as strings.

Timestamps use ISO 8601 format.

List endpoints support limit and offset pagination.

### 7.2 Authentication Endpoints

| Method | Endpoint | Access |
|---|---|---|
| POST | /auth/login | Public |
| POST | /auth/logout | Authenticated |
| GET | /auth/me | Authenticated |

### 7.3 Organization Endpoints

| Method | Endpoint | Access |
|---|---|---|
| GET | /organization | Authenticated |
| PATCH | /organization | Admin |

### 7.4 User Endpoints

| Method | Endpoint | Access |
|---|---|---|
| GET | /users | Admin |
| POST | /users | Admin |
| PATCH | /users/{id} | Admin |

### 7.5 Fleet Endpoints

| Method | Endpoint | Access |
|---|---|---|
| GET | /trucks | Authenticated |
| POST | /trucks | Admin |
| GET | /trucks/{id} | Authenticated |
| PATCH | /trucks/{id} | Admin |
| PATCH | /trucks/{id}/status | Admin |
| GET | /trucks/{id}/operating-profile | Authenticated |

### 7.6 Customer Endpoints

| Method | Endpoint | Access |
|---|---|---|
| GET | /customers | Authenticated |
| POST | /customers | Authenticated |
| GET | /customers/{id} | Authenticated |
| PATCH | /customers/{id} | Authenticated |

### 7.7 Load Endpoints

| Method | Endpoint | Access |
|---|---|---|
| GET | /loads | Authenticated |
| POST | /loads | Authenticated |
| GET | /loads/{id} | Authenticated |
| PATCH | /loads/{id} | Authenticated |
| PATCH | /loads/{id}/status | Authenticated |

### 7.8 Invoice Endpoints

| Method | Endpoint | Access |
|---|---|---|
| GET | /invoices | Authenticated |
| POST | /invoices | Authenticated |
| GET | /invoices/{id} | Authenticated |
| GET | /invoices/{id}/pdf | Authenticated |
| PATCH | /invoices/{id} | Admin |
| POST | /invoices/{id}/void | Admin |

### 7.9 Payment Endpoints

| Method | Endpoint | Access |
|---|---|---|
| GET | /invoices/{id}/payments | Authenticated |
| POST | /invoices/{id}/payments | Admin |

### 7.10 Expense Endpoints

| Method | Endpoint | Access |
|---|---|---|
| GET | /expenses | Authorized scope |
| POST | /expenses | Authenticated |
| GET | /expenses/{id} | Authorized scope |
| PATCH | /expenses/{id} | Admin |

### 7.11 Rate Calculator Endpoints

| Method | Endpoint | Access |
|---|---|---|
| POST | /rate-calculator/calculate | Authenticated |

### 7.12 Dashboard Endpoints

| Method | Endpoint | Access |
|---|---|---|
| GET | /dashboard/summary | Role-dependent |
| GET | /dashboard/trucks | Admin |
| GET | /dashboard/revenue-expenses | Admin |
| GET | /dashboard/receivables | Admin |

### 7.13 Infrastructure Endpoints

These endpoints are outside the versioned business API.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /health | Application liveness |
| GET | /ready | Database readiness |
| GET | /docs | API documentation |
| GET | /openapi.json | OpenAPI specification |

API documentation must be restricted or disabled in production.

Health responses must not expose sensitive configuration.

### 7.14 HTTP Status Codes

| Code | Meaning |
|---|---|
| 200 | Successful request |
| 201 | Resource created |
| 204 | Successful request without response body |
| 400 | Invalid business operation |
| 401 | Authentication required |
| 403 | Permission denied |
| 404 | Resource not found |
| 409 | Resource or transaction conflict |
| 422 | Request validation failed |
| 500 | Internal server error |
| 503 | Service unavailable |

## 8. Authentication Architecture

The application uses email and password authentication.

Passwords are hashed using Argon2id.

Authentication tokens use JWT with HS256 signing and a securely generated secret.

The initial access token lifetime is 30 minutes.

Authentication tokens are stored in HTTP-only cookies rather than browser local storage.

Production authentication cookies must use the Secure attribute.

Cookie-based authentication requires CSRF protection for state-changing requests.

### 8.1 Login Flow

```mermaid
sequenceDiagram
    participant U as User
    participant F as React Frontend
    participant A as FastAPI
    participant D as PostgreSQL

    U->>F: Enter email and password
    F->>A: POST /api/v1/auth/login
    A->>D: Find normalized email
    D-->>A: User record
    A->>A: Verify password and account status
    A->>A: Generate signed JWT
    A-->>F: Set HTTP-only cookie
    F->>A: GET /api/v1/auth/me
    A-->>F: Authenticated user profile
    F-->>U: Display dashboard
```

### 8.2 Authentication Requirements

- Validate token signatures and expiration.
- Validate active user status.
- Validate active organization status.
- Enforce role-based permissions.
- Apply login rate limiting.
- Prevent password hash exposure.
- Use generic invalid-credential messages.
- Clear authentication cookies during logout.
- Protect state-changing requests against CSRF.

Immediate revocation of previously issued JWTs is outside the initial authentication design. Short token expiration and account status validation reduce this risk.

## 9. Multi-Tenant Architecture

Every business record belongs to an organization.

The authenticated user's organization establishes the tenant context for each request.

The backend must not trust client-provided organization identifiers.

### 9.1 Tenant Isolation Rules

- Every tenant-owned query must filter by organization_id.
- Every protected operation must validate the authenticated user.
- Every tenant-owned relationship must preserve organization consistency.
- Composite foreign keys must prevent cross-organization relationships.
- Cross-organization resource requests should return a generic not-found response.
- Dashboard queries must aggregate only authorized organization data.

The MVP supports multiple independent organizations at the database level but does not provide public organization registration.

## 10. Financial Processing Architecture

Financial calculations are performed on the backend using Python Decimal and PostgreSQL NUMERIC.

The frontend displays authoritative backend results.

### 10.1 Payment Processing

```mermaid
flowchart TD
    A[Payment Request] --> B[Authenticate Administrator]
    B --> C[Validate Organization]
    C --> D[Begin Transaction]
    D --> E[Lock Invoice Row]
    E --> F[Check Idempotency Key]
    F --> G[Calculate Outstanding Balance]
    G --> H{Valid Payment?}
    H -->|Yes| I[Insert Payment]
    I --> J[Commit Transaction]
    J --> K[Return Updated Balance]
    H -->|No| L[Rollback Transaction]
    L --> M[Return Error]
```

Repeated requests using the same idempotency key and identical payload return the existing transaction rather than creating a duplicate payment.

Conflicting idempotency payloads must be rejected.

All operations that change invoice balances or void status must follow consistent transaction-locking rules.

### 10.2 Freight Rate Calculator

The rate calculator is implemented as a dedicated backend service.

Responsibilities:

- Retrieve the selected truck operating profile.
- Validate user-provided assumptions.
- Calculate trip mileage.
- Calculate estimated fuel costs.
- Calculate driver compensation.
- Calculate maintenance reserves.
- Calculate allocated fixed costs.
- Calculate break-even freight rates.
- Calculate target freight rates.
- Evaluate broker offers.
- Return detailed calculation results.

The calculator does not require persistent storage in the MVP.

### 10.3 Dashboard Processing

Dashboard services aggregate existing operational and financial records.

The dashboard must distinguish:

- Earned revenue.
- Invoiced revenue.
- Collected payments.
- Outstanding receivables.
- Recorded operating expenses.
- Other cash outflows.

Financial metrics must use explicitly defined date ranges and organization timezone rules.

## 11. Docker Infrastructure

The development environment contains three primary services.

| Service | Technology | Port |
|---|---|---|
| frontend | React and Nginx | 3000 host to 80 container |
| backend | FastAPI and Uvicorn | 8000 internal |
| db | PostgreSQL | 5432 internal |

### 11.1 Frontend Container

Responsibilities:

- Build the React application.
- Serve production static assets through Nginx.
- Reverse proxy API requests to the backend.
- Support React Router navigation.
- Provide a same-origin application interface.

### 11.2 Backend Container

Responsibilities:

- Run FastAPI through Uvicorn.
- Process API requests.
- Execute business services.
- Connect to PostgreSQL.
- Provide health and readiness endpoints.

Python 3.12 is the proposed backend container runtime to reduce dependency compatibility risks.

### 11.3 Database Container

Responsibilities:

- Run PostgreSQL.
- Store relational application data.
- Enforce database constraints.
- Maintain persistent data using a named Docker volume.

PostgreSQL must not be publicly exposed.

### 11.4 Docker Networking

Docker Compose provides internal service discovery.

The frontend communicates with the backend using the backend service name.

The backend communicates with PostgreSQL using the db service name.

Only the frontend requires a public-facing application port in the standard deployment configuration.

### 11.5 Persistent Storage

Named volume:

postgres_data

The database volume must survive container restarts and ordinary Docker Compose shutdown operations.

Destructive volume removal must require an explicit administrative action.

### 11.6 Database Migrations

Alembic manages schema changes.

Database migrations must run through a controlled deployment or initialization process before the application accepts requests requiring the updated schema.

## 12. Environment Configuration

Environment variables include:

| Variable | Purpose |
|---|---|
| APP_NAME | Application name |
| APP_ENV | Environment identifier |
| POSTGRES_DB | Database name |
| POSTGRES_USER | Database username |
| POSTGRES_PASSWORD | Database password |
| DATABASE_URL | SQLAlchemy connection URL |
| JWT_SECRET_KEY | Authentication signing secret |
| JWT_ALGORITHM | JWT signing algorithm |
| ACCESS_TOKEN_EXPIRE_MINUTES | Token expiration |
| COOKIE_SECURE | Secure cookie configuration |
| DEMO_ADMIN_EMAIL | Optional demo account email |
| DEMO_ADMIN_PASSWORD | Optional demo account password |

Actual secrets must never be committed to Git.

The .env.example file contains configuration examples and placeholders only.

Demo accounts must be created through an explicit seeding command rather than automatically enabled in production.

## 13. Repository Structure

```text
vibetech-fleet/
├── .github/
│   └── workflows/
│       └── ci.yml
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── dependencies.py
│   │   │   └── v1/
│   │   │       ├── endpoints/
│   │   │       └── router.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── security.py
│   │   │   └── permissions.py
│   │   ├── db/
│   │   │   ├── base.py
│   │   │   └── session.py
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── scripts/
│   │   │   └── seed_demo.py
│   │   └── main.py
│   ├── alembic/
│   │   └── versions/
│   ├── tests/
│   │   ├── unit/
│   │   ├── integration/
│   │   └── conftest.py
│   ├── alembic.ini
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .dockerignore
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── assets/
│   │   ├── components/
│   │   │   ├── ui/
│   │   │   ├── layout/
│   │   │   └── shared/
│   │   ├── features/
│   │   ├── hooks/
│   │   ├── lib/
│   │   ├── types/
│   │   ├── routes/
│   │   ├── providers/
│   │   ├── App.tsx
│   │   ├── main.tsx
│   │   └── index.css
│   ├── package.json
│   ├── package-lock.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   ├── nginx.conf
│   ├── Dockerfile
│   └── .dockerignore
├── docs/
│   ├── diagrams/
│   ├── PRD.md
│   ├── DATABASE_DESIGN.md
│   ├── ARCHITECTURE.md
│   ├── UI_UX_DESIGN.md
│   ├── DEVELOPMENT_PLAN.md
│   └── DEPLOYMENT.md
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── .gitignore
├── .dockerignore
├── requirements.md
└── README.md
```

This structure represents the intended architecture. Files and directories will be introduced as their corresponding functionality is implemented.

## 14. Testing Architecture

### 14.1 Unit Tests

Unit tests verify isolated business logic.

Priority areas:

- Freight rate calculations.
- Financial rounding.
- Invoice balance calculations.
- Status transitions.
- Input validation.
- Permission rules.

### 14.2 Integration Tests

Integration tests use PostgreSQL to verify:

- Authentication.
- Tenant isolation.
- Role-based authorization.
- Database constraints.
- API behavior.
- Payment transactions.
- Concurrent payment protection.
- Database migrations.
- Financial aggregation.

SQLite is not a substitute for PostgreSQL-specific transaction and constraint testing.

### 14.3 Infrastructure Tests

Infrastructure verification includes:

- Docker image builds.
- Docker Compose startup.
- Database connectivity.
- Database persistence.
- Health endpoints.
- Readiness endpoints.
- Frontend-to-backend communication.

## 15. Continuous Integration

GitHub Actions runs automated checks for repository changes.

The initial CI workflow includes:

1. Backend dependency installation.
2. Backend automated tests.
3. Frontend dependency installation.
4. TypeScript validation.
5. Frontend production build.
6. Docker image builds.

The README will display a build-status badge after the workflow is configured.

Automatic production deployment is optional for the MVP.

## 16. Deployment Architecture

### Option A: CapRover

The academic deployment target is CapRover on a compatible virtual private server.

Cloudflare may provide DNS management and HTTPS proxy services.

PostgreSQL requires persistent storage and private network access.

The proposed public domain is:

https://fleet.myvibetech.com

### Option B: Alternative Hosting

If approved by the instructor, the application may use alternative container-compatible hosting.

Cloudflare Pages may host the static frontend, but a conventional FastAPI backend and PostgreSQL database require compatible separate hosting.

An alternative deployment must preserve authentication security, API connectivity, and tenant isolation.

Final hosting selection remains pending.

## 17. Monitoring and Observability

The application provides:

- Application health endpoint.
- Database readiness endpoint.
- Structured application logging.
- External uptime monitoring.
- Build status reporting.
- Website monitoring badge.

Logs must not contain passwords, authentication tokens, or sensitive financial information.

Advanced distributed tracing and centralized log infrastructure are outside the MVP scope.

## 18. Security Architecture

Security controls include:

- HTTPS in production.
- Argon2id password hashing.
- Signed and expiring authentication tokens.
- HTTP-only authentication cookies.
- CSRF protection.
- Login rate limiting.
- Server-side role validation.
- Organization-level authorization.
- Pydantic request validation.
- Parameterized database queries.
- Environment-based secret management.
- Restricted database network access.
- Financial transaction validation.
- Dependency and container security review.

The MVP must not be represented as production-certified or fully security-audited without appropriate verification.

## 19. Architecture Decisions

| Decision | Rationale |
|---|---|
| Modular monolith | Reduces infrastructure complexity |
| PostgreSQL | Relational and financial data integrity |
| SQLAlchemy | Structured Python database access |
| Alembic | Reproducible schema migrations |
| FastAPI | API validation and OpenAPI support |
| React and TypeScript | Maintainable interactive frontend |
| Docker Compose | Reproducible multi-service environment |
| UUID identifiers | Stable identifiers across organizations |
| Decimal arithmetic | Financial precision |
| Same-origin reverse proxy | Simplifies frontend API connectivity |
| Tenant-scoped data | Supports future multi-company expansion |

## 20. Architecture Constraints

The initial implementation excludes:

- Microservices.
- Kubernetes.
- Redis.
- Celery.
- Distributed message queues.
- Event sourcing.
- Dedicated analytics databases.
- Real-time GPS infrastructure.
- Public SaaS registration.
- Subscription billing infrastructure.

These technologies may be evaluated when demonstrated business requirements justify their complexity.

## 21. Approval

System architecture approved for VibeTech Fleet version 0.1.0.

Author: Sunil Nath