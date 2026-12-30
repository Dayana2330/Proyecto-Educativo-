from datetime import datetime
from app.extensions import db

class Actividad(db.Model):
    __tablename__ = 'actividades'

    id = db.Column(db.Integer, primary_key=True)
    modulo_id = db.Column(db.Integer, db.ForeignKey('modulos.id'), nullable=False)
    nivel = db.Column(db.Integer, nullable=True)  # 1: Basico, 2: Intermedio, 3: Avanzado. NULL = disponible/sin asignar
    orden = db.Column(db.Integer, nullable=False, default=0)
    titulo = db.Column(db.String(120), nullable=False)
    instruccion_audio = db.Column(db.Text, nullable=False)
    # Lista de preguntas: [{"pregunta": "...", "opciones": ["A", "B"], "correcta": "A"}]
    preguntas = db.Column(db.JSON, nullable=False)
    activo = db.Column(db.Boolean, default=True, nullable=False)
    creado_en = db.Column(db.DateTime, default=datetime.utcnow)

    progresos = db.relationship('Progreso', backref='actividad', lazy=True)