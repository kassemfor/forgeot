"""Widen modbus_frame_logs.error_code to TEXT for verbose protocol error messages.

Revision ID: 0002_widen_modbus_error_code
Revises: 0001_initial_forgeot_schema
Create Date: 2026-12-11
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0002_widen_modbus_error_code"
down_revision = "0001_initial_forgeot_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "modbus_frame_logs",
        "error_code",
        existing_type=sa.String(length=64),
        type_=sa.Text(),
        existing_nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "modbus_frame_logs",
        "error_code",
        existing_type=sa.Text(),
        type_=sa.String(length=64),
        existing_nullable=True,
    )
