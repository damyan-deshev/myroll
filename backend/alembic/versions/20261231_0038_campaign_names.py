"""Link recurring miniatures to the campaign's cast."""

import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "20261231_0038"
down_revision = "20261231_0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "campaigns",
        sa.Column("npc_names_json", sa.Text(), nullable=False, server_default="{}"),
    )
    op.add_column("scene_map_tokens", sa.Column("cast_key", sa.String(), nullable=True))
    # Upgrade existing, unmodified defaults on the published boards only.
    bind = op.get_bind()
    if not bind.execute(sa.text("SELECT 1 FROM scene_map_tokens WHERE miniature IS NOT NULL LIMIT 1")).first():
        return
    root = Path(__file__).resolve().parents[3] / "bundled"
    cast = json.loads((root / "terrain/witchlight/cast.json").read_text())
    hashes = [
        a["checksum"]["sha256"]
        for pack in ["witchlight-v1", "witchlight-journey-v1"]
        for a in json.loads(
            (root / "asset_packs" / pack / "manifest.json").read_text()
        )["assets"]
    ]
    rows = bind.execute(
        sa.text("""
      SELECT t.id,t.name,t.miniature,a.checksum FROM scene_map_tokens t
      JOIN scene_maps s ON s.id=t.scene_map_id JOIN maps m ON s.map_id=m.id
      JOIN assets a ON a.id=m.asset_id WHERE t.miniature IS NOT NULL
    """)
    )
    keys = {(v["label"], v["sculpt"]): k for k, v in cast.items()}
    matches = [
        {"actor": keys[name, role], "piece": piece}
        for piece, name, role, checksum in rows
        if checksum in hashes and (name, role) in keys
    ]
    if matches:
        bind.execute(
            sa.text("UPDATE scene_map_tokens SET cast_key=:actor WHERE id=:piece"),
            matches,
        )


def downgrade() -> None:
    op.drop_column("scene_map_tokens", "cast_key")
    op.drop_column("campaigns", "npc_names_json")
