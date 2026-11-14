"""Durable manual session preparation and closing journal.

Revision ID: 20261114_0032
Revises: 20260506_0031
"""

from alembic import op
import sqlalchemy as sa

revision = "20261114_0032"
down_revision = "20260506_0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # SQLite supports an inline nullable REFERENCES column; Alembic's generic
    # add_column would attempt an unsupported separate ADD CONSTRAINT.
    op.execute("ALTER TABLE sessions ADD COLUMN last_scene_id VARCHAR REFERENCES scenes(id) ON DELETE SET NULL")
    for name in ("prep_notes", "recap", "open_questions", "resume_from"):
        op.add_column("sessions", sa.Column(name, sa.Text(), nullable=False, server_default=""))


def downgrade() -> None:
    for name in ("resume_from", "open_questions", "recap", "prep_notes"):
        op.drop_column("sessions", name)
    op.drop_column("sessions", "last_scene_id")
