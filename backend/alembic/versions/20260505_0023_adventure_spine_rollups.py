"""adventure spine rollups

Revision ID: 20260505_0023
Revises: 20260505_0022
Create Date: 2026-05-05
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260505_0023"
down_revision = "20260505_0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("adventure_spine_artifacts") as batch_op:
        batch_op.add_column(sa.Column("artifact_scope_key", sa.String(), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.true()))
        batch_op.add_column(sa.Column("superseded_at", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("last_error_code", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("last_error_message", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("last_failed_run_id", sa.String(), nullable=True))
        batch_op.drop_constraint("ck_adventure_spine_artifacts_kind", type_="check")
        batch_op.drop_constraint("ck_adventure_spine_artifacts_review_status", type_="check")
        batch_op.create_check_constraint(
            "ck_adventure_spine_artifacts_kind",
            "artifact_kind in ('section_summary', 'chapter_summary', 'part_summary', 'module_spine')",
        )
        batch_op.create_check_constraint(
            "ck_adventure_spine_artifacts_review_status",
            "review_status in ('generated', 'reviewed', 'quarantined', 'failed')",
        )
        batch_op.create_foreign_key(
            "fk_adventure_spine_artifacts_last_failed_run_id_llm_runs",
            "llm_runs",
            ["last_failed_run_id"],
            ["id"],
            ondelete="SET NULL",
        )

    op.execute(
        """
        UPDATE adventure_spine_artifacts
        SET artifact_scope_key =
            CASE
                WHEN artifact_kind = 'section_summary' AND source_section_id IS NOT NULL
                    THEN 'section:' || source_section_id
                WHEN artifact_kind = 'module_spine'
                    THEN 'module'
                ELSE artifact_kind || ':' || id
            END,
            is_current = 1
        """
    )
    op.create_index("ix_adventure_spine_artifacts_artifact_scope_key", "adventure_spine_artifacts", ["artifact_scope_key"])
    op.create_index("ix_adventure_spine_artifacts_is_current", "adventure_spine_artifacts", ["is_current"])
    op.create_index("ix_adventure_spine_artifacts_last_failed_run_id", "adventure_spine_artifacts", ["last_failed_run_id"])
    op.create_index(
        "uq_adventure_spine_artifact_current_scope",
        "adventure_spine_artifacts",
        ["campaign_id", "source_id", "artifact_kind", "artifact_scope_key"],
        unique=True,
        sqlite_where=sa.text("is_current = 1"),
    )

    op.create_table(
        "adventure_spine_artifact_inputs",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("campaign_id", sa.String(), sa.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.String(), sa.ForeignKey("adventure_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "parent_artifact_id",
            sa.String(),
            sa.ForeignKey("adventure_spine_artifacts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "input_artifact_id",
            sa.String(),
            sa.ForeignKey("adventure_spine_artifacts.id", ondelete="SET NULL"),
            nullable=True,
        ),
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
        sa.CheckConstraint("input_order >= 0", name="ck_adventure_spine_inputs_order"),
    )
    op.create_index("ix_adventure_spine_artifact_inputs_campaign_id", "adventure_spine_artifact_inputs", ["campaign_id"])
    op.create_index("ix_adventure_spine_artifact_inputs_source_id", "adventure_spine_artifact_inputs", ["source_id"])
    op.create_index(
        "ix_adventure_spine_inputs_parent",
        "adventure_spine_artifact_inputs",
        ["parent_artifact_id", "input_order"],
    )
    op.create_index(
        "ix_adventure_spine_inputs_input_artifact",
        "adventure_spine_artifact_inputs",
        ["input_artifact_id"],
    )
    op.create_index(
        "ix_adventure_spine_inputs_scope",
        "adventure_spine_artifact_inputs",
        ["source_id", "input_scope_key"],
    )

    with op.batch_alter_table("adventure_spine_generation_confirmations") as batch_op:
        batch_op.add_column(sa.Column("task_family", sa.String(), nullable=False, server_default="section_source_text"))
        batch_op.drop_constraint("uq_adventure_spine_confirmation_key", type_="unique")
        batch_op.create_check_constraint(
            "ck_adventure_spine_confirmations_task_family",
            "task_family in ('section_source_text', 'derived_rollup')",
        )
        batch_op.create_unique_constraint(
            "uq_adventure_spine_confirmation_key",
            ["campaign_id", "source_id", "provider_profile_hash", "provider_locality", "task_family"],
        )


def downgrade() -> None:
    with op.batch_alter_table("adventure_spine_generation_confirmations") as batch_op:
        batch_op.drop_constraint("uq_adventure_spine_confirmation_key", type_="unique")
        batch_op.drop_constraint("ck_adventure_spine_confirmations_task_family", type_="check")
        batch_op.create_unique_constraint(
            "uq_adventure_spine_confirmation_key",
            ["campaign_id", "source_id", "provider_profile_hash", "provider_locality"],
        )
        batch_op.drop_column("task_family")

    op.drop_index("ix_adventure_spine_inputs_scope", table_name="adventure_spine_artifact_inputs")
    op.drop_index("ix_adventure_spine_inputs_input_artifact", table_name="adventure_spine_artifact_inputs")
    op.drop_index("ix_adventure_spine_inputs_parent", table_name="adventure_spine_artifact_inputs")
    op.drop_index("ix_adventure_spine_artifact_inputs_source_id", table_name="adventure_spine_artifact_inputs")
    op.drop_index("ix_adventure_spine_artifact_inputs_campaign_id", table_name="adventure_spine_artifact_inputs")
    op.drop_table("adventure_spine_artifact_inputs")

    op.drop_index("uq_adventure_spine_artifact_current_scope", table_name="adventure_spine_artifacts")
    op.drop_index("ix_adventure_spine_artifacts_last_failed_run_id", table_name="adventure_spine_artifacts")
    op.drop_index("ix_adventure_spine_artifacts_is_current", table_name="adventure_spine_artifacts")
    op.drop_index("ix_adventure_spine_artifacts_artifact_scope_key", table_name="adventure_spine_artifacts")
    with op.batch_alter_table("adventure_spine_artifacts") as batch_op:
        batch_op.drop_constraint("fk_adventure_spine_artifacts_last_failed_run_id_llm_runs", type_="foreignkey")
        batch_op.drop_constraint("ck_adventure_spine_artifacts_kind", type_="check")
        batch_op.drop_constraint("ck_adventure_spine_artifacts_review_status", type_="check")
        batch_op.create_check_constraint(
            "ck_adventure_spine_artifacts_kind",
            "artifact_kind in ('section_summary', 'chapter_summary', 'module_spine')",
        )
        batch_op.create_check_constraint(
            "ck_adventure_spine_artifacts_review_status",
            "review_status in ('generated', 'reviewed', 'quarantined')",
        )
        batch_op.drop_column("last_failed_run_id")
        batch_op.drop_column("last_error_message")
        batch_op.drop_column("last_error_code")
        batch_op.drop_column("superseded_at")
        batch_op.drop_column("is_current")
        batch_op.drop_column("artifact_scope_key")
