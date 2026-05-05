"""spine confirmation audit

Revision ID: 20260505_0022
Revises: 20260505_0021
Create Date: 2026-05-05
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260505_0022"
down_revision = "20260505_0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "adventure_spine_generation_confirmations",
        sa.Column("selected_section_ids_json", sa.Text(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "adventure_spine_generation_confirmations",
        sa.Column("input_hashes_json", sa.Text(), nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    op.drop_column("adventure_spine_generation_confirmations", "input_hashes_json")
    op.drop_column("adventure_spine_generation_confirmations", "selected_section_ids_json")
