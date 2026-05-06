"""saved session prep blocks

Revision ID: 20260506_0031
Revises: 20260506_0030
Create Date: 2026-05-06
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260506_0031"
down_revision = "20260506_0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "saved_session_prep_blocks",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("campaign_id", sa.String(), nullable=False),
        sa.Column("source_id", sa.String(), nullable=False),
        sa.Column("session_id", sa.String(), nullable=True),
        sa.Column("scene_id", sa.String(), nullable=True),
        sa.Column("merged_packet_id", sa.String(), nullable=False),
        sa.Column("merged_packet_hash", sa.String(), nullable=False),
        sa.Column("draft_id", sa.String(), nullable=False),
        sa.Column("generation_run_id", sa.String(), nullable=True),
        sa.Column("draft_block_id", sa.String(), nullable=False),
        sa.Column("draft_block_edit_version", sa.Integer(), nullable=False),
        sa.Column("draft_block_content_hash", sa.String(), nullable=False),
        sa.Column("saved_title", sa.Text(), nullable=False),
        sa.Column("saved_body_markdown", sa.Text(), nullable=False),
        sa.Column("saved_session_prep_type", sa.String(), nullable=False),
        sa.Column("original_block_type", sa.String(), nullable=False),
        sa.Column("original_stance", sa.String(), nullable=False),
        sa.Column("merged_packet_item_ids_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("used_authority_labels_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("authority_notes_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("source_refs_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("warnings_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("derived_flags_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(), nullable=False, server_default="active"),
        sa.Column("redacted", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("redacted_at", sa.String(), nullable=True),
        sa.Column("redaction_reasons_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("saved_by", sa.String(), nullable=True),
        sa.Column("saved_at", sa.String(), nullable=False),
        sa.Column("archived_by", sa.String(), nullable=True),
        sa.Column("archived_at", sa.String(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint("status in ('active', 'archived')", name="ck_saved_session_prep_blocks_status"),
        sa.CheckConstraint(
            "saved_session_prep_type in ('session_overview_note', 'strong_start_note', 'scene_prep_note', 'npc_or_faction_note', 'canon_reminder_note', 'recap_reminder_note', 'adventure_expectation_note', 'planning_option_note', 'dependency_warning_note', 'conflict_review_note', 'gm_question_note')",
            name="ck_saved_session_prep_blocks_type",
        ),
        sa.CheckConstraint(
            "original_block_type in ('session_overview', 'strong_start', 'scene_prep', 'npc_or_faction_focus', 'canon_reminder', 'recap_reminder', 'adventure_expectation', 'planning_option', 'dependency_warning', 'conflict_or_review_warning', 'gm_question')",
            name="ck_saved_session_prep_blocks_original_type",
        ),
        sa.CheckConstraint(
            "original_stance in ('prep_overview', 'prep_opening', 'prep_scene', 'prep_focus', 'campaign_truth_reminder', 'reviewed_summary_reminder', 'adventure_expectation', 'planning_option', 'review_warning', 'gm_question')",
            name="ck_saved_session_prep_blocks_original_stance",
        ),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaigns.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["adventure_sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["scene_id"], ["scenes.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["merged_packet_id"], ["prep_merged_context_packets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["draft_id"], ["session_prep_draft_packets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["generation_run_id"], ["session_prep_draft_generation_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["draft_block_id"], ["session_prep_draft_blocks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("draft_block_id", "draft_block_edit_version", name="uq_saved_session_prep_blocks_draft_block_version"),
    )
    for column in (
        "campaign_id",
        "source_id",
        "session_id",
        "scene_id",
        "merged_packet_id",
        "merged_packet_hash",
        "draft_id",
        "generation_run_id",
        "draft_block_id",
        "draft_block_content_hash",
        "saved_session_prep_type",
        "original_block_type",
        "status",
        "redacted",
    ):
        op.create_index(f"ix_saved_session_prep_blocks_{column}", "saved_session_prep_blocks", [column])
    op.create_index(
        "uq_saved_session_prep_blocks_active_draft_block",
        "saved_session_prep_blocks",
        ["draft_block_id"],
        unique=True,
        sqlite_where=sa.text("status = 'active'"),
    )
    op.create_index(
        "ix_saved_session_prep_blocks_campaign_source",
        "saved_session_prep_blocks",
        ["campaign_id", "source_id", "status", "created_at"],
    )
    op.create_index(
        "ix_saved_session_prep_blocks_draft_block",
        "saved_session_prep_blocks",
        ["draft_block_id", "draft_block_edit_version"],
    )
    op.create_index(
        "ix_saved_session_prep_blocks_merged_packet",
        "saved_session_prep_blocks",
        ["merged_packet_id", "status"],
    )


def downgrade() -> None:
    op.drop_index("ix_saved_session_prep_blocks_merged_packet", table_name="saved_session_prep_blocks")
    op.drop_index("ix_saved_session_prep_blocks_draft_block", table_name="saved_session_prep_blocks")
    op.drop_index("ix_saved_session_prep_blocks_campaign_source", table_name="saved_session_prep_blocks")
    op.drop_index("uq_saved_session_prep_blocks_active_draft_block", table_name="saved_session_prep_blocks")
    for column in (
        "redacted",
        "status",
        "original_block_type",
        "saved_session_prep_type",
        "draft_block_content_hash",
        "draft_block_id",
        "generation_run_id",
        "draft_id",
        "merged_packet_hash",
        "merged_packet_id",
        "scene_id",
        "session_id",
        "source_id",
        "campaign_id",
    ):
        op.drop_index(f"ix_saved_session_prep_blocks_{column}", table_name="saved_session_prep_blocks")
    op.drop_table("saved_session_prep_blocks")
