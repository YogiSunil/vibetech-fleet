"""Version authentication sessions.

Revision ID: b721e9f4d830
Revises: f5e8a1b29c04
"""
import sqlalchemy as sa
from alembic import op

revision = "b721e9f4d830"
down_revision = "f5e8a1b29c04"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("auth_version", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("users", "auth_version")
