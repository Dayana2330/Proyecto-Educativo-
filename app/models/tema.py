from datetime import datetime
from app.extensions import db


class Tema(db.Model):
    """Tema de aprendizaje que pertenece a un nivel."""

    __tablename__ = 'temas'

    id = db.Column(db.Integer, primary_key=True)
    nivel_id = db.Column(db.Integer, db.ForeignKey('niveles.id'), nullable=False)
    titulo = db.Column(db.String(160), nullable=False)
    orden = db.Column(db.Integer, nullable=False, default=0)
    creado_en = db.Column(db.DateTime, default=datetime.utcnow)

    nivel = db.relationship('Nivel', back_populates='temas')
    items = db.relationship(
        'TemaItem',
        back_populates='tema',
        cascade='all, delete-orphan',
        order_by='TemaItem.orden',
        lazy='select',
    )

    def __repr__(self):
        return f'<Tema {self.id} {self.titulo}>'


class TemaItem(db.Model):
    """Ítem de la secuencia de un tema: un video o una actividad del banco."""

    __tablename__ = 'tema_items'

    id = db.Column(db.Integer, primary_key=True)
    tema_id = db.Column(db.Integer, db.ForeignKey('temas.id'), nullable=False)
    tipo = db.Column(db.String(20), nullable=False)  # 'video' | 'actividad'
    titulo = db.Column(db.String(160), nullable=True)
    # Para videos: URL web (YouTube/Drive/.mp4) o nombre de archivo en static/videos.
    video_url = db.Column(db.String(500), nullable=True)
    actividad_id = db.Column(db.Integer, db.ForeignKey('actividades.id'), nullable=True)
    orden = db.Column(db.Integer, nullable=False, default=0)
    creado_en = db.Column(db.DateTime, default=datetime.utcnow)

    tema = db.relationship('Tema', back_populates='items')
    actividad = db.relationship('Actividad')

    def __repr__(self):
        return f'<TemaItem {self.id} {self.tipo} {self.titulo or (self.actividad.titulo if self.actividad else "")}>'
