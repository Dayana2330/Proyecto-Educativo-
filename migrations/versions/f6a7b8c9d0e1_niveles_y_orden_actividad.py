"""niveles y orden en actividades

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-12-29 20:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'f6a7b8c9d0e1'
down_revision = 'e5f6a7b8c9d0'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'niveles',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('modulo_id', sa.Integer(), nullable=False),
        sa.Column('numero', sa.Integer(), nullable=False),
        sa.Column('nombre', sa.String(length=80), nullable=False),
        sa.Column('creado_en', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['modulo_id'], ['modulos.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('modulo_id', 'numero', name='uq_nivel_modulo_numero'),
    )
    with op.batch_alter_table('actividades', schema=None) as batch_op:
        batch_op.add_column(sa.Column('orden', sa.Integer(), nullable=False, server_default='0'))
        batch_op.alter_column('nivel', existing_type=sa.INTEGER(), nullable=True)

    # Seed niveles por defecto para módulos existentes (1-3) si no existen.
    bind = op.get_bind()
    modulos = bind.execute(sa.text('SELECT id FROM modulos')).fetchall()
    for (modulo_id,) in modulos:
        for numero, nombre in ((1, 'Básico'), (2, 'Intermedio'), (3, 'Avanzado')):
            existe = bind.execute(
                sa.text('SELECT 1 FROM niveles WHERE modulo_id = :m AND numero = :n'),
                {'m': modulo_id, 'n': numero},
            ).fetchone()
            if not existe:
                bind.execute(
                    sa.text('INSERT INTO niveles (modulo_id, numero, nombre, creado_en) VALUES (:m, :n, :nom, NOW())'),
                    {'m': modulo_id, 'n': numero, 'nom': nombre},
                )


def downgrade():
    with op.batch_alter_table('actividades', schema=None) as batch_op:
        batch_op.alter_column('nivel', existing_type=sa.INTEGER(), nullable=False)
        batch_op.drop_column('orden')
    op.drop_table('niveles')
