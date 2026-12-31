"""Private tabletop vision, explored cells and portable senses."""

import sqlalchemy as sa
from alembic import op

revision = "20261231_0040"
down_revision = "20261231_0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table, field in (
        ("scene_maps", "vision_json"),
        ("scene_maps", "explored_json"),
        ("scene_map_tokens", "senses_json"),
    ):
        op.add_column(
            table, sa.Column(field, sa.Text(), nullable=False, server_default="{}")
        )


def downgrade() -> None:
    op.drop_column("scene_map_tokens", "senses_json")
    op.drop_column("scene_maps", "explored_json")
    op.drop_column("scene_maps", "vision_json")
