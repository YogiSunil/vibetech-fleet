
from getpass import getpass

from sqlalchemy import select

from app.core.config import settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import Organization, User


DEMO_EMAIL = "admin@example.com"
DEMO_ORGANIZATION = "VibeTech Demo Logistics"


def seed_demo() -> None:
    if settings.APP_ENV != "development":
        raise SystemExit("Demo seeding is permitted only in development.")
    with SessionLocal() as db:
        existing_user = db.scalar(
            select(User).where(User.email == DEMO_EMAIL)
        )

        if existing_user:
            print("Demo administrator already exists.")
            return

        password = getpass("Enter administrator password: ")
        confirmation = getpass("Confirm administrator password: ")

        if password != confirmation:
            raise SystemExit("Passwords do not match.")

        if not 12 <= len(password) <= 128:
            raise SystemExit(
                "Password must contain 12 to 128 characters."
            )

        with db.begin_nested():
            organization = Organization(
                name=DEMO_ORGANIZATION,
                timezone="America/Chicago",
                currency="USD",
                is_active=True,
            )

            db.add(organization)
            db.flush()

            admin = User(
                organization_id=organization.id,
                first_name="Demo",
                last_name="Administrator",
                email=DEMO_EMAIL,
                password_hash=hash_password(password),
                role="admin",
                is_active=True,
            )

            db.add(admin)

        db.commit()

        print("Demo organization created successfully.")
        print("Administrator created successfully.")
        print(f"Organization ID: {organization.id}")
        print(f"Administrator email: {admin.email}")
        print(f"Administrator role: {admin.role}")


if __name__ == "__main__":
    seed_demo()
