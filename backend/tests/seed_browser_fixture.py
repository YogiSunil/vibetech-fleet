import os
from datetime import datetime, timezone
from urllib.parse import urlsplit


def validate_disposable_database() -> None:
    database_url = urlsplit(os.environ.get("DATABASE_URL", ""))
    if (
        os.environ.get("APP_ENV") != "testing"
        or database_url.scheme != "postgresql+psycopg"
        or database_url.hostname not in {"db", "fleet-test-db"}
        or database_url.username != "ci_fleet"
        or database_url.path != "/vibetech_fleet_ci"
        or database_url.port != 5432
        or not database_url.password
        or database_url.query
        or database_url.fragment
    ):
        raise SystemExit("Refusing to seed outside the disposable CI database.")

    if not os.environ.get("BROWSER_PASSWORD"):
        raise SystemExit("A disposable browser-test password is required.")


def main() -> None:
    validate_disposable_database()

    from app.core.security import hash_password
    from app.db.session import SessionLocal
    from app.models import Customer, Load, Organization, Truck, User

    with SessionLocal() as db:
        if db.query(Organization).count() != 0:
            raise SystemExit("Refusing to seed a non-empty CI database.")

        organization = Organization(
            name="Fictional Fleet",
            timezone="UTC",
            currency="USD",
            is_active=True,
        )
        db.add(organization)
        db.flush()

        password_hash = hash_password(os.environ["BROWSER_PASSWORD"])
        for role in ("admin", "employee"):
            db.add(
                User(
                    organization_id=organization.id,
                    first_name="Fictional",
                    last_name=role.title(),
                    email=f"{role}@example.com",
                    password_hash=password_hash,
                    role=role,
                    is_active=True,
                )
            )

        truck = Truck(
            organization_id=organization.id,
            unit_number="DEMO-101",
            make="Example",
            model="Hauler",
            year=2024,
            equipment_type="tractor",
            status="available",
            average_mpg=10,
            fixed_cost_per_day=100,
            maintenance_cost_per_mile=0.1,
            driver_pay_type="per_mile",
            driver_pay_rate=0.5,
        )
        customer = Customer(
            organization_id=organization.id,
            company_name="Dashboard Fixture",
            customer_type="broker",
        )
        db.add_all([truck, customer])
        db.flush()

        db.add(
            Load(
                organization_id=organization.id,
                customer_id=customer.id,
                truck_id=truck.id,
                load_number="FIXTURE-1",
                pickup_address="Origin",
                delivery_address="Destination",
                status="delivered",
                actual_delivery_at=datetime.now(timezone.utc),
                freight_rate=500,
            )
        )
        db.commit()

    print("Seeded fictional browser fixtures in the disposable database.")


if __name__ == "__main__":
    main()
