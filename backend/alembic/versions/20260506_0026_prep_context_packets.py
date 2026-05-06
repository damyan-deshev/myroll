"""Prep context packet previews.

Revision ID: 20260506_0026
Revises: 20260505_0025
Create Date: 2026-05-06
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260506_0026"
down_revision = "20260505_0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "prep_context_packets",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("campaign_id", sa.String(), sa.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.String(), sa.ForeignKey("adventure_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("packet_kind", sa.String(), nullable=False, server_default="prep_context_preview"),
        sa.Column("status", sa.String(), nullable=False, server_default="previewed"),
        sa.Column("packet_hash", sa.String(), nullable=False),
        sa.Column("eligibility_window_hash", sa.String(), nullable=False),
        sa.Column("schema_version", sa.String(), nullable=False),
        sa.Column("eligibility_policy_version", sa.String(), nullable=False),
        sa.Column("window_schema_version", sa.String(), nullable=False),
        sa.Column("policy_version", sa.String(), nullable=False),
        sa.Column("caps_version", sa.String(), nullable=False),
        sa.Column("packet_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("input_refs_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("included_refs_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("excluded_diagnostics_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("safe_diagnostic_counts_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_by", sa.String(), nullable=True),
        sa.Column("updated_by", sa.String(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint("packet_kind in ('prep_context_preview')", name="ck_prep_context_packets_kind"),
        sa.CheckConstraint("status in ('previewed', 'stale', 'discarded')", name="ck_prep_context_packets_status"),
    )
    op.create_index("ix_prep_context_packets_campaign_id", "prep_context_packets", ["campaign_id"])
    op.create_index("ix_prep_context_packets_source_id", "prep_context_packets", ["source_id"])
    op.create_index("ix_prep_context_packets_packet_kind", "prep_context_packets", ["packet_kind"])
    op.create_index("ix_prep_context_packets_status", "prep_context_packets", ["status"])
    op.create_index("ix_prep_context_packets_packet_hash", "prep_context_packets", ["packet_hash"])
    op.create_index("ix_prep_context_packets_eligibility_window_hash", "prep_context_packets", ["eligibility_window_hash"])
    op.create_index(
        "ix_prep_context_packets_campaign_source_status",
        "prep_context_packets",
        ["campaign_id", "source_id", "status"],
    )
    op.create_index("ix_prep_context_packets_latest", "prep_context_packets", ["campaign_id", "source_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_prep_context_packets_latest", table_name="prep_context_packets")
    op.drop_index("ix_prep_context_packets_campaign_source_status", table_name="prep_context_packets")
    op.drop_index("ix_prep_context_packets_eligibility_window_hash", table_name="prep_context_packets")
    op.drop_index("ix_prep_context_packets_packet_hash", table_name="prep_context_packets")
    op.drop_index("ix_prep_context_packets_status", table_name="prep_context_packets")
    op.drop_index("ix_prep_context_packets_packet_kind", table_name="prep_context_packets")
    op.drop_index("ix_prep_context_packets_source_id", table_name="prep_context_packets")
    op.drop_index("ix_prep_context_packets_campaign_id", table_name="prep_context_packets")
    op.drop_table("prep_context_packets")
