# VibeTech Fleet

A multi-tenant-ready fleet management platform designed for trucking companies to manage operations, track finances, and make informed freight pricing decisions.

## Overview

VibeTech Fleet centralizes fleet operations, shipment management, invoicing, payments, expenses, and financial reporting into a single application.

The project is designed to support small trucking businesses while providing a foundation for future fleet expansion.

## Core Features

- Secure authentication and role-based access control
- Organization-level data isolation
- Fleet management and truck operating profiles
- Customer and broker management
- Freight load management
- Invoice and partial payment tracking
- Expense management
- Truck-specific freight rate calculator
- Financial and operational dashboards
- Responsive light and dark interfaces

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | React, TypeScript, Vite |
| UI | Tailwind CSS, shadcn/ui |
| Backend | Python, FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy 2.x |
| Database Driver | Psycopg 3 |
| Migrations | Alembic |
| Containerization | Docker, Docker Compose |
| CI/CD | GitHub Actions |
| Testing | Pytest |

## System Architecture

VibeTech Fleet follows a three-tier architecture with a modular monolith backend.

The frontend communicates with a REST API powered by FastAPI. PostgreSQL provides persistent relational data storage.

## Documentation

- [Product Requirements Document](docs/PRD.md)
- [Database Design and ERD](docs/DATABASE_DESIGN.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [UI/UX Design](docs/UI_UX_DESIGN.md)
- [Development Plan](docs/DEVELOPMENT_PLAN.md)
- [Deployment Guide](docs/DEPLOYMENT.md)

## Development Status

Version: 0.1.0

Status: In development

## Getting Started

Installation and Docker setup instructions will be added after the application infrastructure is implemented and verified.

## Deployment

Proposed application URL: https://fleet.myvibetech.com

Production deployment is pending.

## Academic Project

Developed as part of ACS 3220 — Docker, DevOps, and Deployments at Dominican University of California.

## Author

Sunil Nath

GitHub: https://github.com/YogiSunil

## License

All rights reserved.