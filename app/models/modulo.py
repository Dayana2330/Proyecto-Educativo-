from app.extensions import db

class Modulo(db.Model):
    __tablename__ = 'modulos'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(50), unique=True, nullable=False)  # Ej: Español, Matemáticas
    descripcion_audio = db.Column(db.Text, nullable=False)
    activo = db.Column(db.Boolean, default=True, nullable=False)

    actividades = db.relationship('Actividad', backref='modulo', lazy=True)