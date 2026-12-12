"""administrador principal

Revision ID: c3d4e5f6a7b8
Revises: 601a4ae8ba9d
Create Date: 2026-12-11 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'c3d4e5f6a7b8'
down_revision = '601a4ae8ba9d'
branch_labels = None
depends_on = None

CORREO_ADMIN_PRINCIPAL = 'admin@aprendejugando.edu.co'


def upgrade():
    op.add_column(
        'administradores',
        sa.Column('es_principal', sa.Boolean(), nullable=False, server_default=sa.false()),
    )

    conn = op.get_bind()
    principal = conn.execute(
        sa.text("SELECT id FROM administradores WHERE lower(correo) = :correo"),
        {"correo": CORREO_ADMIN_PRINCIPAL},
    ).fetchone()

    # Si no existe el correo historico, se protege al administrador mas antiguo.
    if principal is None:
        principal = conn.execute(
            sa.text("SELECT id FROM administradores ORDER BY id LIMIT 1")
        ).fetchone()

    if principal is not None:
        conn.execute(
            sa.text(
                "UPDATE administradores "
                "SET es_principal = true, activo = true WHERE id = :id"
            ),
            {"id": principal[0]},
        )


def downgrade():
    op.drop_column('administradores', 'es_principal')
