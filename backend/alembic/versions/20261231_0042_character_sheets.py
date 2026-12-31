"""Keep a reviewed private sheet with its campaign entity."""

import sqlalchemy as sa
from alembic import op

revision = "20261231_0042"
down_revision = "20261231_0041"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "entities",
        sa.Column("sheet_json", sa.Text(), nullable=False, server_default="{}"),
    )


def downgrade():
    op.drop_column("entities", "sheet_json")
