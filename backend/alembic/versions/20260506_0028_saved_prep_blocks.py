"""Saved prep blocks.

Revision ID: 20260506_0028
Revises: 20260506_0027
Create Date: 2026-05-06
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260506_0028"
down_revision = "20260506_0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "saved_prep_blocks",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("campaign_id", sa.String(), sa.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.String(), sa.ForeignKey("adventure_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("packet_id", sa.String(), sa.ForeignKey("prep_context_packets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("packet_hash", sa.String(), nullable=False),
        sa.Column("draft_id", sa.String(), sa.ForeignKey("prep_draft_packets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("draft_block_id", sa.String(), sa.ForeignKey("prep_draft_blocks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("draft_block_edit_version", sa.Integer(), nullable=False),
        sa.Column("draft_block_content_hash", sa.String(), nullable=False),
        sa.Column("saved_title", sa.Text(), nullable=False),
        sa.Column("saved_body_markdown", sa.Text(), nullable=False),
        sa.Column("saved_prep_type", sa.String(), nullable=False),
        sa.Column("original_block_type", sa.String(), nullable=False),
        sa.Column("original_stance", sa.String(), nullable=False),
        sa.Column("packet_item_ids_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("source_refs_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("warnings_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("derived_flags_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(), nullable=False, server_default="active"),
        sa.Column("saved_by", sa.String(), nullable=True),
        sa.Column("saved_at", sa.String(), nullable=False),
        sa.Column("archived_by", sa.String(), nullable=True),
        sa.Column("archived_at", sa.String(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint("status in ('active', 'archived')", name="ck_saved_prep_blocks_status"),
        sa.CheckConstraint(
            "saved_prep_type in ('adventure_note', 'review_warning', 'dependency_note', 'foreshadowing_note', 'gm_question', 'speculative_note')",
            name="ck_saved_prep_blocks_type",
        ),
        sa.CheckConstraint(
            "original_block_type in ('adventure_as_written', 'blocked_review_note', 'dependency_warning', 'foreshadowing_opportunity', 'gm_question', 'speculative_prep')",
            name="ck_saved_prep_blocks_original_type",
        ),
        sa.CheckConstraint(
            "original_stance in ('adventure_expectation', 'review_warning', 'possible_prep_idea', 'gm_question')",
            name="ck_saved_prep_blocks_original_stance",
        ),
        sa.UniqueConstraint("draft_block_id", "draft_block_edit_version", name="uq_saved_prep_blocks_draft_block_version"),
    )
    op.create_index("ix_saved_prep_blocks_campaign_id", "saved_prep_blocks", ["campaign_id"])
    op.create_index("ix_saved_prep_blocks_source_id", "saved_prep_blocks", ["source_id"])
    op.create_index("ix_saved_prep_blocks_packet_id", "saved_prep_blocks", ["packet_id"])
    op.create_index("ix_saved_prep_blocks_packet_hash", "saved_prep_blocks", ["packet_hash"])
    op.create_index("ix_saved_prep_blocks_draft_id", "saved_prep_blocks", ["draft_id"])
    op.create_index("ix_saved_prep_blocks_draft_block_id", "saved_prep_blocks", ["draft_block_id"])
    op.create_index("ix_saved_prep_blocks_draft_block_content_hash", "saved_prep_blocks", ["draft_block_content_hash"])
    op.create_index("ix_saved_prep_blocks_saved_prep_type", "saved_prep_blocks", ["saved_prep_type"])
    op.create_index("ix_saved_prep_blocks_original_block_type", "saved_prep_blocks", ["original_block_type"])
    op.create_index("ix_saved_prep_blocks_status", "saved_prep_blocks", ["status"])
    op.create_index(
        "ix_saved_prep_blocks_campaign_source",
        "saved_prep_blocks",
        ["campaign_id", "source_id", "status", "created_at"],
    )
    op.create_index(
        "ix_saved_prep_blocks_draft_block",
        "saved_prep_blocks",
        ["draft_block_id", "draft_block_edit_version"],
    )


def downgrade() -> None:
    op.drop_index("ix_saved_prep_blocks_draft_block", table_name="saved_prep_blocks")
    op.drop_index("ix_saved_prep_blocks_campaign_source", table_name="saved_prep_blocks")
    op.drop_index("ix_saved_prep_blocks_status", table_name="saved_prep_blocks")
    op.drop_index("ix_saved_prep_blocks_original_block_type", table_name="saved_prep_blocks")
    op.drop_index("ix_saved_prep_blocks_saved_prep_type", table_name="saved_prep_blocks")
    op.drop_index("ix_saved_prep_blocks_draft_block_content_hash", table_name="saved_prep_blocks")
    op.drop_index("ix_saved_prep_blocks_draft_block_id", table_name="saved_prep_blocks")
    op.drop_index("ix_saved_prep_blocks_draft_id", table_name="saved_prep_blocks")
    op.drop_index("ix_saved_prep_blocks_packet_hash", table_name="saved_prep_blocks")
    op.drop_index("ix_saved_prep_blocks_packet_id", table_name="saved_prep_blocks")
    op.drop_index("ix_saved_prep_blocks_source_id", table_name="saved_prep_blocks")
    op.drop_index("ix_saved_prep_blocks_campaign_id", table_name="saved_prep_blocks")
    op.drop_table("saved_prep_blocks")
