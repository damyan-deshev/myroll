"""Installed adventures, pinned tables and explicit map identity."""

import sqlalchemy as sa
from alembic import op

revision = "20270101_0044"
down_revision = "20270101_0043"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "adventure_releases",
        sa.Column("digest", sa.String, primary_key=True),
        sa.Column("code", sa.String, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("title", sa.String, nullable=False),
        sa.Column("listed", sa.Boolean, nullable=False),
        sa.UniqueConstraint("code", "revision"),
    )
    op.add_column("campaigns", sa.Column("adventure_json", sa.Text, nullable=True))
    op.add_column("maps", sa.Column("terrain_ref", sa.String, nullable=True))


def downgrade():
    if (
        op.get_bind()
        .execute(
            sa.text("select count(*) from campaigns where adventure_json is not null")
        )
        .scalar()
    ):
        raise RuntimeError(
            "Restore a pre-adventure backup to downgrade a bound campaign"
        )
    op.drop_column("maps", "terrain_ref")
    op.drop_column("campaigns", "adventure_json")
    op.drop_table("adventure_releases")
