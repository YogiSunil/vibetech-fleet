"""Add optional expense creation idempotency.

Revision ID: c84a1f7e28d6
Revises: b721e9f4d830
"""
import sqlalchemy as sa
from alembic import op

revision = "c84a1f7e28d6"
down_revision = "b721e9f4d830"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("expenses", sa.Column("idempotency_key", sa.Uuid(), nullable=True))
    op.add_column("expenses", sa.Column("idempotency_hash", sa.String(64), nullable=True))
    op.create_unique_constraint("uq_expenses_organization_idempotency", "expenses", ["organization_id", "idempotency_key"])
    op.create_check_constraint("ck_expenses_idempotency_pair", "expenses", "(idempotency_key IS NULL) = (idempotency_hash IS NULL)")


def downgrade() -> None:
    op.drop_constraint("ck_expenses_idempotency_pair", "expenses", type_="check")
    op.drop_constraint("uq_expenses_organization_idempotency", "expenses", type_="unique")
    op.drop_column("expenses", "idempotency_hash")
    op.drop_column("expenses", "idempotency_key")
