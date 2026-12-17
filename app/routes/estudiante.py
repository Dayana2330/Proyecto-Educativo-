from __future__ import annotations

from flask import Blueprint, abort, redirect, render_template, request, session, url_for

from app.extensions import db
from app.models import Actividad, Modulo, Progreso
from app.seguridad import rol_requerido

estudiante_bp = Blueprint("estudiante", __name__, url_prefix="/estudiante")


def _usuario_id() -> int:
    return int(session["usuario_id"])


def _porcentaje(correctas: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round((correctas / total) * 100, 2)


def _mejor_progreso(estudiante_id: int, actividad_id: int) -> Progreso | None:
    return (
        Progreso.query.filter_by(estudiante_id=estudiante_id, actividad_id=actividad_id)
        .order_by(Progreso.porcentaje.desc(), Progreso.fecha_completado.desc())
        .first()
    )


def _actividad_aprobada(estudiante_id: int, actividad_id: int) -> bool:
    mejor = _mejor_progreso(estudiante_id, actividad_id)
    return bool(mejor and mejor.porcentaje >= 80)


def _actividades_desbloqueadas(modulo: Modulo, estudiante_id: int) -> dict[int, bool]:
    """Desbloquea nivel 1 siempre; niveles siguientes si el anterior fue aprobado."""
    activas = [a for a in modulo.actividades if a.activo]
    por_nivel: dict[int, list[Actividad]] = {}
    for actividad in activas:
        por_nivel.setdefault(actividad.nivel, []).append(actividad)

    desbloqueadas: dict[int, bool] = {}
    niveles_ordenados = sorted(por_nivel.keys())
    nivel_anterior_aprobado = True
    for nivel in niveles_ordenados:
        for actividad in por_nivel[nivel]:
            desbloqueadas[actividad.id] = nivel_anterior_aprobado
        nivel_anterior_aprobado = all(_actividad_aprobada(estudiante_id, a.id) for a in por_nivel[nivel])

    for actividad in activas:
        desbloqueadas.setdefault(actividad.id, True)
    return desbloqueadas


@estudiante_bp.get("/")
@rol_requerido("estudiante")
def panel():
    modulos = Modulo.query.filter_by(activo=True).order_by(Modulo.id.asc()).all()
    return render_template("estudiante/panel.html", modulos=modulos)


@estudiante_bp.get("/modulo/<int:modulo_id>/leccion")
@rol_requerido("estudiante")
def ver_leccion(modulo_id: int):
    modulo = Modulo.query.get_or_404(modulo_id)
    if not modulo.activo:
        abort(404)
    if not (modulo.video_leccion or "").strip():
        return redirect(url_for("estudiante.ver_modulo", modulo_id=modulo.id))

    video = modulo.video_leccion.strip()
    es_youtube = ("youtube.com" in video) or ("youtu.be" in video)
    embed_url = video
    # Si es una ruta local relativa (ej. numeros.mp4), servir desde static/videos.
    if not es_youtube and not video.startswith(("http://", "https://", "/")):
        video = url_for("static", filename=f"videos/{video}")
    if es_youtube:
        # Convierte enlaces comunes de YouTube a formato embed.
        import re
        m = re.search(r"(?:v=|youtu\.be/|embed/)([A-Za-z0-9_-]{6,})", video)
        if m:
            embed_url = f"https://www.youtube-nocookie.com/embed/{m.group(1)}"
        else:
            embed_url = video.replace("youtube.com", "youtube-nocookie.com")

    nombres_video = {
        "numeros.mp4": "El Sonido de los Números",
        "vocales.mp4": "Las Vocales",
    }
    nombre_archivo = modulo.video_leccion.strip().rsplit("/", 1)[-1].rsplit("\\", 1)[-1].lower()
    video_titulo = nombres_video.get(nombre_archivo) or modulo.nombre

    return render_template(
        "estudiante/leccion.html",
        modulo=modulo,
        video_url=video,
        video_embed_url=embed_url,
        es_youtube=es_youtube,
        video_titulo=video_titulo,
    )


@estudiante_bp.get("/modulo/<int:modulo_id>")
@rol_requerido("estudiante")
def ver_modulo(modulo_id: int):
    estudiante_id = _usuario_id()
    modulo = Modulo.query.get_or_404(modulo_id)
    if not modulo.activo:
        abort(404)

    actividades = sorted([a for a in modulo.actividades if a.activo], key=lambda a: (a.nivel, a.id))
    desbloqueadas = _actividades_desbloqueadas(modulo, estudiante_id)
    items = []
    for actividad in actividades:
        mejor = _mejor_progreso(estudiante_id, actividad.id)
        items.append({"actividad": actividad, "desbloqueada": desbloqueadas.get(actividad.id, True), "mejor": mejor})

    return render_template("estudiante/modulo.html", modulo=modulo, actividades=items)


@estudiante_bp.route("/actividad/<int:actividad_id>", methods=["GET"])
@rol_requerido("estudiante")
def ver_actividad(actividad_id: int):
    estudiante_id = _usuario_id()
    actividad = Actividad.query.get_or_404(actividad_id)
    if not actividad.activo or not actividad.modulo or not actividad.modulo.activo:
        abort(404)

    desbloqueadas = _actividades_desbloqueadas(actividad.modulo, estudiante_id)
    if not desbloqueadas.get(actividad.id, False):
        abort(403)

    preguntas = actividad.preguntas if isinstance(actividad.preguntas, list) else []
    preguntas_limpias = []
    for item in preguntas:
        if not isinstance(item, dict):
            continue
        texto = str(item.get("pregunta") or "").strip()
        opciones = item.get("opciones")
        correcta = str(item.get("correcta") or item.get("respuesta") or "").strip()
        if not texto or not isinstance(opciones, list) or not correcta:
            continue
        opciones_limpias = [str(o).strip() for o in opciones if str(o).strip()]
        if len(opciones_limpias) < 2:
            continue
        preguntas_limpias.append({"pregunta": texto, "opciones": opciones_limpias, "correcta": correcta})

    return render_template("estudiante/actividad.html", actividad=actividad, preguntas=preguntas_limpias)


@estudiante_bp.post("/actividad/<int:actividad_id>/resultado")
@rol_requerido("estudiante")
def guardar_resultado(actividad_id: int):
    estudiante_id = _usuario_id()
    actividad = Actividad.query.get_or_404(actividad_id)
    if not actividad.activo or not actividad.modulo or not actividad.modulo.activo:
        abort(404)

    preguntas = actividad.preguntas if isinstance(actividad.preguntas, list) else []
    total_real = len([p for p in preguntas if isinstance(p, dict)])
    total_real = max(total_real, 1)

    total = request.form.get("total", type=int) or total_real
    correctas = request.form.get("correctas", type=int) or 0
    total = max(1, min(total, total_real))
    correctas = max(0, min(correctas, total))

    porcentaje = _porcentaje(correctas, total)
    aprobado = porcentaje >= 80

    anterior = Progreso.query.filter_by(estudiante_id=estudiante_id, actividad_id=actividad.id).first()
    if anterior:
        anterior.respuestas_correctas = correctas
        anterior.total_preguntas = total
        anterior.porcentaje = porcentaje
        anterior.intentos = (anterior.intentos or 1) + 1
        progreso = anterior
    else:
        progreso = Progreso(
            estudiante_id=estudiante_id,
            actividad_id=actividad.id,
            respuestas_correctas=correctas,
            total_preguntas=total,
            porcentaje=porcentaje,
            intentos=1,
        )
        db.session.add(progreso)

    db.session.commit()

    return render_template(
        "estudiante/resultado.html",
        actividad=actividad,
        correctas=correctas,
        total=total,
        porcentaje=porcentaje,
        aprobado=aprobado,
        intentos=progreso.intentos,
    )
