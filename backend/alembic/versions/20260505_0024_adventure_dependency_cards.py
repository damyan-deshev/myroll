"""adventure dependency cards

Revision ID: 20260505_0024
Revises: 20260505_0023
Create Date: 2026-05-05
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260505_0024"
down_revision = "20260505_0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("adventure_spine_generation_confirmations") as batch_op:
        batch_op.drop_constraint("ck_adventure_spine_confirmations_task_family", type_="check")
        batch_op.create_check_constraint(
            "ck_adventure_spine_confirmations_task_family",
            "task_family in ('section_source_text', 'derived_rollup', 'dependency_suggestions')",
        )

    op.create_table(
        "adventure_dependency_generation_scopes",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("campaign_id", sa.String(), sa.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.String(), sa.ForeignKey("adventure_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("llm_run_id", sa.String(), sa.ForeignKey("llm_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provider_profile_id", sa.String(), sa.ForeignKey("llm_provider_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("generation_scope_key", sa.String(), nullable=False),
        sa.Column("scope_type", sa.String(), nullable=False),
        sa.Column("input_hash", sa.String(), nullable=False),
        sa.Column("provider_profile_hash", sa.String(), nullable=False),
        sa.Column("prompt_version", sa.String(), nullable=False),
        sa.Column("schema_version", sa.String(), nullable=False),
        sa.Column("run_status", sa.String(), nullable=False),
        sa.Column("zero_card_success", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("stale", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("superseded_at", sa.String(), nullable=True),
        sa.Column("safe_error_code", sa.String(), nullable=True),
        sa.Column("safe_error_message", sa.Text(), nullable=True),
        sa.Column("last_error_code", sa.String(), nullable=True),
        sa.Column("last_error_message", sa.Text(), nullable=True),
        sa.Column("last_failed_run_id", sa.String(), sa.ForeignKey("llm_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("coverage_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint("scope_type in ('group', 'module')", name="ck_adventure_dependency_scopes_type"),
        sa.CheckConstraint(
            "run_status in ('succeeded_with_cards', 'succeeded_zero_cards', 'failed')",
            name="ck_adventure_dependency_scopes_status",
        ),
    )
    op.create_index("ix_adventure_dependency_scopes_campaign_id", "adventure_dependency_generation_scopes", ["campaign_id"])
    op.create_index("ix_adventure_dependency_scopes_source_id", "adventure_dependency_generation_scopes", ["source_id"])
    op.create_index("ix_adventure_dependency_scopes_llm_run_id", "adventure_dependency_generation_scopes", ["llm_run_id"])
    op.create_index("ix_adventure_dependency_scopes_provider_profile_id", "adventure_dependency_generation_scopes", ["provider_profile_id"])
    op.create_index("ix_adventure_dependency_scopes_generation_scope_key", "adventure_dependency_generation_scopes", ["generation_scope_key"])
    op.create_index("ix_adventure_dependency_scopes_input_hash", "adventure_dependency_generation_scopes", ["input_hash"])
    op.create_index("ix_adventure_dependency_scopes_stale", "adventure_dependency_generation_scopes", ["stale"])
    op.create_index("ix_adventure_dependency_scopes_is_current", "adventure_dependency_generation_scopes", ["is_current"])
    op.create_index("ix_adventure_dependency_scopes_last_failed_run_id", "adventure_dependency_generation_scopes", ["last_failed_run_id"])
    op.create_index(
        "uq_adventure_dependency_scope_current",
        "adventure_dependency_generation_scopes",
        ["campaign_id", "source_id", "generation_scope_key"],
        unique=True,
        sqlite_where=sa.text("is_current = 1"),
    )

    op.create_table(
        "adventure_dependency_generation_inputs",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("campaign_id", sa.String(), sa.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.String(), sa.ForeignKey("adventure_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "generation_scope_id",
            sa.String(),
            sa.ForeignKey("adventure_dependency_generation_scopes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("input_artifact_id", sa.String(), sa.ForeignKey("adventure_spine_artifacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("input_scope_key", sa.String(), nullable=False),
        sa.Column("input_hash", sa.String(), nullable=True),
        sa.Column("input_kind", sa.String(), nullable=False),
        sa.Column("input_review_status", sa.String(), nullable=True),
        sa.Column("input_usability_state", sa.String(), nullable=False),
        sa.Column("input_coverage_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("input_order", sa.Integer(), nullable=False),
        sa.Column("included", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("omission_reason", sa.String(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.CheckConstraint("input_order >= 0", name="ck_adventure_dependency_inputs_order"),
    )
    op.create_index("ix_adventure_dependency_inputs_campaign_id", "adventure_dependency_generation_inputs", ["campaign_id"])
    op.create_index("ix_adventure_dependency_inputs_source_id", "adventure_dependency_generation_inputs", ["source_id"])
    op.create_index("ix_adventure_dependency_inputs_scope", "adventure_dependency_generation_inputs", ["generation_scope_id", "input_order"])
    op.create_index("ix_adventure_dependency_inputs_artifact", "adventure_dependency_generation_inputs", ["input_artifact_id"])
    op.create_index("ix_adventure_dependency_inputs_lookup", "adventure_dependency_generation_inputs", ["source_id", "input_scope_key"])

    op.create_table(
        "adventure_dependency_cards",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("campaign_id", sa.String(), sa.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.String(), sa.ForeignKey("adventure_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "generation_scope_id",
            sa.String(),
            sa.ForeignKey("adventure_dependency_generation_scopes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("llm_run_id", sa.String(), sa.ForeignKey("llm_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("fingerprint", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_current_suggestion", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("superseded_at", sa.String(), nullable=True),
        sa.Column("superseded_by_card_id", sa.String(), sa.ForeignKey("adventure_dependency_cards.id", ondelete="SET NULL"), nullable=True),
        sa.Column("prior_card_id", sa.String(), sa.ForeignKey("adventure_dependency_cards.id", ondelete="SET NULL"), nullable=True),
        sa.Column("related_reviewed_card_id", sa.String(), sa.ForeignKey("adventure_dependency_cards.id", ondelete="SET NULL"), nullable=True),
        sa.Column("review_status", sa.String(), nullable=False, server_default="suggested"),
        sa.Column("intent", sa.String(), nullable=False, server_default="unknown"),
        sa.Column("direction", sa.String(), nullable=False),
        sa.Column("suggested_impact", sa.String(), nullable=False),
        sa.Column("confidence", sa.String(), nullable=False, server_default="unknown"),
        sa.Column("stale", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("generation_scope_key", sa.String(), nullable=False),
        sa.Column("source_anchor_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("target_anchor_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("source_refs_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("gm_question", sa.Text(), nullable=True),
        sa.Column("warnings_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("reviewed_at", sa.String(), nullable=True),
        sa.Column("reviewed_by", sa.String(), nullable=True),
        sa.Column("quarantined_at", sa.String(), nullable=True),
        sa.Column("quarantined_by", sa.String(), nullable=True),
        sa.Column("dismissed_at", sa.String(), nullable=True),
        sa.Column("dismissed_by", sa.String(), nullable=True),
        sa.Column("audit_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint(
            "review_status in ('suggested', 'reviewed', 'quarantined', 'dismissed')",
            name="ck_adventure_dependency_cards_review_status",
        ),
        sa.CheckConstraint("intent in ('unknown', 'preserve', 'adapt', 'abandon', 'defer')", name="ck_adventure_dependency_cards_intent"),
        sa.CheckConstraint(
            "direction in ('seeds', 'enables', 'unlocks', 'foreshadows', 'constrains')",
            name="ck_adventure_dependency_cards_direction",
        ),
        sa.CheckConstraint(
            "suggested_impact in ('critical', 'important', 'optional', 'unknown')",
            name="ck_adventure_dependency_cards_impact",
        ),
        sa.CheckConstraint("confidence in ('low', 'medium', 'high', 'unknown')", name="ck_adventure_dependency_cards_confidence"),
        sa.UniqueConstraint("campaign_id", "source_id", "fingerprint", "version", name="uq_adventure_dependency_card_version"),
    )
    op.create_index("ix_adventure_dependency_cards_campaign_id", "adventure_dependency_cards", ["campaign_id"])
    op.create_index("ix_adventure_dependency_cards_source_id", "adventure_dependency_cards", ["source_id"])
    op.create_index("ix_adventure_dependency_cards_generation_scope_id", "adventure_dependency_cards", ["generation_scope_id"])
    op.create_index("ix_adventure_dependency_cards_llm_run_id", "adventure_dependency_cards", ["llm_run_id"])
    op.create_index("ix_adventure_dependency_cards_fingerprint", "adventure_dependency_cards", ["fingerprint"])
    op.create_index("ix_adventure_dependency_cards_is_current_suggestion", "adventure_dependency_cards", ["is_current_suggestion"])
    op.create_index("ix_adventure_dependency_cards_stale", "adventure_dependency_cards", ["stale"])
    op.create_index("ix_adventure_dependency_cards_generation_scope_key", "adventure_dependency_cards", ["generation_scope_key"])
    op.create_index(
        "uq_adventure_dependency_card_current_suggestion",
        "adventure_dependency_cards",
        ["campaign_id", "source_id", "fingerprint"],
        unique=True,
        sqlite_where=sa.text("is_current_suggestion = 1"),
    )


def downgrade() -> None:
    op.drop_index("uq_adventure_dependency_card_current_suggestion", table_name="adventure_dependency_cards")
    op.drop_index("ix_adventure_dependency_cards_generation_scope_key", table_name="adventure_dependency_cards")
    op.drop_index("ix_adventure_dependency_cards_stale", table_name="adventure_dependency_cards")
    op.drop_index("ix_adventure_dependency_cards_is_current_suggestion", table_name="adventure_dependency_cards")
    op.drop_index("ix_adventure_dependency_cards_fingerprint", table_name="adventure_dependency_cards")
    op.drop_index("ix_adventure_dependency_cards_llm_run_id", table_name="adventure_dependency_cards")
    op.drop_index("ix_adventure_dependency_cards_generation_scope_id", table_name="adventure_dependency_cards")
    op.drop_index("ix_adventure_dependency_cards_source_id", table_name="adventure_dependency_cards")
    op.drop_index("ix_adventure_dependency_cards_campaign_id", table_name="adventure_dependency_cards")
    op.drop_table("adventure_dependency_cards")

    op.drop_index("ix_adventure_dependency_inputs_lookup", table_name="adventure_dependency_generation_inputs")
    op.drop_index("ix_adventure_dependency_inputs_artifact", table_name="adventure_dependency_generation_inputs")
    op.drop_index("ix_adventure_dependency_inputs_scope", table_name="adventure_dependency_generation_inputs")
    op.drop_index("ix_adventure_dependency_inputs_source_id", table_name="adventure_dependency_generation_inputs")
    op.drop_index("ix_adventure_dependency_inputs_campaign_id", table_name="adventure_dependency_generation_inputs")
    op.drop_table("adventure_dependency_generation_inputs")

    op.drop_index("uq_adventure_dependency_scope_current", table_name="adventure_dependency_generation_scopes")
    op.drop_index("ix_adventure_dependency_scopes_last_failed_run_id", table_name="adventure_dependency_generation_scopes")
    op.drop_index("ix_adventure_dependency_scopes_is_current", table_name="adventure_dependency_generation_scopes")
    op.drop_index("ix_adventure_dependency_scopes_stale", table_name="adventure_dependency_generation_scopes")
    op.drop_index("ix_adventure_dependency_scopes_input_hash", table_name="adventure_dependency_generation_scopes")
    op.drop_index("ix_adventure_dependency_scopes_generation_scope_key", table_name="adventure_dependency_generation_scopes")
    op.drop_index("ix_adventure_dependency_scopes_provider_profile_id", table_name="adventure_dependency_generation_scopes")
    op.drop_index("ix_adventure_dependency_scopes_llm_run_id", table_name="adventure_dependency_generation_scopes")
    op.drop_index("ix_adventure_dependency_scopes_source_id", table_name="adventure_dependency_generation_scopes")
    op.drop_index("ix_adventure_dependency_scopes_campaign_id", table_name="adventure_dependency_generation_scopes")
    op.drop_table("adventure_dependency_generation_scopes")

    with op.batch_alter_table("adventure_spine_generation_confirmations") as batch_op:
        batch_op.drop_constraint("ck_adventure_spine_confirmations_task_family", type_="check")
        batch_op.create_check_constraint(
            "ck_adventure_spine_confirmations_task_family",
            "task_family in ('section_source_text', 'derived_rollup')",
        )
