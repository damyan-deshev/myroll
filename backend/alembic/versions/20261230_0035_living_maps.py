"""Store the prepared view and each miniature's support alongside the original pixel position."""
from alembic import op
import sqlalchemy as sa

revision = "20261230_0035"
down_revision = "20261114_0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("scene_maps", sa.Column("view_3d", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("scene_map_tokens", sa.Column("surface", sa.String(), nullable=True))
    op.add_column("scene_map_tokens", sa.Column("miniature", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("scene_map_tokens", "miniature")
    op.drop_column("scene_map_tokens", "surface")
    op.drop_column("scene_maps", "view_3d")
