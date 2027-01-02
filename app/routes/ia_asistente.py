"""Endpoint de pistas con IA para estudiantes (RF12).

El navegador solo envia el id de la actividad, el indice de la pregunta,
el nivel de pista (1 a 3) y, si ya respondio, la opcion que eligio.
La pregunta completa se lee en el servidor y nunca se expone la respuesta
correcta al modelo.
"""

from __future__ import annotations

from flask import Blueprint, abort, jsonify, request, session

from app.models import Actividad
from app.routes.estudiante import _nivel_y_acceso_actividad, _preguntas_limpias
from app.seguridad import rol_requerido
from app.services.gemini_service import MAX_PISTAS, generar_pista

ia_bp = Blueprint("ia_asistente", __name__)


@ia_bp.post("/api/ia/pista")
@rol_requerido("estudiante")
def api_pista():
    datos = request.get_json(silent=True) or {}

    try:
        actividad_id = int(datos.get("actividad_id"))
        indice = int(datos.get("indice"))
        nivel_pista = int(datos.get("nivel_pista", 1))
    except (TypeError, ValueError):
        abort(400)

    if nivel_pista < 1 or nivel_pista > MAX_PISTAS or indice < 0:
        abort(400)

    actividad = Actividad.query.get_or_404(actividad_id)
    if not actividad.activo or not actividad.modulo or not actividad.modulo.activo:
        abort(404)

    _, permitido = _nivel_y_acceso_actividad(actividad, int(session["usuario_id"]))
    if not permitido:
        abort(403)

    preguntas = _preguntas_limpias(actividad)
    if indice >= len(preguntas):
        abort(404)

    pregunta = preguntas[indice]
    opcion_elegida = datos.get("opcion_elegida")
    if opcion_elegida is not None:
        opcion_elegida = str(opcion_elegida).strip()[:80] or None
        if opcion_elegida and opcion_elegida not in pregunta["opciones"]:
            opcion_elegida = None

    texto, origen_ia = generar_pista(
        pregunta,
        nivel_pista,
        opcion_elegida,
        pistas_ya_vistas=datos.get("pistas_ya_vistas"),
        clave_variante=f"{actividad_id}:{indice}",
    )
    return jsonify(
        {
            "pista": texto,
            "nivel": nivel_pista,
            "maximo": MAX_PISTAS,
            "origen": "ia" if origen_ia else "base",
        }
    )
