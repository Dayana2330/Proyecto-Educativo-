from datetime import datetime
from app.extensions import db

class Estudiante(db.Model):
    __tablename__ = 'estudiantes'

    id = db.Column(db.Integer, primary_key=True)
    nombre_completo = db.Column(db.String(100), unique=True, nullable=False)
    codigo_acceso = db.Column(db.String(4), unique=True, nullable=False, index=True)
    nombre_acudiente = db.Column(db.String(100), nullable=False)
    autorizacion_datos = db.Column(db.Boolean, nullable=False, default=False)
    tema_contraste = db.Column(db.String(30), default='blanco_negro', nullable=False)
    tamano_letra = db.Column(db.Integer, default=20, nullable=False)
    volumen_audio = db.Column(db.Integer, default=50, nullable=False)
    velocidad_audio = db.Column(db.Float, default=1.0, nullable=False)
    activo = db.Column(db.Boolean, default=True, nullable=False)
    creado_en = db.Column(db.DateTime, default=datetime.utcnow)

    progresos = db.relationship('Progreso', backref='estudiante', lazy=True)