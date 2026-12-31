"""Keep a packed miniature's identity, scale and combat references."""

import sqlalchemy as sa
from alembic import op

revision = "20261231_0037"
down_revision = "20261230_0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "scene_map_tokens", sa.Column("boxed_unit", sa.Float(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("scene_map_tokens", "boxed_unit")
