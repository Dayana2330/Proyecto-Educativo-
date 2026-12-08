from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash, check_password_hash
from app.extensions import db

PERMISOS_POR_DEFECTO = {
    'estudiantes': True,
    'modulos': True,
    'actividades': True,
    'resultados': True,
    'administradores': True
}

class Administrador(db.Model):
    __tablename__ = 'administradores'

    id = db.Column(db.Integer, primary_key=True)
    nombre_completo = db.Column(db.String(100), nullable=False)
    correo = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    intentos_fallidos = db.Column(db.Integer, default=0, nullable=False)
    bloqueado_hasta = db.Column(db.DateTime, nullable=True)
    activo = db.Column(db.Boolean, default=True, nullable=False)
    permisos = db.Column(db.JSON, default=lambda: dict(PERMISOS_POR_DEFECTO), nullable=True)
    creado_en = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def obtener_permisos(self):
        base = dict(PERMISOS_POR_DEFECTO)
        if isinstance(self.permisos, dict):
            base.update(self.permisos)
        return base

    def esta_bloqueado(self):
        if self.bloqueado_hasta and datetime.utcnow() < self.bloqueado_hasta:
            return True
        if self.bloqueado_hasta and datetime.utcnow() >= self.bloqueado_hasta:
            self.bloqueado_hasta = None
            self.intentos_fallidos = 0
        return False

    def registrar_intento_fallido(self):
        self.intentos_fallidos += 1
        if self.intentos_fallidos >= 3:
            self.bloqueado_hasta = datetime.utcnow() + timedelta(minutes=15)

    def reiniciar_intentos(self):
        self.intentos_fallidos = 0
        self.bloqueado_hasta = None