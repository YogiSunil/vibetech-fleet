"""Preserve invoice billing identities and shipment details.

Revision ID: 9c4d2e8a731b
Revises: c84a1f7e28d6
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "9c4d2e8a731b"
down_revision = "c84a1f7e28d6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "invoices",
        sa.Column("billing_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.execute(
        sa.text(
            """
            UPDATE invoices AS i
            SET billing_snapshot = jsonb_build_object(
                'version', 1,
                'source', 'migration_current_records',
                'company', jsonb_build_object(
                    'name', o.name,
                    'timezone', o.timezone,
                    'legal_name', o.legal_name,
                    'address', o.address,
                    'email', o.email,
                    'phone', o.phone,
                    'usdot_number', o.usdot_number,
                    'mc_number', o.mc_number
                ),
                'customer', jsonb_build_object(
                    'company_name', c.company_name,
                    'billing_address', c.billing_address,
                    'email', c.email,
                    'contact_name', c.contact_name,
                    'phone', c.phone,
                    'usdot_number', c.usdot_number,
                    'mc_number', c.mc_number
                ),
                'shipment', jsonb_build_object(
                    'load_number', l.load_number,
                    'broker_load_number', l.broker_load_number,
                    'pickup_address', l.pickup_address,
                    'delivery_address', l.delivery_address,
                    'pickup_at', l.pickup_at,
                    'delivery_at', l.delivery_at,
                    'actual_delivery_at', l.actual_delivery_at,
                    'commodity', l.commodity,
                    'weight_lbs', l.weight_lbs,
                    'equipment_type', t.equipment_type,
                    'rc_reference', l.rc_reference
                )
            )
            FROM organizations AS o
            JOIN loads AS l ON l.organization_id = o.id
            JOIN customers AS c
              ON c.organization_id = l.organization_id AND c.id = l.customer_id
            LEFT JOIN trucks AS t
              ON t.organization_id = l.organization_id AND t.id = l.truck_id
            WHERE o.id = i.organization_id
              AND l.organization_id = i.organization_id
              AND l.id = i.load_id
            """
        )
    )


def downgrade() -> None:
    op.drop_column("invoices", "billing_snapshot")
