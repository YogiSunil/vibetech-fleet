"""Require delivery timestamps to belong to delivered loads.

Revision ID: a6c39d821ef0
Revises: 8545b8aa2ec3
"""
from alembic import op


revision = "a6c39d821ef0"
down_revision = "8545b8aa2ec3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_loads_actual_delivery_status",
        "loads",
        "status = 'delivered' OR actual_delivery_at IS NULL",
    )


def downgrade() -> None:
    op.drop_constraint("ck_loads_actual_delivery_status", "loads", type_="check")
