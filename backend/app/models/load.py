import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Numeric, String, Text, UniqueConstraint, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Load(Base):
    __tablename__ = "loads"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_loads_organization_id_id"),
        UniqueConstraint("organization_id", "load_number", name="uq_loads_organization_load_number"),
        ForeignKeyConstraint(["organization_id", "customer_id"], ["customers.organization_id", "customers.id"], name="fk_loads_customer_tenant", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "truck_id"], ["trucks.organization_id", "trucks.id"], name="fk_loads_truck_tenant", ondelete="RESTRICT"),
        CheckConstraint("status IN ('booked', 'in_transit', 'delivered', 'cancelled')", name="ck_loads_status"),
        CheckConstraint("freight_rate >= 0 AND additional_charges >= 0", name="ck_loads_revenue"),
        CheckConstraint("(loaded_miles IS NULL OR loaded_miles >= 0) AND (deadhead_miles IS NULL OR deadhead_miles >= 0) AND (repositioning_miles IS NULL OR repositioning_miles >= 0)", name="ck_loads_mileage"),
        CheckConstraint("weight_lbs IS NULL OR weight_lbs > 0", name="ck_loads_weight"),
        CheckConstraint("temperature_min_f IS NULL OR temperature_max_f IS NULL OR temperature_min_f <= temperature_max_f", name="ck_loads_temperature"),
        CheckConstraint("pickup_at IS NULL OR delivery_at IS NULL OR pickup_at <= delivery_at", name="ck_loads_dates"),
        CheckConstraint("status != 'delivered' OR (truck_id IS NOT NULL AND actual_delivery_at IS NOT NULL)", name="ck_loads_delivered"),
        CheckConstraint("status = 'delivered' OR actual_delivery_at IS NULL", name="ck_loads_actual_delivery_status"),
        CheckConstraint("status != 'in_transit' OR truck_id IS NOT NULL", name="ck_loads_in_transit_truck"),
        CheckConstraint(
            "freight_rate <> 'NaN'::numeric AND additional_charges <> 'NaN'::numeric "
            "AND (loaded_miles IS NULL OR loaded_miles <> 'NaN'::numeric) "
            "AND (deadhead_miles IS NULL OR deadhead_miles <> 'NaN'::numeric) "
            "AND (repositioning_miles IS NULL OR repositioning_miles <> 'NaN'::numeric) "
            "AND (weight_lbs IS NULL OR weight_lbs <> 'NaN'::numeric) "
            "AND (temperature_min_f IS NULL OR temperature_min_f <> 'NaN'::numeric) "
            "AND (temperature_max_f IS NULL OR temperature_max_f <> 'NaN'::numeric)",
            name="ck_loads_finite_numeric",
        ),
        Index("ix_loads_organization_status", "organization_id", "status"),
        Index("ix_loads_organization_truck", "organization_id", "truck_id"),
        Index("ix_loads_organization_customer", "organization_id", "customer_id"),
        Index("ix_loads_organization_actual_delivery", "organization_id", "actual_delivery_at"),
        Index("uq_loads_active_truck", "organization_id", "truck_id", unique=True, postgresql_where=text("status = 'in_transit'")),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False)
    truck_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    customer_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    load_number: Mapped[str] = mapped_column(String(50), nullable=False)
    broker_load_number: Mapped[str | None] = mapped_column(String(100))
    driver_name: Mapped[str | None] = mapped_column(String(150))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="booked", server_default=text("'booked'"))
    pickup_address: Mapped[str] = mapped_column(Text, nullable=False)
    delivery_address: Mapped[str] = mapped_column(Text, nullable=False)
    pickup_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivery_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    actual_delivery_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    commodity: Mapped[str | None] = mapped_column(String(150))
    weight_lbs: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    temperature_min_f: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    temperature_max_f: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    freight_rate: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    additional_charges: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"), server_default=text("0"))
    loaded_miles: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    deadhead_miles: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    repositioning_miles: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    rc_reference: Mapped[str | None] = mapped_column(Text)
    rc_received: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    bol_received: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    pod_received: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
