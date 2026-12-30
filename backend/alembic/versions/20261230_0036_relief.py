"""Keep the optional outdoor layout with the scene, preserving existing maps."""
import sqlalchemy as sa
from alembic import op

revision = "20261230_0036"
down_revision = "20261230_0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("scene_maps", sa.Column("view_relief", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("scene_maps", "view_relief")
