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


def _estrellas(porcentaje: float) -> int:
    """Recompensa coleccionable por nivel, sin columnas nuevas en la BD."""
    if porcentaje >= 95:
        return 3
    if porcentaje >= 80:
        return 2
    if porcentaje > 0:
        return 1
    return 0


def _medalla(estrellas: int) -> str | None:
    return {3: "oro", 2: "plata", 1: "bronce"}.get(estrellas)


def _mejor_progreso(estudiante_id: int, actividad_id: int) -> Progreso | None:
    return (
        Progreso.query.filter_by(estudiante_id=estudiante_id, actividad_id=actividad_id)
        .order_by(Progreso.porcentaje.desc(), Progreso.fecha_completado.desc())
        .first()
    )


def _actividad_aprobada(estudiante_id: int, actividad_id: int) -> bool:
    mejor = _mejor_progreso(estudiante_id, actividad_id)
    return bool(mejor and mejor.porcentaje >= 80)


def _estrellas_modulo(modulo: Modulo, estudiante_id: int) -> int:
    """Total de estrellas coleccionadas en las actividades activas del módulo."""
    total = 0
    for actividad in modulo.actividades:
        if not actividad.activo:
            continue
        mejor = _mejor_progreso(estudiante_id, actividad.id)
        if mejor:
            total += _estrellas(mejor.porcentaje)
    return total


def _numeros_nivel(modulo: Modulo) -> list[int]:
    return sorted({a.nivel for a in modulo.actividades if a.activo})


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


def _niveles_modulo(modulo: Modulo, estudiante_id: int) -> list[dict]:
    """Agrupa las actividades activas por nivel para la pantalla de niveles."""
    actividades = sorted(
        [a for a in modulo.actividades if a.activo], key=lambda a: (a.nivel, a.id)
    )
    desbloqueadas = _actividades_desbloqueadas(modulo, estudiante_id)

    por_nivel: dict[int, list[Actividad]] = {}
    for actividad in actividades:
        por_nivel.setdefault(actividad.nivel, []).append(actividad)

    niveles: list[dict] = []
    for numero, items in sorted(por_nivel.items()):
        mejor = None
        for actividad in items:
            progreso = _mejor_progreso(estudiante_id, actividad.id)
            if progreso and (mejor is None or progreso.porcentaje > mejor.porcentaje):
                mejor = progreso

        porcentaje = mejor.porcentaje if mejor else 0
        estrellas = _estrellas(porcentaje)
        niveles.append(
            {
                "numero": numero,
                "titulo": items[0].titulo,
                "cantidad": len(items),
                "desbloqueado": all(desbloqueadas.get(a.id, False) for a in items),
                "aprobado": all(_actividad_aprobada(estudiante_id, a.id) for a in items),
                "porcentaje": porcentaje,
                "tiene_intento": mejor is not None,
                "estrellas": estrellas,
                "medalla": _medalla(estrellas),
            }
        )
    return niveles


def _primera_actividad_nivel(modulo: Modulo, nivel: int | None, estudiante_id: int) -> Actividad | None:
    """Devuelve la primera actividad disponible del nivel (o del primer nivel)."""
    niveles = _numeros_nivel(modulo)
    if nivel is None:
        nivel = niveles[0] if niveles else None
    if nivel is None:
        return None

    actividades = sorted(
        [a for a in modulo.actividades if a.activo and a.nivel == nivel],
        key=lambda a: a.id,
    )
    desbloqueadas = _actividades_desbloqueadas(modulo, estudiante_id)
    return next((a for a in actividades if desbloqueadas.get(a.id, False)), None)


@estudiante_bp.get("/")
@rol_requerido("estudiante")
def panel():
    modulos = Modulo.query.filter_by(activo=True).order_by(Modulo.id.asc()).all()
    return render_template("estudiante/panel.html", modulos=modulos)


@estudiante_bp.get("/modulo/<int:modulo_id>/niveles")
@rol_requerido("estudiante")
def ver_niveles(modulo_id: int):
    modulo = Modulo.query.get_or_404(modulo_id)
    if not modulo.activo:
        abort(404)
    estudiante_id = _usuario_id()
    return render_template(
        "estudiante/niveles.html",
        modulo=modulo,
        niveles=_niveles_modulo(modulo, estudiante_id),
        total_estrellas=_estrellas_modulo(modulo, estudiante_id),
    )


@estudiante_bp.get("/modulo/<int:modulo_id>/leccion")
@rol_requerido("estudiante")
def ver_leccion(modulo_id: int):
    modulo = Modulo.query.get_or_404(modulo_id)
    if not modulo.activo:
        abort(404)

    niveles = _numeros_nivel(modulo)
    nivel = request.args.get("nivel", type=int)
    if nivel not in niveles:
        nivel = niveles[0] if niveles else None

    if not (modulo.video_leccion or "").strip():
        return redirect(url_for("estudiante.iniciar_actividades", modulo_id=modulo.id, nivel=nivel))

    video = modulo.video_leccion.strip()
    es_youtube = ("youtube.com" in video) or ("youtu.be" in video)
    embed_url = video
    # Si es una ruta local relativa (ej. numeros.mp4), servir desde static/videos.
    if not es_youtube and not video.startswith(("http://", "https://", "/")):
        nombre_archivo_video = video.replace("\\", "/").rsplit("/", 1)[-1]
        video = url_for("static", filename=f"videos/{nombre_archivo_video}")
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

    actividad = _primera_actividad_nivel(modulo, nivel, _usuario_id())

    return render_template(
        "estudiante/leccion.html",
        modulo=modulo,
        video_url=video,
        video_embed_url=embed_url,
        es_youtube=es_youtube,
        video_titulo=video_titulo,
        nivel=nivel,
        actividad_id=actividad.id if actividad else None,
    )


@estudiante_bp.get("/modulo/<int:modulo_id>")
@estudiante_bp.get("/modulo/<int:modulo_id>/nivel/<int:nivel>")
@rol_requerido("estudiante")
def iniciar_actividades(modulo_id: int, nivel: int | None = None):
    """Entra directamente a las preguntas de la primera actividad del nivel."""
    modulo = Modulo.query.get_or_404(modulo_id)
    if not modulo.activo:
        abort(404)

    niveles = _numeros_nivel(modulo)
    if nivel is not None and nivel not in niveles:
        abort(404)

    actividad = _primera_actividad_nivel(modulo, nivel, _usuario_id())
    if not actividad:
        return redirect(url_for("estudiante.ver_niveles", modulo_id=modulo.id))

    return redirect(url_for("estudiante.ver_actividad", actividad_id=actividad.id))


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

        pregunta_limpia = {"pregunta": texto, "opciones": opciones_limpias, "correcta": correcta}
        # Campos opcionales para variedad, pistas y explicación (RF03/RF09).
        tipos_validos = {"opcion_multiple", "verdadero_falso", "completar"}
        tipo = str(item.get("tipo") or "").strip()
        if tipo in tipos_validos:
            pregunta_limpia["tipo"] = tipo
        for clave in ("pista", "explicacion", "audio"):
            valor = str(item.get(clave) or "").strip()
            if valor:
                pregunta_limpia[clave] = valor
        preguntas_limpias.append(pregunta_limpia)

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
        estrellas=_estrellas(porcentaje),
        total_estrellas=_estrellas_modulo(actividad.modulo, estudiante_id),
    )
