"""One handmade miniature per character, independent of the first map."""

import sqlalchemy as sa
from alembic import op

revision = "20270101_0043"
down_revision = "20261231_0042"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "character_figures",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "entity_id",
            sa.String(),
            sa.ForeignKey("entities.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("design_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
    )


def downgrade():
    op.execute("UPDATE scene_map_tokens SET miniature = NULL WHERE miniature = 'hero'")
    op.drop_table("character_figures")
