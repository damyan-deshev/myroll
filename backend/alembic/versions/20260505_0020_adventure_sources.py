"""adventure source import

Revision ID: 20260505_0020
Revises: 20260504_0019
Create Date: 2026-05-05
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260505_0020"
down_revision = "20260504_0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "adventure_sources",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("campaign_id", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("original_filename", sa.String(), nullable=True),
        sa.Column("lifecycle_status", sa.String(), nullable=False, server_default="imported"),
        sa.Column("import_revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("source_hash", sa.String(), nullable=False),
        sa.Column("decoded_char_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("section_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("extraction_flags_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("license_name", sa.String(), nullable=True),
        sa.Column("license_url", sa.String(), nullable=True),
        sa.Column("attribution_text", sa.Text(), nullable=True),
        sa.Column("established_at", sa.String(), nullable=True),
        sa.Column("established_by", sa.String(), nullable=True),
        sa.Column("quarantined_at", sa.String(), nullable=True),
        sa.Column("quarantined_by", sa.String(), nullable=True),
        sa.Column("audit_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint(
            "lifecycle_status in ('imported', 'established', 'quarantined', 'failed')",
            name="ck_adventure_sources_lifecycle_status",
        ),
        sa.CheckConstraint("import_revision >= 1", name="ck_adventure_sources_import_revision"),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaigns.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_adventure_sources_campaign_id", "adventure_sources", ["campaign_id"])
    op.create_index("ix_adventure_sources_lifecycle_status", "adventure_sources", ["lifecycle_status"])
    op.create_index("ix_adventure_sources_source_hash", "adventure_sources", ["source_hash"])

    op.create_table(
        "adventure_source_sections",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("campaign_id", sa.String(), nullable=False),
        sa.Column("source_id", sa.String(), nullable=False),
        sa.Column("parent_section_id", sa.String(), nullable=True),
        sa.Column("import_revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("section_key", sa.String(), nullable=False),
        sa.Column("order_index", sa.Integer(), nullable=False),
        sa.Column("depth", sa.Integer(), nullable=False),
        sa.Column("heading", sa.String(), nullable=False),
        sa.Column("heading_path_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("body_hash", sa.String(), nullable=False),
        sa.Column("start_line", sa.Integer(), nullable=True),
        sa.Column("end_line", sa.Integer(), nullable=True),
        sa.Column("block_type", sa.String(), nullable=False, server_default="adventure_section"),
        sa.Column("review_status", sa.String(), nullable=False, server_default="unreviewed"),
        sa.Column("extraction_flags_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("reviewed_at", sa.String(), nullable=True),
        sa.Column("reviewed_by", sa.String(), nullable=True),
        sa.Column("quarantined_at", sa.String(), nullable=True),
        sa.Column("quarantined_by", sa.String(), nullable=True),
        sa.Column("audit_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint(
            "review_status in ('unreviewed', 'reviewed', 'quarantined')",
            name="ck_adventure_source_sections_review_status",
        ),
        sa.CheckConstraint(
            "block_type in ('front_matter', 'adventure_section', 'appendix_reference', 'back_matter', 'unknown')",
            name="ck_adventure_source_sections_block_type",
        ),
        sa.CheckConstraint("import_revision >= 1", name="ck_adventure_source_sections_import_revision"),
        sa.CheckConstraint("order_index >= 0", name="ck_adventure_source_sections_order_index"),
        sa.CheckConstraint("depth >= 0 AND depth <= 6", name="ck_adventure_source_sections_depth"),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaigns.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["adventure_sources.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_id", "import_revision", "section_key", name="uq_adventure_source_sections_key"),
    )
    op.create_index("ix_adventure_source_sections_campaign_id", "adventure_source_sections", ["campaign_id"])
    op.create_index("ix_adventure_source_sections_source_id", "adventure_source_sections", ["source_id"])
    op.create_index("ix_adventure_source_sections_parent_section_id", "adventure_source_sections", ["parent_section_id"])
    op.create_index("ix_adventure_source_sections_order_index", "adventure_source_sections", ["order_index"])
    op.create_index("ix_adventure_source_sections_review_status", "adventure_source_sections", ["review_status"])
    op.create_index("ix_adventure_source_sections_body_hash", "adventure_source_sections", ["body_hash"])

    op.create_table(
        "adventure_source_deletion_tombstones",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("campaign_id", sa.String(), nullable=False),
        sa.Column("deletion_correlation_id", sa.String(), nullable=False),
        sa.Column("deleted_by", sa.String(), nullable=True),
        sa.Column("deleted_at", sa.String(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaigns.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_adventure_source_deletion_tombstones_campaign_id",
        "adventure_source_deletion_tombstones",
        ["campaign_id"],
    )

    op.execute(
        """
        CREATE VIRTUAL TABLE adventure_source_sections_fts USING fts5(
            section_id UNINDEXED,
            campaign_id UNINDEXED,
            source_id UNINDEXED,
            title,
            body,
            tokenize = 'unicode61 remove_diacritics 2'
        )
        """
    )

    with op.batch_alter_table("scribe_corpus_cards") as batch_op:
        batch_op.drop_constraint("ck_scribe_corpus_cards_lane", type_="check")
        batch_op.drop_constraint("ck_scribe_corpus_cards_claim_role", type_="check")
        batch_op.create_check_constraint(
            "ck_scribe_corpus_cards_lane",
            "lane in ('canon', 'reviewed', 'played_evidence', 'gm_note', 'planning', 'public', 'debug_history', 'adventure_source')",
        )
        batch_op.create_check_constraint(
            "ck_scribe_corpus_cards_claim_role",
            "claim_role in ('canon_claim', 'reviewed_summary', 'source_evidence', 'planning_intent', 'public_artifact', 'entity_shell', 'debug_metadata', 'adventure_as_written')",
        )


def downgrade() -> None:
    op.execute("DELETE FROM scribe_corpus_cards_fts WHERE card_id IN (SELECT id FROM scribe_corpus_cards WHERE lane = 'adventure_source')")
    op.execute("DELETE FROM scribe_corpus_cards WHERE lane = 'adventure_source'")
    with op.batch_alter_table("scribe_corpus_cards") as batch_op:
        batch_op.drop_constraint("ck_scribe_corpus_cards_lane", type_="check")
        batch_op.drop_constraint("ck_scribe_corpus_cards_claim_role", type_="check")
        batch_op.create_check_constraint(
            "ck_scribe_corpus_cards_lane",
            "lane in ('canon', 'reviewed', 'played_evidence', 'gm_note', 'planning', 'public', 'debug_history')",
        )
        batch_op.create_check_constraint(
            "ck_scribe_corpus_cards_claim_role",
            "claim_role in ('canon_claim', 'reviewed_summary', 'source_evidence', 'planning_intent', 'public_artifact', 'entity_shell', 'debug_metadata')",
        )

    op.execute("DROP TABLE IF EXISTS adventure_source_sections_fts")
    op.drop_index("ix_adventure_source_deletion_tombstones_campaign_id", table_name="adventure_source_deletion_tombstones")
    op.drop_table("adventure_source_deletion_tombstones")
    op.drop_index("ix_adventure_source_sections_body_hash", table_name="adventure_source_sections")
    op.drop_index("ix_adventure_source_sections_review_status", table_name="adventure_source_sections")
    op.drop_index("ix_adventure_source_sections_order_index", table_name="adventure_source_sections")
    op.drop_index("ix_adventure_source_sections_parent_section_id", table_name="adventure_source_sections")
    op.drop_index("ix_adventure_source_sections_source_id", table_name="adventure_source_sections")
    op.drop_index("ix_adventure_source_sections_campaign_id", table_name="adventure_source_sections")
    op.drop_table("adventure_source_sections")
    op.drop_index("ix_adventure_sources_source_hash", table_name="adventure_sources")
    op.drop_index("ix_adventure_sources_lifecycle_status", table_name="adventure_sources")
    op.drop_index("ix_adventure_sources_campaign_id", table_name="adventure_sources")
    op.drop_table("adventure_sources")
