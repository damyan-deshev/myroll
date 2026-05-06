"""Prep merged context packets.

Revision ID: 20260506_0029
Revises: 20260506_0028
Create Date: 2026-05-06
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260506_0029"
down_revision = "20260506_0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "prep_merged_context_packets",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("campaign_id", sa.String(), sa.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.String(), sa.ForeignKey("adventure_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("session_id", sa.String(), sa.ForeignKey("sessions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("scene_id", sa.String(), sa.ForeignKey("scenes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("packet_kind", sa.String(), nullable=False, server_default="prep_merged_context_preview"),
        sa.Column("scope_kind", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="previewed"),
        sa.Column("packet_hash", sa.String(), nullable=False),
        sa.Column("scope_hash", sa.String(), nullable=False),
        sa.Column("selection_hash", sa.String(), nullable=False),
        sa.Column("lane_hashes_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("schema_version", sa.String(), nullable=False),
        sa.Column("policy_version", sa.String(), nullable=False),
        sa.Column("caps_version", sa.String(), nullable=False),
        sa.Column("packet_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("input_refs_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("included_refs_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("merge_diagnostics_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("excluded_diagnostics_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("safe_diagnostic_counts_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("redacted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("original_packet_hash", sa.String(), nullable=True),
        sa.Column("current_redacted_packet_hash", sa.String(), nullable=True),
        sa.Column("redacted_at", sa.String(), nullable=True),
        sa.Column("redaction_reasons_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("created_by", sa.String(), nullable=True),
        sa.Column("updated_by", sa.String(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint(
            "packet_kind in ('prep_merged_context_preview')",
            name="ck_prep_merged_context_packets_kind",
        ),
        sa.CheckConstraint(
            "scope_kind in ('campaign', 'session', 'scene')",
            name="ck_prep_merged_context_packets_scope_kind",
        ),
        sa.CheckConstraint(
            "status in ('previewed', 'stale', 'discarded')",
            name="ck_prep_merged_context_packets_status",
        ),
    )
    for column in (
        "campaign_id",
        "source_id",
        "session_id",
        "scene_id",
        "packet_kind",
        "scope_kind",
        "status",
        "packet_hash",
        "scope_hash",
        "selection_hash",
        "redacted",
        "original_packet_hash",
        "current_redacted_packet_hash",
    ):
        op.create_index(f"ix_prep_merged_context_packets_{column}", "prep_merged_context_packets", [column])
    op.create_index(
        "ix_prep_merged_context_packets_campaign_source_scope",
        "prep_merged_context_packets",
        ["campaign_id", "source_id", "scope_kind", "session_id", "scene_id", "status", "created_at"],
    )
    op.create_index(
        "ix_prep_merged_context_packets_selection",
        "prep_merged_context_packets",
        ["campaign_id", "source_id", "scope_hash", "selection_hash", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_prep_merged_context_packets_selection", table_name="prep_merged_context_packets")
    op.drop_index("ix_prep_merged_context_packets_campaign_source_scope", table_name="prep_merged_context_packets")
    for column in reversed(
        (
            "campaign_id",
            "source_id",
            "session_id",
            "scene_id",
            "packet_kind",
            "scope_kind",
            "status",
            "packet_hash",
            "scope_hash",
            "selection_hash",
            "redacted",
            "original_packet_hash",
            "current_redacted_packet_hash",
        )
    ):
        op.drop_index(f"ix_prep_merged_context_packets_{column}", table_name="prep_merged_context_packets")
    op.drop_table("prep_merged_context_packets")
