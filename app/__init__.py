from flask import Flask
from sqlalchemy import text
from app.config import Config
from app.extensions import db

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)

    from app import models

    from app.routes.main import main_bp
    from app.routes.auth import auth_bp
    from app.routes.admin import admin_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)

    with app.app_context():
        db.create_all()
        asegurar_columnas_extra()
        inicializar_datos_base()

    return app

def asegurar_columnas_extra():
    db.session.execute(text("ALTER TABLE administradores ADD COLUMN IF NOT EXISTS permisos JSON;"))
    db.session.execute(text("ALTER TABLE estudiantes ADD COLUMN IF NOT EXISTS tema_contraste VARCHAR(30) DEFAULT 'blanco_negro' NOT NULL;"))
    db.session.execute(text("ALTER TABLE estudiantes ADD COLUMN IF NOT EXISTS tamano_letra INTEGER DEFAULT 20 NOT NULL;"))
    db.session.execute(text("ALTER TABLE estudiantes ADD COLUMN IF NOT EXISTS volumen_audio INTEGER DEFAULT 50 NOT NULL;"))
    db.session.execute(text("ALTER TABLE estudiantes ADD COLUMN IF NOT EXISTS velocidad_audio DOUBLE PRECISION DEFAULT 1.0 NOT NULL;"))
    db.session.commit()

def inicializar_datos_base():
    from app.models import Administrador, Modulo

    if not Administrador.query.filter_by(correo='admin@aprendejugando.edu.co').first():
        admin_inicial = Administrador(
            nombre_completo='Administrador Principal',
            correo='admin@aprendejugando.edu.co'
        )
        admin_inicial.set_password('Admin1234*')
        db.session.add(admin_inicial)

    if not Modulo.query.filter_by(nombre='Español').first():
        db.session.add(Modulo(
            nombre='Español',
            descripcion_audio='Módulo de Español. Aprenderemos letras, sonidos y cuentos interactivos.'
        ))

    if not Modulo.query.filter_by(nombre='Matemáticas').first():
        db.session.add(Modulo(
            nombre='Matemáticas',
            descripcion_audio='Módulo de Matemáticas. Jugaremos con los números, conteo y sumas sencillas.'
        ))

    db.session.commit()