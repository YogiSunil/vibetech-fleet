"""Reject NaN load and truck operating values.

Revision ID: f5e8a1b29c04
Revises: d8f21390b4e1
"""
from alembic import op


revision = "f5e8a1b29c04"
down_revision = "d8f21390b4e1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_loads_finite_numeric",
        "loads",
        "freight_rate <> 'NaN'::numeric AND additional_charges <> 'NaN'::numeric "
        "AND (loaded_miles IS NULL OR loaded_miles <> 'NaN'::numeric) "
        "AND (deadhead_miles IS NULL OR deadhead_miles <> 'NaN'::numeric) "
        "AND (repositioning_miles IS NULL OR repositioning_miles <> 'NaN'::numeric) "
        "AND (weight_lbs IS NULL OR weight_lbs <> 'NaN'::numeric) "
        "AND (temperature_min_f IS NULL OR temperature_min_f <> 'NaN'::numeric) "
        "AND (temperature_max_f IS NULL OR temperature_max_f <> 'NaN'::numeric)",
    )
    op.create_check_constraint(
        "ck_trucks_finite_numeric",
        "trucks",
        "(average_mpg IS NULL OR average_mpg <> 'NaN'::numeric) "
        "AND (fixed_cost_per_day IS NULL OR fixed_cost_per_day <> 'NaN'::numeric) "
        "AND (maintenance_cost_per_mile IS NULL OR maintenance_cost_per_mile <> 'NaN'::numeric) "
        "AND (driver_pay_rate IS NULL OR driver_pay_rate <> 'NaN'::numeric)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_trucks_finite_numeric", "trucks", type_="check")
    op.drop_constraint("ck_loads_finite_numeric", "loads", type_="check")
