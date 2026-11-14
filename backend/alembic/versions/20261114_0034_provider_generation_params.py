"""Explicit provider generation parameters; existing choices stay unset.

Revision ID: 20261114_0034
Revises: 20261114_0033
"""
from alembic import op
import sqlalchemy as sa

revision = "20261114_0034"
down_revision = "20261114_0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("llm_provider_profiles", sa.Column("generation_params_json", sa.Text(), nullable=False, server_default="{}"))


def downgrade() -> None:
    op.drop_column("llm_provider_profiles", "generation_params_json")
