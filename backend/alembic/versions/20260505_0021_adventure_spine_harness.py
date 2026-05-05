"""adventure spine harness

Revision ID: 20260505_0021
Revises: 20260505_0020
Create Date: 2026-05-05
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260505_0021"
down_revision = "20260505_0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "adventure_spine_artifacts",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("campaign_id", sa.String(), sa.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.String(), sa.ForeignKey("adventure_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_section_id", sa.String(), sa.ForeignKey("adventure_source_sections.id", ondelete="CASCADE"), nullable=True),
        sa.Column("llm_run_id", sa.String(), sa.ForeignKey("llm_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provider_profile_id", sa.String(), sa.ForeignKey("llm_provider_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("artifact_kind", sa.String(), nullable=False),
        sa.Column("review_status", sa.String(), nullable=False, server_default="generated"),
        sa.Column("stale", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("input_hash", sa.String(), nullable=False),
        sa.Column("provider_profile_hash", sa.String(), nullable=False),
        sa.Column("prompt_version", sa.String(), nullable=False),
        sa.Column("schema_version", sa.String(), nullable=False),
        sa.Column("source_refs_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("summary_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("warnings_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("reviewed_at", sa.String(), nullable=True),
        sa.Column("reviewed_by", sa.String(), nullable=True),
        sa.Column("quarantined_at", sa.String(), nullable=True),
        sa.Column("quarantined_by", sa.String(), nullable=True),
        sa.Column("audit_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint("artifact_kind in ('section_summary', 'chapter_summary', 'module_spine')", name="ck_adventure_spine_artifacts_kind"),
        sa.CheckConstraint("review_status in ('generated', 'reviewed', 'quarantined')", name="ck_adventure_spine_artifacts_review_status"),
        sa.UniqueConstraint(
            "campaign_id",
            "source_id",
            "source_section_id",
            "artifact_kind",
            "input_hash",
            name="uq_adventure_spine_artifact_input",
        ),
    )
    op.create_index("ix_adventure_spine_artifacts_campaign_id", "adventure_spine_artifacts", ["campaign_id"])
    op.create_index("ix_adventure_spine_artifacts_source_id", "adventure_spine_artifacts", ["source_id"])
    op.create_index("ix_adventure_spine_artifacts_source_section_id", "adventure_spine_artifacts", ["source_section_id"])
    op.create_index("ix_adventure_spine_artifacts_llm_run_id", "adventure_spine_artifacts", ["llm_run_id"])
    op.create_index("ix_adventure_spine_artifacts_provider_profile_id", "adventure_spine_artifacts", ["provider_profile_id"])
    op.create_index("ix_adventure_spine_artifacts_input_hash", "adventure_spine_artifacts", ["input_hash"])
    op.create_index("ix_adventure_spine_artifacts_stale", "adventure_spine_artifacts", ["stale"])

    op.create_table(
        "adventure_spine_generation_confirmations",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("campaign_id", sa.String(), sa.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.String(), sa.ForeignKey("adventure_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider_profile_id", sa.String(), sa.ForeignKey("llm_provider_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provider_profile_hash", sa.String(), nullable=False),
        sa.Column("provider_locality", sa.String(), nullable=False),
        sa.Column("confirmed_by", sa.String(), nullable=True),
        sa.Column("confirmed_at", sa.String(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.CheckConstraint("provider_locality in ('local', 'remote')", name="ck_adventure_spine_confirmations_locality"),
        sa.UniqueConstraint(
            "campaign_id",
            "source_id",
            "provider_profile_hash",
            "provider_locality",
            name="uq_adventure_spine_confirmation_key",
        ),
    )
    op.create_index("ix_adventure_spine_confirmations_campaign_id", "adventure_spine_generation_confirmations", ["campaign_id"])
    op.create_index("ix_adventure_spine_confirmations_source_id", "adventure_spine_generation_confirmations", ["source_id"])
    op.create_index("ix_adventure_spine_confirmations_provider_profile_id", "adventure_spine_generation_confirmations", ["provider_profile_id"])


def downgrade() -> None:
    op.drop_index("ix_adventure_spine_confirmations_provider_profile_id", table_name="adventure_spine_generation_confirmations")
    op.drop_index("ix_adventure_spine_confirmations_source_id", table_name="adventure_spine_generation_confirmations")
    op.drop_index("ix_adventure_spine_confirmations_campaign_id", table_name="adventure_spine_generation_confirmations")
    op.drop_table("adventure_spine_generation_confirmations")
    op.drop_index("ix_adventure_spine_artifacts_stale", table_name="adventure_spine_artifacts")
    op.drop_index("ix_adventure_spine_artifacts_input_hash", table_name="adventure_spine_artifacts")
    op.drop_index("ix_adventure_spine_artifacts_provider_profile_id", table_name="adventure_spine_artifacts")
    op.drop_index("ix_adventure_spine_artifacts_llm_run_id", table_name="adventure_spine_artifacts")
    op.drop_index("ix_adventure_spine_artifacts_source_section_id", table_name="adventure_spine_artifacts")
    op.drop_index("ix_adventure_spine_artifacts_source_id", table_name="adventure_spine_artifacts")
    op.drop_index("ix_adventure_spine_artifacts_campaign_id", table_name="adventure_spine_artifacts")
    op.drop_table("adventure_spine_artifacts")

