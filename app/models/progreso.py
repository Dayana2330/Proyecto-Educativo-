from datetime import datetime
from app.extensions import db

class Progreso(db.Model):
    __tablename__ = 'progresos'

    id = db.Column(db.Integer, primary_key=True)
    estudiante_id = db.Column(db.Integer, db.ForeignKey('estudiantes.id'), nullable=False)
    actividad_id = db.Column(db.Integer, db.ForeignKey('actividades.id'), nullable=False)
    respuestas_correctas = db.Column(db.Integer, nullable=False)
    total_preguntas = db.Column(db.Integer, nullable=False)
    porcentaje = db.Column(db.Float, nullable=False)
    intentos = db.Column(db.Integer, default=1, nullable=False)
    fecha_completado = db.Column(db.DateTime, default=datetime.utcnow)