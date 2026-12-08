# VibeTech Fleet — Product Requirements Document

## 1. Product Information

| Property | Value |
|---|---|
| Product Name | VibeTech Fleet |
| Document Version | 1.0 |
| Product Version | 0.1.0 |
| Author | Sunil Nath |
| Date | December 6, 2026 |
| Status | Approved |
| Initial Customer | Robust Eagle Logistics LLC |
| Proposed Domain | fleet.myvibetech.com |
| Project Deadline | December 13, 2026 |

## 2. Product Vision

Build a secure, scalable fleet management platform that enables trucking companies to manage daily operations, track financial performance, and make informed business decisions from a centralized system.

The platform will initially serve a single trucking company while maintaining an architecture capable of supporting multiple independent organizations.

## 3. Problem Statement

Small trucking companies frequently rely on spreadsheets, emails, paper documents, and disconnected applications to manage their operations.

This creates several challenges:

- Difficulty tracking outstanding invoices and payments.
- Limited visibility into truck-specific profitability.
- Inconsistent expense tracking.
- Difficulty determining profitable freight rates.
- Fragmented shipment and customer information.
- Limited visibility into overall fleet performance.
- Increasing operational complexity as the fleet expands.

VibeTech Fleet addresses these problems through a unified operational and financial management platform.

## 4. Product Objectives

- Centralize fleet and shipment information.
- Improve financial visibility.
- Track invoices, payments, and outstanding balances.
- Calculate truck-specific operating costs.
- Support informed freight pricing decisions.
- Reduce dependence on spreadsheets.
- Establish a secure foundation for future SaaS expansion.

## 5. Target Users

### Primary Users

- Trucking company owners.
- Fleet managers.
- Owner-operators.
- Dispatchers.
- Administrative employees.

### User Roles

| Permission | Admin | Employee |
|---|---|---|
| Manage organization | Yes | No |
| Manage users | Yes | No |
| Manage trucks | Yes | View only |
| Manage customers | Yes | Yes |
| Manage loads | Yes | Yes |
| Create and view invoices | Yes | Yes |
| Record payments | Yes | No |
| Record expenses | Yes | Yes |
| Modify expenses | Yes | No |
| Use rate calculator | Yes | Yes |
| View operational dashboard | Yes | Yes |
| View full financial reports | Yes | No |

## 6. Functional Requirements

### 6.1 Authentication and Authorization

- FR-001: Users can securely log in and log out using email and password.
- FR-002: The system enforces administrator and employee permissions on the backend.

Passwords must be securely hashed. Protected resources must require authentication.

Every business record must belong to an organization. Users must not access records belonging to another organization.

Public registration is excluded from the MVP.

### 6.2 Fleet Management

- FR-003: Administrators can create, view, update, and deactivate trucks.
- FR-004: Each truck maintains an individual operating cost profile.
- FR-005: The system tracks truck availability and operational status.

Truck information includes:

- Unit number.
- Make, model, and year.
- Equipment type.
- VIN and license plate.
- Ownership type.
- GVWR and payload capacity.
- Fuel type and average MPG.
- Odometer mileage.
- Daily fixed operating costs.
- Maintenance reserve per mile.
- Driver compensation structure.
- Reefer and liftgate capabilities.

Supported statuses:

- Available.
- Dispatched.
- Under maintenance.
- Inactive.

Historical records must remain available after a truck is deactivated.

### 6.3 Customer Management

The system must support:

- Brokers.
- Direct shippers.
- Other customers.
- Company and contact information.
- Billing information.
- Payment terms.
- Active and inactive customers.

### 6.4 Load Management

- FR-006: Users can create and manage freight loads.
- FR-007: The system validates load status transitions.
- FR-008: Users can track operational and financial information associated with each load.
- FR-009: Users can record supporting document references and availability.

Load information includes:

- Internal load number.
- Broker load number.
- Customer.
- Assigned truck.
- Driver name.
- Pickup and delivery locations.
- Scheduled pickup and delivery dates.
- Actual delivery date.
- Commodity and weight.
- Temperature requirements.
- Agreed freight rate.
- Additional approved charges.
- Loaded, deadhead, and repositioning miles.
- Rate confirmation reference.
- BOL and POD availability.

Supported statuses:

- Booked.
- In transit.
- Delivered.
- Cancelled.

Load-level financial contribution must not be presented as company net profit.

### 6.5 Invoice and Payment Management

- FR-010: Users can create invoices associated with loads.
- FR-011: Administrators can record multiple payments against an invoice.
- FR-012: The system automatically calculates outstanding balances and prevents invalid or duplicate payments.
- FR-013: Invoice payment and overdue statuses are derived from financial records.
- FR-014: The system provides accounts receivable summaries.

Invoice information includes:

- Unique invoice number.
- Associated load.
- Customer.
- Issue date.
- Due date.
- Invoice amount.
- Payment history.
- Outstanding balance.
- Dispute and void indicators.

Payment information includes:

- Payment amount.
- Payment date.
- Payment method.
- Transaction reference.
- Recorded-by user.
- Notes.

Outstanding balance = Invoice amount - Applied payments

Payment statuses:

- Unpaid.
- Partially paid.
- Paid.

Overdue status is calculated separately using the due date and outstanding balance.

### 6.6 Expense Management

- FR-015: Users can record business expenses.
- FR-016: Expenses can be categorized.
- FR-017: Expenses can be associated with a truck, load, or the overall organization.
- FR-018: Operating expenses must be distinguished from financing and other cash outflows.

Expense categories include:

- Diesel.
- Reefer fuel.
- DEF.
- Driver compensation.
- Insurance.
- Equipment financing.
- Maintenance.
- Repairs.
- Tires.
- Tolls.
- Parking.
- Factoring fees.
- Load board subscriptions.
- Registration.
- Office expenses.
- Other expenses.

Expenses must not be counted twice when associated with both a truck and a load.

Financing principal must not automatically be classified as an operating expense.

### 6.7 Freight Rate Calculator

- FR-019: Users can calculate freight rates using individual truck operating profiles.
- FR-020: The system calculates estimated trip costs, break-even rates, and target rates.
- FR-021: The system displays detailed financial calculations.
- FR-022: The system evaluates broker offers against estimated operating costs and target margins.
- FR-023: The system validates all calculator inputs.

Required calculation inputs include:

- Selected truck.
- Loaded miles.
- Deadhead miles.
- Repositioning miles.
- Fuel price.
- Average MPG.
- Driver compensation.
- Trip duration.
- Allocated fixed costs.
- Maintenance reserve.
- Reefer fuel costs.
- Tolls and additional expenses.
- Factoring fee percentage.
- Desired profit margin.
- Optional broker offer.

Calculation formulas:

Total Miles = Loaded Miles + Deadhead Miles + Repositioning Miles

Fuel Cost = (Total Miles / MPG) × Fuel Price

Maintenance Reserve = Total Miles × Maintenance Cost Per Mile

Fixed Cost Allocation = Daily Fixed Cost × Trip Duration

Estimated Trip Cost = Fuel Cost + Driver Compensation + Fixed Cost Allocation + Maintenance Reserve + Additional Trip Expenses

Break-Even Rate = Estimated Trip Cost / (1 - Factoring Fee Rate)

Target Freight Rate = Estimated Trip Cost / (1 - Factoring Fee Rate - Desired Margin)

Estimated Offer Surplus = Broker Offer × (1 - Factoring Fee Rate) - Estimated Trip Cost

The calculator must display:

- Total trip mileage.
- Estimated fuel consumption.
- Estimated fuel cost.
- Estimated total trip cost.
- Break-even freight rate.
- Recommended target rate.
- Rate per loaded mile.
- Rate per total mile.
- Estimated operating surplus.
- Estimated operating margin.

Offer evaluation:

- Meets target rate.
- Negotiation recommended.
- Below break-even rate.

Negative costs, invalid mileage, zero MPG, and invalid percentage combinations must be rejected.

The calculator provides decision support rather than guaranteed profitability or live freight market rates.

### 6.8 Dashboard and Financial Analytics

- FR-024: The dashboard displays operational and financial performance indicators.
- FR-025: Administrators can evaluate individual truck performance.
- FR-026: Dashboard information supports date and truck filters.
- FR-027: The system displays financial and operational charts.

Dashboard metrics include:

- Earned revenue from completed loads.
- Total invoiced amount.
- Total payments collected.
- Outstanding receivables.
- Overdue receivables.
- Recorded operating expenses.
- Cash outflows.
- Estimated operating surplus.
- Active trucks.
- Completed loads.
- Revenue per mile.
- Recorded operating cost per mile.

Revenue earned, revenue invoiced, and cash collected must remain separate metrics.

Shared company expenses must be identified separately from directly attributable truck expenses.

## 7. User Interface Requirements

The application must provide:

- Responsive desktop, tablet, and mobile layouts.
- Light, dark, and system appearance modes.
- Accessible typography and color contrast.
- Consistent reusable components.
- Form validation.
- Loading indicators.
- Empty states.
- Error messages.
- Confirmation dialogs.
- Role-based navigation.

Primary navigation:

- Dashboard.
- Fleet.
- Loads.
- Customers.
- Invoices.
- Expenses.
- Rate Calculator.
- Settings.

## 8. Technical Requirements

| Component | Technology |
|---|---|
| Frontend | React, TypeScript, Vite |
| Styling | Tailwind CSS, shadcn/ui |
| Backend | Python, FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy 2.x |
| Database Driver | Psycopg 3 |
| Migrations | Alembic |
| API | REST |
| Testing | Pytest |
| Containerization | Docker, Docker Compose |
| CI | GitHub Actions |
| Version Control | Git, GitHub |
| Monitoring | Uptime Kuma or equivalent |

The backend will follow a modular monolith architecture.

## 9. Non-Functional Requirements

### NFR-001: Security

- Secure password hashing.
- Server-side authorization.
- Organization-level data isolation.
- Input validation.
- Environment-based secret management.
- HTTPS in production.
- Authentication expiration.
- Protection against common web vulnerabilities.

### NFR-002: Data Integrity

- Relational database constraints.
- Decimal-based financial calculations.
- Database transactions.
- Duplicate payment prevention.
- Validated relationships between organizations and records.

### NFR-003: Scalability

The MVP architecture targets small fleets of approximately 1–50 trucks without hardcoded fleet-size restrictions.

Actual capacity must be validated through future performance testing.

### NFR-004: Maintainability

- Modular backend structure.
- Reusable frontend components.
- Consistent naming conventions.
- Database migrations.
- API documentation.
- Automated tests.

### NFR-005: Reliability

- Persistent database storage.
- Health and readiness endpoints.
- Application logging.
- Database backup and recovery instructions.
- External uptime monitoring.

### NFR-006: Portability

The application must support reproducible containerized development and deployment.

### NFR-007: Privacy

Public repositories and demonstration environments must contain fictional or anonymized business data only.

## 10. DevOps Requirements

- Dockerfile.
- Docker Compose configuration.
- Persistent PostgreSQL volume.
- Environment variable configuration.
- Example environment file.
- Git and Docker ignore rules.
- GitHub Actions workflow.
- Automated testing.
- Application health checks.
- External uptime monitoring.
- README build and monitoring badges.
- Documented installation instructions.
- Academic requirements checklist.

CapRover deployment remains the academic deployment target unless an alternative is approved by the instructor.

## 11. Testing Requirements

The system must include tests for:

- Authentication.
- Role-based authorization.
- Organization data isolation.
- Truck validation.
- Load status transitions.
- Invoice balance calculations.
- Partial payments.
- Duplicate and concurrent payment prevention.
- Overdue invoice calculations.
- Expense aggregation.
- Freight rate calculations.
- Invalid calculator inputs.
- Dashboard calculations.
- Docker builds.
- Database connectivity and persistence.
- Application health endpoints.

## 12. MVP Scope

The initial release includes:

- Authentication and organization isolation.
- Fleet management.
- Customer management.
- Load management.
- Invoice and payment management.
- Expense management.
- Freight rate calculator.
- Operational and financial dashboards.
- Responsive interface.
- Containerized infrastructure.
- Automated testing and monitoring.

## 13. Future Development

The following features are outside the initial MVP:

- Advanced maintenance management.
- Secure document uploads.
- AI document extraction.
- Automated invoice PDF generation.
- Email notifications.
- Driver portal and payroll.
- GPS and ELD integration.
- IFTA and compliance management.
- Live freight market data.
- Automated route optimization.
- Bank and accounting integrations.
- Fleet expansion analysis.
- Public organization registration.
- SaaS subscription billing.
- Native mobile applications.

## 14. Acceptance Criteria

The MVP is considered complete when:

- Administrators and employees can authenticate securely.
- Role restrictions are enforced by the backend.
- Organization-level data isolation is verified.
- Multiple trucks can be managed.
- Loads can be assigned to trucks and customers.
- Rate confirmation references can be recorded.
- Invoices can be created for loads.
- Multiple payments can be recorded.
- Outstanding and overdue balances are accurate.
- Expenses can be associated with trucks, loads, or the company.
- The freight rate calculator produces validated results.
- Dashboard metrics are generated from stored records.
- The interface supports responsive light and dark modes.
- Critical automated tests pass.
- Docker images build successfully.
- Docker Compose starts all required services.
- The application is deployed using an approved method.
- Uptime monitoring is configured.
- README instructions and badges are complete.
- The repository and academic blog post are submitted.

## 15. Success Metrics

Future product evaluation will measure:

- Reduction in administrative workload.
- Accuracy of financial records.
- Invoice collection visibility.
- Truck-level operating cost visibility.
- Improved freight pricing decisions.
- Application reliability.
- User adoption.

These outcomes must be measured through actual usage rather than assumed.

## 16. Project Constraints

- Academic deadline: December 13, 2026.
- Limited initial development time.
- Hosting budget not finalized.
- Alternative deployment approval pending.
- Initial deployment must prioritize security, correctness, and essential functionality.

## 17. Approval

Product requirements approved for initial MVP development.

Author: Sunil Nath