"""agregar codigo acceso estudiante

Revision ID: 601a4ae8ba9d
Revises: f2a2be0c429a
Create Date: 2026-12-11 10:30:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '601a4ae8ba9d'
down_revision = 'f2a2be0c429a'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('estudiantes', sa.Column('codigo_acceso', sa.String(length=4), nullable=True))
    conn = op.get_bind()
    estudiantes = conn.execute(sa.text("SELECT id FROM estudiantes ORDER BY id")).fetchall()
    usados = set()
    siguiente = 1001
    for row in estudiantes:
        while str(siguiente) in usados:
            siguiente += 1
        codigo = str(siguiente)
        usados.add(codigo)
        conn.execute(
            sa.text("UPDATE estudiantes SET codigo_acceso = :codigo WHERE id = :id"),
            {"codigo": codigo, "id": row[0]},
        )
        siguiente += 1
    op.alter_column('estudiantes', 'codigo_acceso', nullable=False)
    op.create_unique_constraint('uq_estudiantes_codigo_acceso', 'estudiantes', ['codigo_acceso'])


def downgrade():
    op.drop_index('ix_estudiantes_codigo_acceso', table_name='estudiantes')
    op.drop_constraint('uq_estudiantes_codigo_acceso', 'estudiantes', type_='unique')
    op.drop_column('estudiantes', 'codigo_acceso')

