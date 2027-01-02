"""Reorganización de niveles: temas, secuencia y actividad final.

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-31 10:00:00.000000
"""

from datetime import datetime

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b2c3d4e5f6a7'
down_revision = 'a1b2c3d4e5f6'
branch_labels = None
depends_on = None


NOMBRES_BASE = {1: 'Básico', 2: 'Intermedio', 3: 'Avanzado'}


def upgrade():
    with op.batch_alter_table('niveles', schema=None) as batch_op:
        batch_op.add_column(sa.Column('descripcion', sa.String(length=300), nullable=True))
        batch_op.add_column(sa.Column('orden', sa.Integer(), nullable=False, server_default='0'))
        batch_op.add_column(
            sa.Column(
                'puntaje_minimo_aprobacion',
                sa.Integer(),
                nullable=False,
                server_default='80',
            )
        )
        batch_op.add_column(sa.Column('actividad_final_id', sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            'fk_niveles_actividad_final',
            'actividades',
            ['actividad_final_id'],
            ['id'],
        )

    op.create_table(
        'temas',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nivel_id', sa.Integer(), nullable=False),
        sa.Column('titulo', sa.String(length=160), nullable=False),
        sa.Column('orden', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('creado_en', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['nivel_id'], ['niveles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_table(
        'tema_items',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('tema_id', sa.Integer(), nullable=False),
        sa.Column('tipo', sa.String(length=20), nullable=False),
        sa.Column('titulo', sa.String(length=160), nullable=True),
        sa.Column('video_url', sa.String(length=500), nullable=True),
        sa.Column('actividad_id', sa.Integer(), nullable=True),
        sa.Column('orden', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('creado_en', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['tema_id'], ['temas.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['actividad_id'], ['actividades.id']),
        sa.PrimaryKeyConstraint('id'),
    )

    bind = op.get_bind()
    ahora = datetime.utcnow()

    # Garantiza que exista un registro Nivel para cada número usado por actividades.
    faltantes = bind.execute(
        sa.text(
            """
            SELECT DISTINCT a.modulo_id, a.nivel
            FROM actividades a
            LEFT JOIN niveles n
              ON n.modulo_id = a.modulo_id AND n.numero = a.nivel
            WHERE a.nivel IS NOT NULL AND n.id IS NULL
            """
        )
    ).fetchall()
    for modulo_id, numero in faltantes:
        bind.execute(
            sa.text(
                """
                INSERT INTO niveles (modulo_id, numero, nombre, creado_en, orden)
                VALUES (:m, :n, :nom, :creado, :orden)
                """
            ),
            {
                'm': modulo_id,
                'n': int(numero),
                'nom': NOMBRES_BASE.get(int(numero), f'Nivel {int(numero)}'),
                'creado': ahora,
                'orden': int(numero),
            },
        )

    # Orden inicial de niveles según su número.
    bind.execute(sa.text('UPDATE niveles SET orden = numero WHERE orden = 0'))

    # Migra el contenido existente (video de lección + actividades del nivel)
    # a un primer tema con su secuencia para no perder lo ya configurado.
    niveles = bind.execute(
        sa.text(
            'SELECT id, modulo_id, numero, video_leccion FROM niveles ORDER BY modulo_id, numero'
        )
    ).fetchall()

    for nivel_id, modulo_id, numero, video_leccion in niveles:
        actividades = bind.execute(
            sa.text(
                """
                SELECT id, titulo
                FROM actividades
                WHERE modulo_id = :m AND nivel = :n
                ORDER BY COALESCE(orden, 0), id
                """
            ),
            {'m': modulo_id, 'n': numero},
        ).fetchall()
        video = (video_leccion or '').strip()
        if not video and not actividades:
            continue

        tema = bind.execute(
            sa.text(
                """
                INSERT INTO temas (nivel_id, titulo, orden, creado_en)
                VALUES (:nivel_id, :titulo, 1, :creado)
                RETURNING id
                """
            ),
            {'nivel_id': nivel_id, 'titulo': 'Tema 1: Contenido del nivel', 'creado': ahora},
        ).fetchone()
        tema_id = tema[0]
        orden = 1
        if video:
            nombre_archivo = video.replace('\\', '/').rsplit('/', 1)[-1].lower()
            titulo_video = 'Video de lección'
            if nombre_archivo == 'numeros.mp4':
                titulo_video = 'El Sonido de los Números'
            elif nombre_archivo == 'vocales.mp4':
                titulo_video = 'Las Vocales'
            bind.execute(
                sa.text(
                    """
                    INSERT INTO tema_items (tema_id, tipo, titulo, video_url, orden, creado_en)
                    VALUES (:tema_id, 'video', :titulo, :url, :orden, :creado)
                    """
                ),
                {
                    'tema_id': tema_id,
                    'titulo': titulo_video,
                    'url': video,
                    'orden': orden,
                    'creado': ahora,
                },
            )
            orden += 1
        for act_id, act_titulo in actividades:
            bind.execute(
                sa.text(
                    """
                    INSERT INTO tema_items (tema_id, tipo, titulo, actividad_id, orden, creado_en)
                    VALUES (:tema_id, 'actividad', :titulo, :act_id, :orden, :creado)
                    """
                ),
                {
                    'tema_id': tema_id,
                    'titulo': act_titulo,
                    'act_id': act_id,
                    'orden': orden,
                    'creado': ahora,
                },
            )
            orden += 1


def downgrade():
    op.drop_table('tema_items')
    op.drop_table('temas')
    with op.batch_alter_table('niveles', schema=None) as batch_op:
        batch_op.drop_constraint('fk_niveles_actividad_final', type_='foreignkey')
        batch_op.drop_column('actividad_final_id')
        batch_op.drop_column('puntaje_minimo_aprobacion')
        batch_op.drop_column('orden')
        batch_op.drop_column('descripcion')
