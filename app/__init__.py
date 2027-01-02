from flask import Flask, g, render_template

from app.config import Config
from app.extensions import db, migrate


def create_app(config_class: type = Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    migrate.init_app(app, db)

    # Importar los modelos permite que Alembic los detecte en las migraciones.
    from app import models  # noqa: F401

    from app.routes.main import main_bp
    from app.routes.auth import auth_bp
    from app.routes.admin import admin_bp
    from app.routes.estudiante import estudiante_bp
    from app.routes.ia_asistente import ia_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(estudiante_bp)
    app.register_blueprint(ia_bp)

    # Seguridad: CSRF y usuario actual.
    from app.seguridad import obtener_csrf_token, proteger_csrf, usuario_actual

    @app.before_request
    def limpiar_usuario_en_g():
        g.pop("usuario_actual", None)

    app.before_request(proteger_csrf)
    app.jinja_env.globals["csrf_token"] = obtener_csrf_token

    @app.context_processor
    def inyectar_usuario():
        return {"usuario_actual": usuario_actual()}

    @app.errorhandler(400)
    def solicitud_invalida(error):
        return render_template("errors/400.html"), 400

    @app.errorhandler(404)
    def no_encontrado(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def error_interno(error):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    @app.errorhandler(413)
    def archivo_muy_grande(error):
        from flask import flash, redirect, request, url_for

        flash("El archivo supera el tama?o m?ximo permitido.", "error")
        destino = request.referrer or url_for("admin.gestionar_modulos")
        return redirect(destino)

    return app
