from datetime import datetime

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from app.config import Config
from app.extensions import db
from app.models import Administrador, Estudiante
from app.seguridad import cerrar_sesion, destino_seguro, iniciar_sesion, normalizar_nombre, usuario_actual

auth_bp = Blueprint("auth", __name__)


# ------------------------------------------------------------------
# Estudiante (RF05)
# ------------------------------------------------------------------
@auth_bp.route("/login-estudiante", methods=["GET", "POST"])
def login_estudiante():
    """Ingreso del estudiante por nombre completo o codigo de 4 d?gitos (sin contrase?a)."""
    actual = usuario_actual()
    if actual is not None:
        if session.get("rol") == "estudiante":
            return redirect(url_for("estudiante.panel"))
        # Si hab?a sesi?n de admin, se cierra para permitir ingreso como estudiante.
        cerrar_sesion()
        flash("Se cerr? la sesi?n de administrador para ingresar como estudiante.", "info")

    nombre = ""
    if request.method == "POST":
        nombre = " ".join((request.form.get("nombre") or "").split())
        solo_digitos = "".join(ch for ch in nombre if ch.isdigit())

        if nombre and nombre.replace(" ", "").isdigit():
            if len(solo_digitos) != 4:
                flash("El codigo debe tener 4 números. Pide ayuda a tu docente para verificarlo.", "error")
                return render_template("auth/login_estudiante.html", nombre=""), 400
            estudiante = Estudiante.query.filter_by(codigo_acceso=solo_digitos, activo=True).first()
            if not estudiante:
                flash("No encontramos ese nombre o codigo. Pide ayuda a tu docente para verificarlo.", "error")
                return render_template("auth/login_estudiante.html", nombre=""), 404
            iniciar_sesion(estudiante, "estudiante")
            flash(f"Hola, {estudiante.nombre_completo}. ?Bienvenido!", "exito")
            siguiente = destino_seguro(request.args.get("next"), url_for("estudiante.panel"))
            return redirect(siguiente)

        if len(nombre) < Config.NOMBRE_MIN or len(nombre) > Config.NOMBRE_MAX:
            flash("Escribe tu nombre completo o tu codigo de 4 n?meros para ingresar.", "error")
            return render_template("auth/login_estudiante.html", nombre=""), 400

        nombre_buscado = normalizar_nombre(nombre)
        estudiantes = Estudiante.query.filter_by(activo=True).all()
        coincidencias = [
            e for e in estudiantes if normalizar_nombre(e.nombre_completo) == nombre_buscado
        ]

        if len(coincidencias) != 1:
            flash("No encontramos ese nombre o codigo. Pide ayuda a tu docente para verificarlo.", "error")
            return render_template("auth/login_estudiante.html", nombre=""), 404

        iniciar_sesion(coincidencias[0], "estudiante")
        flash(f"Hola, {coincidencias[0].nombre_completo}. ?Bienvenido!", "exito")
        siguiente = destino_seguro(request.args.get("next"), url_for("estudiante.panel"))
        return redirect(siguiente)

    return render_template("auth/login_estudiante.html", nombre=nombre)


@auth_bp.post("/logout-estudiante")
def logout_estudiante():
    cerrar_sesion()
    flash("Sesion cerrada correctamente.", "info")
    return redirect(url_for("auth.login_estudiante"))


# ------------------------------------------------------------------
# Administrador (RF09)
# ------------------------------------------------------------------
@auth_bp.route("/login-admin", methods=["GET", "POST"])
def login_admin():
    actual = usuario_actual()
    if actual is not None:
        if session.get("rol") == "admin":
            return redirect(url_for("admin.panel"))
        # Si había sesión de estudiante, se cierra para permitir ingreso como admin.
        cerrar_sesion()
        flash("Se cerró la sesión de estudiante para ingresar como administrador.", "info")

    if request.method == "POST":
        correo = (request.form.get("correo") or "").strip().lower()
        contrasena = (request.form.get("contrasena") or "").strip()

        if not correo or "@" not in correo or not contrasena:
            flash("Correo o contraseña incorrectos", "error")
            return render_template("admin/login.html"), 400

        admin = Administrador.query.filter_by(correo=correo, activo=True).first()

        if not admin:
            flash("Correo o contraseña incorrectos", "error")
            return render_template("admin/login.html"), 401

        if admin.esta_bloqueado():
            db.session.commit()
            minutos_restantes = int((admin.bloqueado_hasta - datetime.utcnow()).total_seconds() // 60) + 1
            flash(
                f"Cuenta bloqueada temporalmente por seguridad. Intenta nuevamente en {minutos_restantes} minutos.",
                "error",
            )
            return render_template("admin/login.html"), 403

        if not admin.check_password(contrasena):
            admin.registrar_intento_fallido()
            db.session.commit()
            if admin.esta_bloqueado():
                flash("Has superado los 3 intentos fallidos. La cuenta se ha bloqueado por 15 minutos.", "error")
            else:
                flash("Correo o contraseña incorrectos", "error")
            return render_template("admin/login.html"), 401

        admin.reiniciar_intentos()
        db.session.commit()
        iniciar_sesion(admin, "admin")
        return redirect(destino_seguro(request.args.get("next"), url_for("admin.panel")))

    return render_template("admin/login.html")


@auth_bp.route("/logout-admin")
def logout_admin():
    cerrar_sesion()
    flash("Has cerrado sesión correctamente.", "info")
    return redirect(url_for("auth.login_admin"))
