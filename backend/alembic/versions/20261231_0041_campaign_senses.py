"""Preserve vision on recurring characters after their last placement is removed."""

import json

import sqlalchemy as sa
from alembic import op

revision = "20261231_0041"
down_revision = "20261231_0040"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "campaigns",
        sa.Column(
            "sight_profiles_json", sa.Text(), nullable=False, server_default="{}"
        ),
    )
    conn = op.get_bind()
    by_campaign = {}
    # Prefer the last nonempty configuration. Default copies of a cast member
    # are often placed automatically when a second map is attached.
    rows = conn.execute(
        sa.text("""
        SELECT campaign_id,entity_id,cast_key,senses_json
          FROM scene_map_tokens
         WHERE senses_json != '{}' AND (entity_id IS NOT NULL OR cast_key IS NOT NULL)
         ORDER BY updated_at, id
    """)
    )
    for campaign, entity, cast, senses in rows:
        key = f"entity:{entity}" if entity else f"cast:{cast}"
        by_campaign.setdefault(campaign, {})[key] = json.loads(senses)
    for campaign, data in by_campaign.items():
        conn.execute(
            sa.text(
                "UPDATE campaigns SET sight_profiles_json=:data WHERE id=:campaign"
            ),
            {"data": json.dumps(data, sort_keys=True), "campaign": campaign},
        )


def downgrade():
    conn = op.get_bind()
    for campaign, raw in conn.execute(
        sa.text("SELECT id,sight_profiles_json FROM campaigns")
    ):
        for key, value in json.loads(raw).items():
            typ, ref = key.split(":", 1)
            where = (
                "entity_id=:ref"
                if typ == "entity"
                else "entity_id IS NULL AND cast_key=:ref"
            )
            conn.execute(
                sa.text(
                    "UPDATE scene_map_tokens SET senses_json=:value WHERE campaign_id=:campaign AND "
                    + where
                ),
                {"value": json.dumps(value), "campaign": campaign, "ref": ref},
            )
    op.drop_column("campaigns", "sight_profiles_json")
