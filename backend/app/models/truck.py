import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Truck(Base):
    __tablename__ = "trucks"

    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "id",
            name="uq_trucks_organization_id_id",
        ),
        UniqueConstraint(
            "organization_id",
            "unit_number",
            name="uq_trucks_organization_unit_number",
        ),
        CheckConstraint(
            "equipment_type IN "
            "('straight_truck', 'tractor', 'cargo_van', 'other')",
            name="ck_trucks_valid_equipment_type",
        ),
        CheckConstraint(
            "status IN ('available', 'dispatched', 'maintenance', 'inactive')",
            name="ck_trucks_valid_status",
        ),
        CheckConstraint(
            "driver_pay_type IS NULL OR driver_pay_type IN "
            "('per_mile', 'per_day', 'per_load', 'percentage', 'manual')",
            name="ck_trucks_valid_driver_pay_type",
        ),
        CheckConstraint(
            "year BETWEEN 1900 AND 2100",
            name="ck_trucks_valid_year",
        ),
        CheckConstraint(
            "average_mpg IS NULL OR average_mpg > 0",
            name="ck_trucks_positive_average_mpg",
        ),
        CheckConstraint(
            "fixed_cost_per_day IS NULL OR fixed_cost_per_day >= 0",
            name="ck_trucks_nonnegative_fixed_cost",
        ),
        CheckConstraint(
            "maintenance_cost_per_mile IS NULL "
            "OR maintenance_cost_per_mile >= 0",
            name="ck_trucks_nonnegative_maintenance_cost",
        ),
        CheckConstraint(
            "driver_pay_rate IS NULL OR driver_pay_rate >= 0",
            name="ck_trucks_nonnegative_driver_pay_rate",
        ),
        CheckConstraint(
            "driver_pay_type != 'percentage' OR driver_pay_rate <= 100",
            name="ck_trucks_percentage_pay_rate_max",
        ),
        CheckConstraint(
            "odometer_miles IS NULL OR odometer_miles >= 0",
            name="ck_trucks_nonnegative_odometer",
        ),
        CheckConstraint(
            "gvwr_lbs IS NULL OR gvwr_lbs > 0",
            name="ck_trucks_positive_gvwr",
        ),
        CheckConstraint(
            "payload_capacity_lbs IS NULL OR payload_capacity_lbs > 0",
            name="ck_trucks_positive_payload",
        ),
        CheckConstraint(
            "gvwr_lbs IS NULL OR payload_capacity_lbs IS NULL "
            "OR payload_capacity_lbs <= gvwr_lbs",
            name="ck_trucks_payload_not_over_gvwr",
        ),
        CheckConstraint(
            "(average_mpg IS NULL OR average_mpg <> 'NaN'::numeric) "
            "AND (fixed_cost_per_day IS NULL OR fixed_cost_per_day <> 'NaN'::numeric) "
            "AND (maintenance_cost_per_mile IS NULL OR maintenance_cost_per_mile <> 'NaN'::numeric) "
            "AND (driver_pay_rate IS NULL OR driver_pay_rate <> 'NaN'::numeric)",
            name="ck_trucks_finite_numeric",
        ),
        Index(
            "ix_trucks_organization_status",
            "organization_id",
            "status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )

    unit_number: Mapped[str] = mapped_column(String(30), nullable=False)
    make: Mapped[str] = mapped_column(String(100), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    vin: Mapped[str | None] = mapped_column(String(17))
    license_plate: Mapped[str | None] = mapped_column(String(20))
    registration_state: Mapped[str | None] = mapped_column(String(10))

    equipment_type: Mapped[str] = mapped_column(String(40), nullable=False)
    ownership_type: Mapped[str | None] = mapped_column(String(20))
    fuel_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="diesel",
        server_default=text("'diesel'"),
    )
    gvwr_lbs: Mapped[int | None] = mapped_column(Integer)
    payload_capacity_lbs: Mapped[int | None] = mapped_column(Integer)
    odometer_miles: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="available",
        server_default=text("'available'"),
    )
    has_liftgate: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    has_reefer: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )

    average_mpg: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    fixed_cost_per_day: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    maintenance_cost_per_mile: Mapped[Decimal | None] = mapped_column(
        Numeric(8, 4)
    )
    driver_pay_type: Mapped[str | None] = mapped_column(String(20))
    driver_pay_rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))

    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
