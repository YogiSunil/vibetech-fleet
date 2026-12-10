from getpass import getpass

from pydantic import ValidationError
from sqlalchemy import select, text

from app.core.config import settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import Organization, User
from app.schemas.settings import OrganizationUpdate, UserCreate


def bootstrap_admin() -> None:
    if settings.APP_ENV != "production":
        raise SystemExit("Administrator bootstrap requires APP_ENV=production.")

    organization_name = input("Organization name: ")
    first_name = input("Administrator first name: ")
    last_name = input("Administrator last name: ")
    email = input("Administrator email: ")
    password = getpass("Administrator password: ")
    confirmation = getpass("Confirm administrator password: ")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")

    try:
        organization_data = OrganizationUpdate(name=organization_name)
        admin_data = UserCreate(
            first_name=first_name,
            last_name=last_name,
            email=email,
            password=password,
            role="admin",
        )
    except ValidationError as exc:
        fields = ", ".join(".".join(str(part) for part in error["loc"]) for error in exc.errors())
        raise SystemExit(f"Invalid input for: {fields}") from None

    with SessionLocal() as db:
        # Serialize concurrent invocations, including when both tables are empty.
        db.execute(text("SELECT pg_advisory_xact_lock(1987012345)"))
        if db.scalar(select(Organization.id).limit(1)) or db.scalar(select(User.id).limit(1)):
            raise SystemExit("Database is not empty; bootstrap refused.")

        organization = Organization(name=organization_data.name)
        db.add(organization)
        db.flush()
        db.add(User(
            organization_id=organization.id,
            first_name=admin_data.first_name,
            last_name=admin_data.last_name,
            email=admin_data.email,
            password_hash=hash_password(admin_data.password),
            role="admin",
            is_active=True,
        ))
        db.commit()
        print(f"Administrator created: {admin_data.email}")


if __name__ == "__main__":
    bootstrap_admin()
