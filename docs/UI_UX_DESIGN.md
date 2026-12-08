# VibeTech Fleet — UI/UX Design

## 1. Document Information

| Property | Value |
|---|---|
| Product | VibeTech Fleet |
| Design Version | 1.0 |
| Product Version | 0.1.0 |
| Author | Sunil Nath |
| Status | Approved design |
| Design Approach | Responsive SaaS dashboard |

## 2. Design Objectives

- Provide a professional and modern fleet management interface.
- Reduce administrative workload.
- Make financial and operational information easy to understand.
- Minimize unnecessary navigation.
- Maintain consistency across application pages.
- Support desktop, tablet, and mobile devices.
- Provide accessible light and dark appearance modes.
- Prevent common data-entry errors.

## 3. Target Users

- Trucking company owners.
- Fleet managers.
- Dispatchers.
- Administrative employees.
- Owner-operators.

The interface should accommodate users with different levels of technical experience.

## 4. Visual Identity

### 4.1 Color Palette

| Color | Hex Code | Purpose |
|---|---|---|
| Primary | #4F46E5 | Primary actions and navigation |
| Secondary | #6366F1 | Supporting brand elements |
| Dark background | #0F172A | Dark appearance |
| Light background | #F8FAFC | Light appearance |
| Success | #16A34A | Successful operations |
| Warning | #D97706 | Warnings and attention |
| Danger | #DC2626 | Errors and destructive actions |
| Muted | #64748B | Secondary information |
| Border | #E2E8F0 | Light-mode boundaries |

Colors must be implemented using semantic CSS variables.

Dark-mode colors must be adjusted where necessary to maintain readable contrast.

Status indicators must include text rather than relying exclusively on color.

### 4.2 Typography

Primary font: Inter.

Fallback: system sans-serif fonts.

| Element | Size |
|---|---|
| Page heading | 24–28px |
| Section heading | 18–20px |
| Card heading | 14–16px |
| Body text | 14px |
| Form labels | 14px |
| Supporting text | 12px |
| Dashboard metric | 24–32px |

### 4.3 Spacing

The design follows a 4px spacing system.

Common spacing values:

- 4px
- 8px
- 12px
- 16px
- 24px
- 32px
- 48px

### 4.4 Component Styling

- Border radius: 6–10px.
- Subtle borders and shadows.
- Consistent button sizes.
- Clear visual hierarchy.
- Minimal decorative elements.
- Lucide icons.
- Accessible focus indicators.

### 4.5 Branding

The initial brand identity uses a simplified V symbol inside an indigo rounded square.

The preliminary logo may be refined in future releases.

## 5. Application Layout

### 5.1 Desktop Layout

The application consists of:

- Left navigation sidebar.
- Top application header.
- Main content area.
- Page-level actions.
- Notification and feedback components.

Sidebar width: approximately 240px.

Collapsed sidebar width: approximately 64px.

Header height: approximately 64px.

### 5.2 Responsive Breakpoints

| Device | Width | Layout |
|---|---|---|
| Mobile | Below 640px | Navigation drawer |
| Tablet | 640–1023px | Collapsible sidebar |
| Desktop | 1024px and above | Full sidebar |

Tables must support horizontal scrolling or appropriate mobile-friendly representations.

Forms and dashboard cards must adapt to available screen width.

### 5.3 Appearance Modes

- Light.
- Dark.
- System preference.

Appearance preferences may be stored locally in the browser.

Authentication tokens must not be stored in browser local storage.

## 6. Navigation Structure

### Overview

- Dashboard

### Operations

- Fleet
- Loads
- Customers

### Finance

- Invoices
- Expenses
- Rate Calculator

### Administration

- Settings
- User Management

Navigation visibility depends on the authenticated user's permissions.

Hiding navigation items does not replace backend authorization.

## 7. Authentication Interface

Route: /login

Components:

- VibeTech Fleet branding.
- Email input.
- Password input.
- Password visibility toggle.
- Sign-in button.
- Loading indicator.
- Authentication error message.

Requirements:

- Validate required fields.
- Display generic invalid-credential messages.
- Prevent duplicate submissions.
- Redirect authenticated users to the dashboard.
- Redirect expired sessions to the login page.

Public registration and automated password-reset emails are outside the initial MVP.

## 8. Dashboard Interface

Route: /dashboard

### 8.1 Page Header

- Dashboard title.
- Organization context.
- Date-range selector.
- Truck filter.

### 8.2 Financial Summary Cards

- Earned revenue.
- Total invoiced.
- Payments collected.
- Outstanding receivables.
- Overdue receivables.
- Operating expenses.
- Estimated operating surplus.

### 8.3 Operational Summary Cards

- Active trucks.
- Available trucks.
- Loads in transit.
- Completed loads.

### 8.4 Charts

- Revenue versus operating expenses.
- Truck performance comparison.
- Accounts receivable summary.
- Load status distribution.

### 8.5 Truck Performance Table

| Column |
|---|
| Unit number |
| Truck |
| Completed loads |
| Revenue |
| Recorded operating expenses |
| Direct operating contribution |
| Total recorded miles |
| Revenue per mile |
| Operating cost per mile |

Employees receive a restricted operational dashboard.

Financial metrics must be calculated using backend data rather than hardcoded frontend values.

Earned revenue, invoiced amounts, and collected payments must remain distinct.

## 9. Fleet Management Interface

Route: /fleet

### 9.1 Fleet List

Features:

- Search trucks.
- Filter by status.
- View truck information.
- Add truck action for administrators.
- Edit truck action for administrators.

Table columns:

- Unit number.
- Make and model.
- Year.
- Equipment type.
- Status.
- Average MPG.
- Actions.

### 9.2 Truck Details

Route: /fleet/:id

Sections:

- Overview.
- Vehicle specifications.
- Operating cost profile.
- Assigned loads.
- Performance summary.

### 9.3 Truck Form

Fields include:

- Unit number.
- Make.
- Model.
- Year.
- Equipment type.
- VIN.
- License plate.
- Ownership type.
- GVWR.
- Payload capacity.
- Fuel type.
- Average MPG.
- Odometer.
- Fixed cost per day.
- Maintenance reserve per mile.
- Driver compensation.
- Reefer capability.
- Liftgate capability.
- Status.
- Notes.

Truck deactivation requires confirmation.

Historical records must remain accessible.

## 10. Customer Management Interface

Route: /customers

Features:

- Search customers.
- Filter by customer type.
- Create customer.
- Edit customer.
- View contact and billing information.
- View payment terms.

Customer form fields:

- Company name.
- Customer type.
- Contact name.
- Email.
- Phone.
- MC number.
- USDOT number.
- Billing address.
- Payment terms.
- Notes.

## 11. Load Management Interface

Route: /loads

### 11.1 Load List

Table columns:

- Load number.
- Customer.
- Pickup location.
- Delivery location.
- Assigned truck.
- Pickup date.
- Freight rate.
- Status.
- Actions.

Filters:

- Search.
- Truck.
- Customer.
- Status.
- Date range.

### 11.2 Load Details

Route: /loads/:id

Sections:

- Shipment overview.
- Customer information.
- Truck and driver assignment.
- Pickup and delivery schedule.
- Commodity and temperature requirements.
- Mileage.
- Financial information.
- Document availability.
- Associated invoices.

### 11.3 Load Form

Fields must follow the approved database schema.

Document tracking includes:

- Rate confirmation reference.
- Rate confirmation received.
- Bill of lading received.
- Proof of delivery received.

Actual document uploads are outside the MVP.

### 11.4 Load Status Indicators

- Booked: neutral or blue.
- In transit: indigo.
- Delivered: green.
- Cancelled: muted or red.

Only valid status transitions may be presented as available actions.

The backend remains responsible for validating transitions.

## 12. Invoice Management Interface

Route: /invoices

### 12.1 Invoice Summary

- Total invoiced.
- Total collected.
- Outstanding balance.
- Overdue balance.

### 12.2 Invoice Table

Columns:

- Invoice number.
- Load number.
- Customer.
- Issue date.
- Due date.
- Invoice amount.
- Amount paid.
- Outstanding balance.
- Payment status.
- Actions.

Filters:

- Customer.
- Payment status.
- Overdue status.
- Date range.

### 12.3 Invoice Details

Route: /invoices/:id

Sections:

- Invoice information.
- Associated load.
- Customer information.
- Invoice amount.
- Total payments.
- Outstanding balance.
- Payment history.
- Dispute and void indicators.

### 12.4 Payment Form

Available to administrators.

Fields:

- Payment amount.
- Payment date.
- Payment method.
- Transaction reference.
- Notes.

The interface must display the remaining invoice balance before payment submission.

The backend must prevent overpayments and duplicate transactions.

### 12.5 Invoice Status Indicators

- Unpaid.
- Partially paid.
- Paid.
- Overdue.
- Disputed.
- Void.

Overdue and disputed indicators are separate from the derived payment status.

## 13. Expense Management Interface

Route: /expenses

### 13.1 Expense List

Columns:

- Expense date.
- Category.
- Vendor.
- Truck.
- Associated load.
- Financial classification.
- Amount.
- Actions.

Filters:

- Truck.
- Category.
- Financial classification.
- Date range.

### 13.2 Expense Form

Fields:

- Category.
- Financial classification.
- Amount.
- Expense date.
- Vendor.
- Truck.
- Associated load.
- Payment method.
- Reference number.
- Description.

When a load is selected, its assigned truck should be suggested automatically.

Company-wide expenses must be clearly distinguishable from truck-specific expenses.

## 14. Freight Rate Calculator Interface

Route: /rate-calculator

### 14.1 Desktop Layout

Two-column layout:

- Left column: calculation inputs.
- Right column: calculation results.

On mobile devices, the results appear below the inputs.

### 14.2 Input Sections

Truck selection:

- Truck operating profile.
- Average MPG.
- Maintenance reserve.
- Fixed operating costs.

Trip information:

- Loaded miles.
- Deadhead miles.
- Repositioning miles.
- Trip duration.

Cost assumptions:

- Fuel price.
- Driver compensation.
- Reefer fuel.
- Tolls.
- Additional expenses.
- Factoring percentage.

Pricing objectives:

- Desired operating margin.
- Optional broker offer.

### 14.3 Result Sections

- Total trip mileage.
- Estimated fuel consumption.
- Estimated fuel cost.
- Driver compensation.
- Maintenance reserve.
- Fixed cost allocation.
- Additional trip expenses.
- Total estimated trip cost.
- Break-even freight rate.
- Target freight rate.
- Target rate per loaded mile.
- Target rate per total mile.
- Estimated offer surplus.
- Estimated offer margin.

### 14.4 Offer Evaluation

- Meets target rate: success.
- Negotiation recommended: warning.
- Below break-even rate: danger.

All calculations must be performed or verified by the backend.

Results must clearly indicate that they are estimates based on user-provided assumptions.

## 15. Settings Interface

Route: /settings

Sections:

- Organization information.
- Organization timezone.
- Account information.
- Appearance preferences.
- User administration.

User administration route:

/settings/users

Administrator capabilities:

- Create employee accounts.
- Assign supported roles.
- Activate and deactivate users.

Employees must not access administrative operations.

## 16. Shared Components

| Component | Responsibility |
|---|---|
| AppShell | Main application layout |
| Sidebar | Primary navigation |
| Header | Account and appearance controls |
| PageHeader | Page title and actions |
| StatCard | Summary metrics |
| DataTable | Structured record display |
| StatusBadge | Record status indicators |
| CurrencyInput | Financial input formatting |
| DateRangeFilter | Date filtering |
| FormDialog | Short create and edit forms |
| ConfirmDialog | Destructive action confirmation |
| EmptyState | Missing record guidance |
| LoadingSkeleton | Loading feedback |
| ErrorState | Error feedback and retry |
| ProtectedRoute | Authentication-aware navigation |

Components must remain reusable and consistent across features.

## 17. Interaction Standards

### Forms

- Clearly identify required fields.
- Display field-level validation messages.
- Preserve valid inputs after recoverable errors.
- Disable submission while requests are pending.
- Prevent duplicate submissions.
- Display successful completion feedback.

### Destructive Actions

Confirmation dialogs are required for:

- Truck deactivation.
- User deactivation.
- Load cancellation.
- Invoice voiding.

### Loading States

Use skeleton placeholders for data-heavy pages and progress indicators for pending actions.

### Empty States

Explain why no records are displayed and provide an appropriate next action when permitted.

### Error States

- 401: Redirect to authentication.
- 403: Display permission denied.
- 404: Display resource not found.
- 500: Display a generic error and retry option.

Sensitive backend error details must not appear in the interface.

## 18. Accessibility

The interface should target WCAG 2.2 AA accessibility practices.

Requirements:

- Keyboard navigation.
- Visible focus indicators.
- Accessible form labels.
- Sufficient text contrast.
- Meaningful button labels.
- Semantic HTML.
- Screen-reader-friendly feedback.
- Status indicators that do not depend on color alone.
- Responsive text and layouts.

Accessibility compliance must be evaluated through testing rather than assumed.

## 19. Financial Formatting

- Default currency: USD.
- Monetary values display two decimal places.
- Mileage uses miles.
- Weight uses pounds.
- Temperature uses Fahrenheit.
- Dates follow organization timezone rules.
- Negative financial values must be clearly identified.

Frontend formatting must not alter authoritative financial values returned by the backend.

## 20. Implementation Priorities

### P0 — Core Application

- Application shell.
- Authentication.
- Fleet management.
- Customer management.
- Load management.
- Invoice management.
- Payment recording.

### P1 — Financial and Operational Tools

- Expense management.
- Freight rate calculator.
- Dashboard metrics.
- User administration.

### P2 — Experience Enhancements

- Appearance modes.
- Dashboard charts.
- Responsive refinements.
- Advanced filtering.

### P3 — Final Polish

- Accessibility review.
- Loading and empty states.
- Consistency review.
- Performance improvements.
- Visual refinements.

## 21. Demonstration Data

Development and demonstration environments must use fictional or anonymized records.

Real customer information, invoices, credentials, and private company financial data must not be committed to the public repository.

## 22. Design Acceptance Criteria

- Navigation is consistent across pages.
- Users can complete essential workflows.
- Forms provide clear validation.
- Financial information is accurately formatted.
- Role restrictions are reflected in the interface.
- Desktop and mobile layouts remain usable.
- Light and dark appearance modes function correctly.
- Loading, error, and empty states are handled.
- Dashboard metrics originate from backend records.
- Critical workflows receive usability testing.

## 23. Approval

UI/UX design approved for VibeTech Fleet version 0.1.0.

Author: Sunil Nath
![alt text](image.png)