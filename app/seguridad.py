"""Utilidades de seguridad compartidas.

- CSRF para formularios
- Normalizacion de texto
- Manejo de sesion y control de acceso por rol
"""

from __future__ import annotations

import hmac
import re
import secrets
import unicodedata
from functools import wraps
from urllib.parse import urlparse

from flask import abort, flash, g, redirect, request, session, url_for

from app.extensions import db
from app.models import Administrador, Estudiante

CLAVE_CSRF = "_csrf_token"


def normalizar_nombre(texto: str) -> str:
    """Devuelve texto en minusculas, sin tildes y con espacios simples."""
    limpio = " ".join((texto or "").split()).casefold()
    # El reconocimiento de voz puede agregar puntuacion final (ej. "sofia gomez.").
    limpio = re.sub(r"[^\w\s]", "", limpio, flags=re.UNICODE)
    limpio = " ".join(limpio.split())
    descompuesto = unicodedata.normalize("NFKD", limpio)
    return "".join(caracter for caracter in descompuesto if not unicodedata.combining(caracter))


def destino_seguro(valor: str | None, por_defecto: str) -> str:
    """Evita redirecciones abiertas: solo acepta rutas internas."""
    if not valor:
        return por_defecto
    if not valor.startswith("/") or valor.startswith("//") or "\\" in valor:
        return por_defecto
    partes = urlparse(valor)
    if partes.scheme or partes.netloc:
        return por_defecto
    return valor


def obtener_csrf_token() -> str:
    """Crea (una vez por sesion) y devuelve el token CSRF."""
    token = session.get(CLAVE_CSRF)
    if not token:
        token = secrets.token_urlsafe(32)
        session[CLAVE_CSRF] = token
    return token


def validar_csrf() -> bool:
    """Comprueba el token del formulario o de la cabecera X-CSRF-Token."""
    esperado = session.get(CLAVE_CSRF)
    recibido = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
    if not esperado or not recibido:
        return False
    return hmac.compare_digest(str(esperado), str(recibido))


def proteger_csrf():
    """Bloquea metodos de escritura sin token valido."""
    if request.method in {"GET", "HEAD", "OPTIONS", "TRACE"}:
        return None
    if request.endpoint in {"static", "main.tts"}:
        return None
    if not validar_csrf():
        abort(
            400,
            description=(
                "La sesion del formulario expiro. Recarga la pagina e "
                "intentalo de nuevo."
            ),
        )
    return None


# ------------------------------------------------------------------
# Sesion
# ------------------------------------------------------------------

def iniciar_sesion(usuario, rol: str) -> None:
    """Guarda una sesion autenticada para admin o estudiante."""
    session.clear()
    session.permanent = True
    session["usuario_id"] = usuario.id
    session["rol"] = rol
    session["nombre"] = usuario.nombre_completo

    # Compatibilidad con plantillas/rutas admin existentes.
    if rol == "admin":
        session["admin_id"] = usuario.id
        session["admin_nombre"] = usuario.nombre_completo
    else:
        session.pop("admin_id", None)
        session.pop("admin_nombre", None)


def cerrar_sesion() -> None:
    session.clear()


def usuario_actual():
    """Devuelve el usuario autenticado activo segun la sesion."""
    if hasattr(g, "usuario_actual"):
        return g.usuario_actual

    usuario = None
    rol = session.get("rol")
    usuario_id = session.get("usuario_id")

    if rol == "admin" and usuario_id:
        admin = db.session.get(Administrador, usuario_id)
        if admin and admin.activo:
            usuario = admin
    elif rol == "estudiante" and usuario_id:
        estudiante = db.session.get(Estudiante, usuario_id)
        if estudiante and estudiante.activo:
            usuario = estudiante

    g.usuario_actual = usuario
    return usuario


def es_admin() -> bool:
    return session.get("rol") == "admin" and usuario_actual() is not None


def es_estudiante() -> bool:
    return session.get("rol") == "estudiante" and usuario_actual() is not None


def login_requerido(vista):
    @wraps(vista)
    def envoltura(*args, **kwargs):
        if usuario_actual() is None:
            flash("Debes iniciar sesion para continuar.", "error")
            return redirect(url_for("auth.login_estudiante"))
        return vista(*args, **kwargs)

    return envoltura


def rol_requerido(rol: str):
    def decorador(vista):
        @wraps(vista)
        def envoltura(*args, **kwargs):
            actual = usuario_actual()
            if actual is None or session.get("rol") != rol:
                flash("No tienes permiso para acceder a esta seccion.", "error")
                destino = "auth.login_admin" if rol == "admin" else "auth.login_estudiante"
                return redirect(url_for(destino))
            g.usuario_actual = actual
            if rol == "admin":
                g.admin_actual = actual
            return vista(*args, **kwargs)

        return envoltura

    return decorador
