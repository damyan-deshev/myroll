"""Adventure progress cursor and eligibility window.

Revision ID: 20260505_0025
Revises: 20260505_0024
Create Date: 2026-05-05
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260505_0025"
down_revision = "20260505_0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "adventure_progress_overlays",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("campaign_id", sa.String(), sa.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.String(), sa.ForeignKey("adventure_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("section_id", sa.String(), sa.ForeignKey("adventure_source_sections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stage", sa.String(), nullable=False, server_default="unreached"),
        sa.Column("modified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("blocked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("progress_needs_review", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("import_revision", sa.Integer(), nullable=False),
        sa.Column("section_body_hash", sa.String(), nullable=False),
        sa.Column("stale", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_by", sa.String(), nullable=True),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("audit_reason", sa.Text(), nullable=True),
        sa.CheckConstraint("stage in ('unreached', 'reached', 'current', 'cleared', 'skipped')", name="ck_adventure_progress_overlays_stage"),
        sa.CheckConstraint("version >= 1", name="ck_adventure_progress_overlays_version"),
        sa.UniqueConstraint("campaign_id", "source_id", "section_id", name="uq_adventure_progress_overlay_section"),
    )
    op.create_index("ix_adventure_progress_overlays_campaign_id", "adventure_progress_overlays", ["campaign_id"])
    op.create_index("ix_adventure_progress_overlays_source_id", "adventure_progress_overlays", ["source_id"])
    op.create_index("ix_adventure_progress_overlays_section_id", "adventure_progress_overlays", ["section_id"])
    op.create_index("ix_adventure_progress_overlays_stage", "adventure_progress_overlays", ["stage"])
    op.create_index("ix_adventure_progress_overlays_stale", "adventure_progress_overlays", ["stale"])

    op.create_table(
        "adventure_progress_pins",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("campaign_id", sa.String(), sa.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.String(), sa.ForeignKey("adventure_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("section_id", sa.String(), sa.ForeignKey("adventure_source_sections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("pin_type", sa.String(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(), nullable=True),
        sa.Column("updated_by", sa.String(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint("pin_type in ('pinned_next', 'manually_relevant')", name="ck_adventure_progress_pins_type"),
        sa.UniqueConstraint("campaign_id", "source_id", "section_id", "pin_type", name="uq_adventure_progress_pin_section_type"),
    )
    op.create_index("ix_adventure_progress_pins_campaign_id", "adventure_progress_pins", ["campaign_id"])
    op.create_index("ix_adventure_progress_pins_source_id", "adventure_progress_pins", ["source_id"])
    op.create_index("ix_adventure_progress_pins_section_id", "adventure_progress_pins", ["section_id"])
    op.create_index("ix_adventure_progress_pins_pin_type", "adventure_progress_pins", ["pin_type"])

    op.create_table(
        "adventure_progress_events",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("campaign_id", sa.String(), sa.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.String(), sa.ForeignKey("adventure_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("section_id", sa.String(), sa.ForeignKey("adventure_source_sections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("overlay_id", sa.String(), sa.ForeignKey("adventure_progress_overlays.id", ondelete="SET NULL"), nullable=True),
        sa.Column("pin_id", sa.String(), sa.ForeignKey("adventure_progress_pins.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("actor", sa.String(), nullable=True),
        sa.Column("before_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("after_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.CheckConstraint(
            "action in ('progress_patch', 'pin_upsert', 'pin_delete')",
            name="ck_adventure_progress_events_action",
        ),
    )
    op.create_index("ix_adventure_progress_events_campaign_id", "adventure_progress_events", ["campaign_id"])
    op.create_index("ix_adventure_progress_events_source_id", "adventure_progress_events", ["source_id"])
    op.create_index("ix_adventure_progress_events_section_id", "adventure_progress_events", ["section_id"])
    op.create_index("ix_adventure_progress_events_overlay_id", "adventure_progress_events", ["overlay_id"])
    op.create_index("ix_adventure_progress_events_pin_id", "adventure_progress_events", ["pin_id"])
    op.create_index("ix_adventure_progress_events_created_at", "adventure_progress_events", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_adventure_progress_events_created_at", table_name="adventure_progress_events")
    op.drop_index("ix_adventure_progress_events_pin_id", table_name="adventure_progress_events")
    op.drop_index("ix_adventure_progress_events_overlay_id", table_name="adventure_progress_events")
    op.drop_index("ix_adventure_progress_events_section_id", table_name="adventure_progress_events")
    op.drop_index("ix_adventure_progress_events_source_id", table_name="adventure_progress_events")
    op.drop_index("ix_adventure_progress_events_campaign_id", table_name="adventure_progress_events")
    op.drop_table("adventure_progress_events")

    op.drop_index("ix_adventure_progress_pins_pin_type", table_name="adventure_progress_pins")
    op.drop_index("ix_adventure_progress_pins_section_id", table_name="adventure_progress_pins")
    op.drop_index("ix_adventure_progress_pins_source_id", table_name="adventure_progress_pins")
    op.drop_index("ix_adventure_progress_pins_campaign_id", table_name="adventure_progress_pins")
    op.drop_table("adventure_progress_pins")

    op.drop_index("ix_adventure_progress_overlays_stale", table_name="adventure_progress_overlays")
    op.drop_index("ix_adventure_progress_overlays_stage", table_name="adventure_progress_overlays")
    op.drop_index("ix_adventure_progress_overlays_section_id", table_name="adventure_progress_overlays")
    op.drop_index("ix_adventure_progress_overlays_source_id", table_name="adventure_progress_overlays")
    op.drop_index("ix_adventure_progress_overlays_campaign_id", table_name="adventure_progress_overlays")
    op.drop_table("adventure_progress_overlays")
