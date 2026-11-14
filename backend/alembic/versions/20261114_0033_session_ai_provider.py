"""Immutable session AI selection and additive provider transport.

Revision ID: 20261114_0033
Revises: 20261114_0032
"""
from alembic import op
import sqlalchemy as sa

revision = "20261114_0033"
down_revision = "20261114_0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Additive only: rebuilding the provider table would disturb historical FKs.
    op.add_column("sessions", sa.Column("ai_provider_json", sa.Text(), nullable=True))
    op.add_column("llm_provider_profiles", sa.Column("transport", sa.String(), nullable=False, server_default="chat_completions"))


def downgrade() -> None:
    op.drop_column("llm_provider_profiles", "transport")
    op.drop_column("sessions", "ai_provider_json")
