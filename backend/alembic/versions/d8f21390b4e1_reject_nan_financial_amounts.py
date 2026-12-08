"""Reject PostgreSQL numeric NaN in financial amounts.

Revision ID: d8f21390b4e1
Revises: a3d2c4c125e1
"""
from alembic import op


revision = "d8f21390b4e1"
down_revision = "a3d2c4c125e1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("invoices", "payments", "expenses"):
        name = f"ck_{table}_amount"
        op.drop_constraint(name, table, type_="check")
        op.create_check_constraint(name, table, "amount > 0 AND amount <> 'NaN'::numeric")


def downgrade() -> None:
    for table in ("invoices", "payments", "expenses"):
        name = f"ck_{table}_amount"
        op.drop_constraint(name, table, type_="check")
        op.create_check_constraint(name, table, "amount > 0")
