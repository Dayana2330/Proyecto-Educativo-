from datetime import datetime
from app.extensions import db


class Nivel(db.Model):
    __tablename__ = 'niveles'

    id = db.Column(db.Integer, primary_key=True)
    modulo_id = db.Column(db.Integer, db.ForeignKey('modulos.id'), nullable=False)
    numero = db.Column(db.Integer, nullable=False)
    nombre = db.Column(db.String(80), nullable=False)
    descripcion = db.Column(db.String(300), nullable=True)
    # Posición del nivel dentro del módulo (permite reordenar las tarjetas).
    orden = db.Column(db.Integer, nullable=False, default=0)
    # URL web o nombre de archivo local (static/videos) de la lección del nivel.
    # Se conserva por compatibilidad con datos anteriores; los videos nuevos
    # viven como ítems dentro de los temas del nivel.
    video_leccion = db.Column(db.String(500), nullable=True)
    # Actividad final que evalúa todo el nivel (opcional).
    actividad_final_id = db.Column(db.Integer, db.ForeignKey('actividades.id'), nullable=True)
    puntaje_minimo_aprobacion = db.Column(db.Integer, nullable=False, default=80)
    creado_en = db.Column(db.DateTime, default=datetime.utcnow)

    actividad_final = db.relationship('Actividad', foreign_keys=[actividad_final_id])
    temas = db.relationship(
        'Tema',
        back_populates='nivel',
        cascade='all, delete-orphan',
        order_by='Tema.orden',
        lazy='select',
    )

    __table_args__ = (
        db.UniqueConstraint('modulo_id', 'numero', name='uq_nivel_modulo_numero'),
    )

    def __repr__(self):
        return f'<Nivel {self.modulo_id}-{self.numero} {self.nombre}>'
