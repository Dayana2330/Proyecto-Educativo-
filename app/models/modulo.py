from app.extensions import db

class Modulo(db.Model):
    __tablename__ = 'modulos'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(50), unique=True, nullable=False)  # Ej: Español, Matemáticas
    descripcion_audio = db.Column(db.Text, nullable=False)
    # Nombre del archivo de la imagen representativa (guardada en static/uploads/modulos).
    imagen = db.Column(db.String(255), nullable=True)
    # URL directa (.mp4) o ruta local de la leccion en video (opcional).
    video_leccion = db.Column(db.String(500), nullable=True)
    activo = db.Column(db.Boolean, default=True, nullable=False)

    actividades = db.relationship('Actividad', backref='modulo', lazy=True)
    niveles = db.relationship('Nivel', backref='modulo', lazy=True, cascade='all, delete-orphan')