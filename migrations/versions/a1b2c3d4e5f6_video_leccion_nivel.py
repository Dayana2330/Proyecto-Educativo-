"""Agrega video_leccion al nivel.

Revision ID: a1b2c3d4e5f6
Revises: f6a7b8c9d0e1
Create Date: 2026-12-29 22:30:00.000000
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "a1b2c3d4e5f6"
down_revision = "f6a7b8c9d0e1"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("niveles", schema=None) as batch_op:
        batch_op.add_column(sa.Column("video_leccion", sa.String(length=500), nullable=True))


def downgrade():
    with op.batch_alter_table("niveles", schema=None) as batch_op:
        batch_op.drop_column("video_leccion")
