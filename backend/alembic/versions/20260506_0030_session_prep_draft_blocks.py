"""session prep draft blocks

Revision ID: 20260506_0030
Revises: 20260506_0029
Create Date: 2026-05-06
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260506_0030"
down_revision = "20260506_0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "session_prep_draft_generation_runs",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("campaign_id", sa.String(), nullable=False),
        sa.Column("source_id", sa.String(), nullable=False),
        sa.Column("session_id", sa.String(), nullable=True),
        sa.Column("scene_id", sa.String(), nullable=True),
        sa.Column("merged_packet_id", sa.String(), nullable=False),
        sa.Column("llm_run_id", sa.String(), nullable=True),
        sa.Column("provider_profile_id", sa.String(), nullable=True),
        sa.Column("merged_packet_hash", sa.String(), nullable=False),
        sa.Column("provider_view_schema_version", sa.String(), nullable=False),
        sa.Column("provider_view_policy_version", sa.String(), nullable=False),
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
        sa.CheckConstraint("status in ('running', 'succeeded', 'failed')", name="ck_session_prep_draft_generation_runs_status"),
        sa.CheckConstraint("provider_locality in ('local', 'remote')", name="ck_session_prep_draft_generation_runs_provider_locality"),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaigns.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["adventure_sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["scene_id"], ["scenes.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["merged_packet_id"], ["prep_merged_context_packets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["llm_run_id"], ["llm_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["provider_profile_id"], ["llm_provider_profiles.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in (
        "campaign_id",
        "source_id",
        "session_id",
        "scene_id",
        "merged_packet_id",
        "llm_run_id",
        "provider_profile_id",
        "merged_packet_hash",
        "provider_payload_hash",
        "rendered_prompt_hash",
        "provider_profile_hash",
        "status",
    ):
        op.create_index(f"ix_session_prep_draft_generation_runs_{column}", "session_prep_draft_generation_runs", [column])
    op.create_index(
        "ix_session_prep_draft_generation_runs_campaign_source",
        "session_prep_draft_generation_runs",
        ["campaign_id", "source_id", "created_at"],
    )
    op.create_index(
        "ix_session_prep_draft_generation_runs_packet_status",
        "session_prep_draft_generation_runs",
        ["merged_packet_id", "status"],
    )
    op.create_index(
        "uq_session_prep_draft_generation_running",
        "session_prep_draft_generation_runs",
        ["merged_packet_id", "provider_profile_hash", "schema_version"],
        unique=True,
        sqlite_where=sa.text("status = 'running'"),
    )

    op.create_table(
        "session_prep_draft_provider_confirmations",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("campaign_id", sa.String(), nullable=False),
        sa.Column("source_id", sa.String(), nullable=False),
        sa.Column("provider_profile_id", sa.String(), nullable=True),
        sa.Column("provider_payload_hash", sa.String(), nullable=False),
        sa.Column("provider_profile_hash", sa.String(), nullable=False),
        sa.Column("provider_locality", sa.String(), nullable=False),
        sa.Column("task_family", sa.String(), nullable=False, server_default="session_prep_draft_from_merged_packet"),
        sa.Column("confirmed_by", sa.String(), nullable=True),
        sa.Column("confirmed_at", sa.String(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.CheckConstraint("provider_locality in ('local', 'remote')", name="ck_session_prep_draft_confirmations_provider_locality"),
        sa.CheckConstraint("task_family in ('session_prep_draft_from_merged_packet')", name="ck_session_prep_draft_confirmations_task_family"),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaigns.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["adventure_sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["provider_profile_id"], ["llm_provider_profiles.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "campaign_id",
            "source_id",
            "provider_payload_hash",
            "provider_profile_hash",
            "provider_locality",
            "task_family",
            name="uq_session_prep_draft_confirmations_key",
        ),
    )
    for column in ("campaign_id", "source_id", "provider_profile_id", "provider_payload_hash", "provider_profile_hash"):
        op.create_index(f"ix_session_prep_draft_provider_confirmations_{column}", "session_prep_draft_provider_confirmations", [column])
    op.create_index(
        "ix_session_prep_draft_confirmations_campaign_source",
        "session_prep_draft_provider_confirmations",
        ["campaign_id", "source_id"],
    )

    op.create_table(
        "session_prep_draft_packets",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("campaign_id", sa.String(), nullable=False),
        sa.Column("source_id", sa.String(), nullable=False),
        sa.Column("session_id", sa.String(), nullable=True),
        sa.Column("scene_id", sa.String(), nullable=True),
        sa.Column("merged_packet_id", sa.String(), nullable=False),
        sa.Column("generation_run_id", sa.String(), nullable=True),
        sa.Column("llm_run_id", sa.String(), nullable=True),
        sa.Column("provider_profile_id", sa.String(), nullable=True),
        sa.Column("merged_packet_hash", sa.String(), nullable=False),
        sa.Column("provider_profile_hash", sa.String(), nullable=False),
        sa.Column("provider_payload_hash", sa.String(), nullable=False),
        sa.Column("rendered_prompt_hash", sa.String(), nullable=False),
        sa.Column("prompt_version", sa.String(), nullable=False),
        sa.Column("schema_version", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="draft"),
        sa.Column("normalization_warnings_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("redacted", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("redacted_at", sa.String(), nullable=True),
        sa.Column("redaction_reasons_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("created_by", sa.String(), nullable=True),
        sa.Column("updated_by", sa.String(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint("status in ('draft', 'discarded')", name="ck_session_prep_draft_packets_status"),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaigns.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["adventure_sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["scene_id"], ["scenes.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["merged_packet_id"], ["prep_merged_context_packets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["generation_run_id"], ["session_prep_draft_generation_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["llm_run_id"], ["llm_runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["provider_profile_id"], ["llm_provider_profiles.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in (
        "campaign_id",
        "source_id",
        "session_id",
        "scene_id",
        "merged_packet_id",
        "generation_run_id",
        "llm_run_id",
        "provider_profile_id",
        "merged_packet_hash",
        "provider_profile_hash",
        "provider_payload_hash",
        "rendered_prompt_hash",
        "status",
        "redacted",
    ):
        op.create_index(f"ix_session_prep_draft_packets_{column}", "session_prep_draft_packets", [column])
    op.create_index("ix_session_prep_draft_packets_packet_status", "session_prep_draft_packets", ["merged_packet_id", "status"])
    op.create_index("ix_session_prep_draft_packets_campaign_source", "session_prep_draft_packets", ["campaign_id", "source_id", "created_at"])

    op.create_table(
        "session_prep_draft_blocks",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("draft_id", sa.String(), nullable=False),
        sa.Column("campaign_id", sa.String(), nullable=False),
        sa.Column("source_id", sa.String(), nullable=False),
        sa.Column("session_id", sa.String(), nullable=True),
        sa.Column("scene_id", sa.String(), nullable=True),
        sa.Column("block_order", sa.Integer(), nullable=False),
        sa.Column("block_type", sa.String(), nullable=False),
        sa.Column("stance", sa.String(), nullable=False),
        sa.Column("generated_title", sa.Text(), nullable=False),
        sa.Column("generated_body_markdown", sa.Text(), nullable=False),
        sa.Column("current_title", sa.Text(), nullable=False),
        sa.Column("current_body_markdown", sa.Text(), nullable=False),
        sa.Column("merged_packet_item_ids_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("used_authority_labels_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("authority_notes_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("source_refs_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("warnings_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("raw_provider_fields_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(), nullable=False, server_default="draft"),
        sa.Column("edit_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("edited_by", sa.String(), nullable=True),
        sa.Column("edited_at", sa.String(), nullable=True),
        sa.Column("dismissed_by", sa.String(), nullable=True),
        sa.Column("dismissed_at", sa.String(), nullable=True),
        sa.Column("audit_reason", sa.Text(), nullable=True),
        sa.Column("redacted", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("redacted_at", sa.String(), nullable=True),
        sa.Column("redaction_reasons_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint("status in ('draft', 'dismissed')", name="ck_session_prep_draft_blocks_status"),
        sa.CheckConstraint(
            "block_type in ('session_overview', 'strong_start', 'scene_prep', 'npc_or_faction_focus', 'canon_reminder', 'recap_reminder', 'adventure_expectation', 'planning_option', 'dependency_warning', 'conflict_or_review_warning', 'gm_question')",
            name="ck_session_prep_draft_blocks_type",
        ),
        sa.CheckConstraint(
            "stance in ('prep_overview', 'prep_opening', 'prep_scene', 'prep_focus', 'campaign_truth_reminder', 'reviewed_summary_reminder', 'adventure_expectation', 'planning_option', 'review_warning', 'gm_question')",
            name="ck_session_prep_draft_blocks_stance",
        ),
        sa.ForeignKeyConstraint(["draft_id"], ["session_prep_draft_packets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaigns.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["adventure_sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["scene_id"], ["scenes.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("draft_id", "campaign_id", "source_id", "session_id", "scene_id", "block_type", "status", "redacted"):
        op.create_index(f"ix_session_prep_draft_blocks_{column}", "session_prep_draft_blocks", [column])
    op.create_index("ix_session_prep_draft_blocks_draft_order", "session_prep_draft_blocks", ["draft_id", "block_order"])
    op.create_index("ix_session_prep_draft_blocks_campaign_source", "session_prep_draft_blocks", ["campaign_id", "source_id"])


def downgrade() -> None:
    for name in (
        "ix_session_prep_draft_blocks_campaign_source",
        "ix_session_prep_draft_blocks_draft_order",
        "ix_session_prep_draft_blocks_redacted",
        "ix_session_prep_draft_blocks_status",
        "ix_session_prep_draft_blocks_block_type",
        "ix_session_prep_draft_blocks_scene_id",
        "ix_session_prep_draft_blocks_session_id",
        "ix_session_prep_draft_blocks_source_id",
        "ix_session_prep_draft_blocks_campaign_id",
        "ix_session_prep_draft_blocks_draft_id",
    ):
        op.drop_index(name, table_name="session_prep_draft_blocks")
    op.drop_table("session_prep_draft_blocks")

    for name in (
        "ix_session_prep_draft_packets_campaign_source",
        "ix_session_prep_draft_packets_packet_status",
        "ix_session_prep_draft_packets_redacted",
        "ix_session_prep_draft_packets_status",
        "ix_session_prep_draft_packets_rendered_prompt_hash",
        "ix_session_prep_draft_packets_provider_payload_hash",
        "ix_session_prep_draft_packets_provider_profile_hash",
        "ix_session_prep_draft_packets_merged_packet_hash",
        "ix_session_prep_draft_packets_provider_profile_id",
        "ix_session_prep_draft_packets_llm_run_id",
        "ix_session_prep_draft_packets_generation_run_id",
        "ix_session_prep_draft_packets_merged_packet_id",
        "ix_session_prep_draft_packets_scene_id",
        "ix_session_prep_draft_packets_session_id",
        "ix_session_prep_draft_packets_source_id",
        "ix_session_prep_draft_packets_campaign_id",
    ):
        op.drop_index(name, table_name="session_prep_draft_packets")
    op.drop_table("session_prep_draft_packets")

    for name in (
        "ix_session_prep_draft_confirmations_campaign_source",
        "ix_session_prep_draft_provider_confirmations_provider_profile_hash",
        "ix_session_prep_draft_provider_confirmations_provider_payload_hash",
        "ix_session_prep_draft_provider_confirmations_provider_profile_id",
        "ix_session_prep_draft_provider_confirmations_source_id",
        "ix_session_prep_draft_provider_confirmations_campaign_id",
    ):
        op.drop_index(name, table_name="session_prep_draft_provider_confirmations")
    op.drop_table("session_prep_draft_provider_confirmations")

    for name in (
        "uq_session_prep_draft_generation_running",
        "ix_session_prep_draft_generation_runs_packet_status",
        "ix_session_prep_draft_generation_runs_campaign_source",
        "ix_session_prep_draft_generation_runs_status",
        "ix_session_prep_draft_generation_runs_provider_profile_hash",
        "ix_session_prep_draft_generation_runs_rendered_prompt_hash",
        "ix_session_prep_draft_generation_runs_provider_payload_hash",
        "ix_session_prep_draft_generation_runs_merged_packet_hash",
        "ix_session_prep_draft_generation_runs_provider_profile_id",
        "ix_session_prep_draft_generation_runs_llm_run_id",
        "ix_session_prep_draft_generation_runs_merged_packet_id",
        "ix_session_prep_draft_generation_runs_scene_id",
        "ix_session_prep_draft_generation_runs_session_id",
        "ix_session_prep_draft_generation_runs_source_id",
        "ix_session_prep_draft_generation_runs_campaign_id",
    ):
        op.drop_index(name, table_name="session_prep_draft_generation_runs")
    op.drop_table("session_prep_draft_generation_runs")
