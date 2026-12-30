from datetime import datetime
from app.extensions import db


class Nivel(db.Model):
    __tablename__ = 'niveles'

    id = db.Column(db.Integer, primary_key=True)
    modulo_id = db.Column(db.Integer, db.ForeignKey('modulos.id'), nullable=False)
    numero = db.Column(db.Integer, nullable=False)
    nombre = db.Column(db.String(80), nullable=False)
    # URL web o nombre de archivo local (static/videos) de la lección del nivel.
    video_leccion = db.Column(db.String(500), nullable=True)
    creado_en = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (
        db.UniqueConstraint('modulo_id', 'numero', name='uq_nivel_modulo_numero'),
    )

    def __repr__(self):
        return f'<Nivel {self.modulo_id}-{self.numero} {self.nombre}>'
