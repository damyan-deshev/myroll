"""Adventure prep draft blocks.

Revision ID: 20260506_0027
Revises: 20260506_0026
Create Date: 2026-05-06
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260506_0027"
down_revision = "20260506_0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "prep_draft_generation_runs",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("campaign_id", sa.String(), sa.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.String(), sa.ForeignKey("adventure_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("packet_id", sa.String(), sa.ForeignKey("prep_context_packets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("llm_run_id", sa.String(), sa.ForeignKey("llm_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provider_profile_id", sa.String(), sa.ForeignKey("llm_provider_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("packet_hash", sa.String(), nullable=False),
        sa.Column("provider_view_schema_version", sa.String(), nullable=False),
        sa.Column("provider_payload_hash", sa.String(), nullable=False),
        sa.Column("rendered_prompt_hash", sa.String(), nullable=False),
        sa.Column("prompt_version", sa.String(), nullable=False),
        sa.Column("schema_version", sa.String(), nullable=False),
        sa.Column("provider_profile_hash", sa.String(), nullable=False),
        sa.Column("provider_locality", sa.String(), nullable=False),
        sa.Column("generation_params_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(), nullable=False, server_default="running"),
        sa.Column("safe_error_code", sa.String(), nullable=True),
        sa.Column("safe_error_message", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(), nullable=True),
        sa.Column("updated_by", sa.String(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint("status in ('running', 'succeeded', 'failed')", name="ck_prep_draft_generation_runs_status"),
        sa.CheckConstraint("provider_locality in ('local', 'remote')", name="ck_prep_draft_generation_runs_provider_locality"),
    )
    op.create_index("ix_prep_draft_generation_runs_campaign_id", "prep_draft_generation_runs", ["campaign_id"])
    op.create_index("ix_prep_draft_generation_runs_source_id", "prep_draft_generation_runs", ["source_id"])
    op.create_index("ix_prep_draft_generation_runs_packet_id", "prep_draft_generation_runs", ["packet_id"])
    op.create_index("ix_prep_draft_generation_runs_llm_run_id", "prep_draft_generation_runs", ["llm_run_id"])
    op.create_index("ix_prep_draft_generation_runs_provider_profile_id", "prep_draft_generation_runs", ["provider_profile_id"])
    op.create_index("ix_prep_draft_generation_runs_packet_hash", "prep_draft_generation_runs", ["packet_hash"])
    op.create_index("ix_prep_draft_generation_runs_provider_payload_hash", "prep_draft_generation_runs", ["provider_payload_hash"])
    op.create_index("ix_prep_draft_generation_runs_rendered_prompt_hash", "prep_draft_generation_runs", ["rendered_prompt_hash"])
    op.create_index("ix_prep_draft_generation_runs_provider_profile_hash", "prep_draft_generation_runs", ["provider_profile_hash"])
    op.create_index("ix_prep_draft_generation_runs_status", "prep_draft_generation_runs", ["status"])
    op.create_index(
        "ix_prep_draft_generation_runs_campaign_source",
        "prep_draft_generation_runs",
        ["campaign_id", "source_id", "created_at"],
    )
    op.create_index(
        "ix_prep_draft_generation_runs_packet_status",
        "prep_draft_generation_runs",
        ["packet_id", "status"],
    )
    op.create_index(
        "uq_prep_draft_generation_running",
        "prep_draft_generation_runs",
        ["packet_id", "provider_profile_hash", "schema_version"],
        unique=True,
        sqlite_where=sa.text("status = 'running'"),
    )

    op.create_table(
        "prep_draft_provider_confirmations",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("campaign_id", sa.String(), sa.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.String(), sa.ForeignKey("adventure_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider_profile_id", sa.String(), sa.ForeignKey("llm_provider_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("packet_hash", sa.String(), nullable=False),
        sa.Column("provider_profile_hash", sa.String(), nullable=False),
        sa.Column("provider_locality", sa.String(), nullable=False),
        sa.Column("task_family", sa.String(), nullable=False, server_default="prep_draft_from_packet"),
        sa.Column("confirmed_by", sa.String(), nullable=True),
        sa.Column("confirmed_at", sa.String(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.CheckConstraint("provider_locality in ('local', 'remote')", name="ck_prep_draft_confirmations_provider_locality"),
        sa.CheckConstraint("task_family in ('prep_draft_from_packet')", name="ck_prep_draft_confirmations_task_family"),
        sa.UniqueConstraint(
            "campaign_id",
            "source_id",
            "packet_hash",
            "provider_profile_hash",
            "provider_locality",
            "task_family",
            name="uq_prep_draft_confirmations_key",
        ),
    )
    op.create_index("ix_prep_draft_confirmations_campaign_id", "prep_draft_provider_confirmations", ["campaign_id"])
    op.create_index("ix_prep_draft_confirmations_source_id", "prep_draft_provider_confirmations", ["source_id"])
    op.create_index("ix_prep_draft_confirmations_provider_profile_id", "prep_draft_provider_confirmations", ["provider_profile_id"])
    op.create_index("ix_prep_draft_confirmations_packet_hash", "prep_draft_provider_confirmations", ["packet_hash"])
    op.create_index("ix_prep_draft_confirmations_provider_profile_hash", "prep_draft_provider_confirmations", ["provider_profile_hash"])
    op.create_index(
        "ix_prep_draft_confirmations_campaign_source",
        "prep_draft_provider_confirmations",
        ["campaign_id", "source_id"],
    )

    op.create_table(
        "prep_draft_packets",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("campaign_id", sa.String(), sa.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.String(), sa.ForeignKey("adventure_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("packet_id", sa.String(), sa.ForeignKey("prep_context_packets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("generation_run_id", sa.String(), sa.ForeignKey("prep_draft_generation_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("llm_run_id", sa.String(), sa.ForeignKey("llm_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provider_profile_id", sa.String(), sa.ForeignKey("llm_provider_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("packet_hash", sa.String(), nullable=False),
        sa.Column("provider_profile_hash", sa.String(), nullable=False),
        sa.Column("provider_payload_hash", sa.String(), nullable=False),
        sa.Column("rendered_prompt_hash", sa.String(), nullable=False),
        sa.Column("prompt_version", sa.String(), nullable=False),
        sa.Column("schema_version", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="draft"),
        sa.Column("normalization_warnings_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("created_by", sa.String(), nullable=True),
        sa.Column("updated_by", sa.String(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint("status in ('draft', 'discarded')", name="ck_prep_draft_packets_status"),
    )
    op.create_index("ix_prep_draft_packets_campaign_id", "prep_draft_packets", ["campaign_id"])
    op.create_index("ix_prep_draft_packets_source_id", "prep_draft_packets", ["source_id"])
    op.create_index("ix_prep_draft_packets_packet_id", "prep_draft_packets", ["packet_id"])
    op.create_index("ix_prep_draft_packets_generation_run_id", "prep_draft_packets", ["generation_run_id"])
    op.create_index("ix_prep_draft_packets_llm_run_id", "prep_draft_packets", ["llm_run_id"])
    op.create_index("ix_prep_draft_packets_provider_profile_id", "prep_draft_packets", ["provider_profile_id"])
    op.create_index("ix_prep_draft_packets_packet_hash", "prep_draft_packets", ["packet_hash"])
    op.create_index("ix_prep_draft_packets_provider_profile_hash", "prep_draft_packets", ["provider_profile_hash"])
    op.create_index("ix_prep_draft_packets_provider_payload_hash", "prep_draft_packets", ["provider_payload_hash"])
    op.create_index("ix_prep_draft_packets_rendered_prompt_hash", "prep_draft_packets", ["rendered_prompt_hash"])
    op.create_index("ix_prep_draft_packets_status", "prep_draft_packets", ["status"])
    op.create_index("ix_prep_draft_packets_packet_status", "prep_draft_packets", ["packet_id", "status"])
    op.create_index("ix_prep_draft_packets_campaign_source", "prep_draft_packets", ["campaign_id", "source_id", "created_at"])

    op.create_table(
        "prep_draft_blocks",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("draft_id", sa.String(), sa.ForeignKey("prep_draft_packets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("campaign_id", sa.String(), sa.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.String(), sa.ForeignKey("adventure_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("block_order", sa.Integer(), nullable=False),
        sa.Column("block_type", sa.String(), nullable=False),
        sa.Column("stance", sa.String(), nullable=False),
        sa.Column("generated_title", sa.Text(), nullable=False),
        sa.Column("generated_body_markdown", sa.Text(), nullable=False),
        sa.Column("current_title", sa.Text(), nullable=False),
        sa.Column("current_body_markdown", sa.Text(), nullable=False),
        sa.Column("packet_item_ids_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("source_refs_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("warnings_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("status", sa.String(), nullable=False, server_default="draft"),
        sa.Column("edit_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("edited_by", sa.String(), nullable=True),
        sa.Column("edited_at", sa.String(), nullable=True),
        sa.Column("dismissed_by", sa.String(), nullable=True),
        sa.Column("dismissed_at", sa.String(), nullable=True),
        sa.Column("audit_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint("status in ('draft', 'dismissed')", name="ck_prep_draft_blocks_status"),
        sa.CheckConstraint(
            "block_type in ('adventure_as_written', 'blocked_review_note', 'dependency_warning', 'foreshadowing_opportunity', 'gm_question', 'speculative_prep')",
            name="ck_prep_draft_blocks_type",
        ),
        sa.CheckConstraint(
            "stance in ('adventure_expectation', 'review_warning', 'possible_prep_idea', 'gm_question')",
            name="ck_prep_draft_blocks_stance",
        ),
    )
    op.create_index("ix_prep_draft_blocks_draft_id", "prep_draft_blocks", ["draft_id"])
    op.create_index("ix_prep_draft_blocks_campaign_id", "prep_draft_blocks", ["campaign_id"])
    op.create_index("ix_prep_draft_blocks_source_id", "prep_draft_blocks", ["source_id"])
    op.create_index("ix_prep_draft_blocks_block_type", "prep_draft_blocks", ["block_type"])
    op.create_index("ix_prep_draft_blocks_status", "prep_draft_blocks", ["status"])
    op.create_index("ix_prep_draft_blocks_draft_order", "prep_draft_blocks", ["draft_id", "block_order"])
    op.create_index("ix_prep_draft_blocks_campaign_source", "prep_draft_blocks", ["campaign_id", "source_id"])


def downgrade() -> None:
    op.drop_index("ix_prep_draft_blocks_campaign_source", table_name="prep_draft_blocks")
    op.drop_index("ix_prep_draft_blocks_draft_order", table_name="prep_draft_blocks")
    op.drop_index("ix_prep_draft_blocks_status", table_name="prep_draft_blocks")
    op.drop_index("ix_prep_draft_blocks_block_type", table_name="prep_draft_blocks")
    op.drop_index("ix_prep_draft_blocks_source_id", table_name="prep_draft_blocks")
    op.drop_index("ix_prep_draft_blocks_campaign_id", table_name="prep_draft_blocks")
    op.drop_index("ix_prep_draft_blocks_draft_id", table_name="prep_draft_blocks")
    op.drop_table("prep_draft_blocks")

    op.drop_index("ix_prep_draft_packets_campaign_source", table_name="prep_draft_packets")
    op.drop_index("ix_prep_draft_packets_packet_status", table_name="prep_draft_packets")
    op.drop_index("ix_prep_draft_packets_status", table_name="prep_draft_packets")
    op.drop_index("ix_prep_draft_packets_rendered_prompt_hash", table_name="prep_draft_packets")
    op.drop_index("ix_prep_draft_packets_provider_payload_hash", table_name="prep_draft_packets")
    op.drop_index("ix_prep_draft_packets_provider_profile_hash", table_name="prep_draft_packets")
    op.drop_index("ix_prep_draft_packets_packet_hash", table_name="prep_draft_packets")
    op.drop_index("ix_prep_draft_packets_provider_profile_id", table_name="prep_draft_packets")
    op.drop_index("ix_prep_draft_packets_llm_run_id", table_name="prep_draft_packets")
    op.drop_index("ix_prep_draft_packets_generation_run_id", table_name="prep_draft_packets")
    op.drop_index("ix_prep_draft_packets_packet_id", table_name="prep_draft_packets")
    op.drop_index("ix_prep_draft_packets_source_id", table_name="prep_draft_packets")
    op.drop_index("ix_prep_draft_packets_campaign_id", table_name="prep_draft_packets")
    op.drop_table("prep_draft_packets")

    op.drop_index("ix_prep_draft_confirmations_campaign_source", table_name="prep_draft_provider_confirmations")
    op.drop_index("ix_prep_draft_confirmations_provider_profile_hash", table_name="prep_draft_provider_confirmations")
    op.drop_index("ix_prep_draft_confirmations_packet_hash", table_name="prep_draft_provider_confirmations")
    op.drop_index("ix_prep_draft_confirmations_provider_profile_id", table_name="prep_draft_provider_confirmations")
    op.drop_index("ix_prep_draft_confirmations_source_id", table_name="prep_draft_provider_confirmations")
    op.drop_index("ix_prep_draft_confirmations_campaign_id", table_name="prep_draft_provider_confirmations")
    op.drop_table("prep_draft_provider_confirmations")

    op.drop_index("uq_prep_draft_generation_running", table_name="prep_draft_generation_runs")
    op.drop_index("ix_prep_draft_generation_runs_packet_status", table_name="prep_draft_generation_runs")
    op.drop_index("ix_prep_draft_generation_runs_campaign_source", table_name="prep_draft_generation_runs")
    op.drop_index("ix_prep_draft_generation_runs_status", table_name="prep_draft_generation_runs")
    op.drop_index("ix_prep_draft_generation_runs_provider_profile_hash", table_name="prep_draft_generation_runs")
    op.drop_index("ix_prep_draft_generation_runs_rendered_prompt_hash", table_name="prep_draft_generation_runs")
    op.drop_index("ix_prep_draft_generation_runs_provider_payload_hash", table_name="prep_draft_generation_runs")
    op.drop_index("ix_prep_draft_generation_runs_packet_hash", table_name="prep_draft_generation_runs")
    op.drop_index("ix_prep_draft_generation_runs_provider_profile_id", table_name="prep_draft_generation_runs")
    op.drop_index("ix_prep_draft_generation_runs_llm_run_id", table_name="prep_draft_generation_runs")
    op.drop_index("ix_prep_draft_generation_runs_packet_id", table_name="prep_draft_generation_runs")
    op.drop_index("ix_prep_draft_generation_runs_source_id", table_name="prep_draft_generation_runs")
    op.drop_index("ix_prep_draft_generation_runs_campaign_id", table_name="prep_draft_generation_runs")
    op.drop_table("prep_draft_generation_runs")
