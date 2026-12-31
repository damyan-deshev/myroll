"""Private campaign NPC sheets and optional combat links."""

import sqlalchemy as sa
from alembic import op

revision = "20261231_0039"
down_revision = "20261231_0038"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "campaigns",
        sa.Column("npc_profiles_json", sa.Text(), nullable=False, server_default="{}"),
    )
    op.add_column("combatants", sa.Column("cast_key", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("combatants", "cast_key")
    op.drop_column("campaigns", "npc_profiles_json")
