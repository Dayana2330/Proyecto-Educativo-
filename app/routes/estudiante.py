from __future__ import annotations

from flask import Blueprint, abort, redirect, render_template, request, session, url_for

from app.extensions import db
from app.models import Actividad, Modulo, Nivel, Progreso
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
        if not actividad.activo or actividad.nivel is None:
            continue
        mejor = _mejor_progreso(estudiante_id, actividad.id)
        if mejor:
            total += _estrellas(mejor.porcentaje)
    return total


def _numeros_nivel(modulo: Modulo) -> list[int]:
    return sorted({int(a.nivel) for a in modulo.actividades if a.activo and a.nivel is not None})


def _actividades_nivel_ordenadas(modulo: Modulo, nivel: int) -> list[Actividad]:
    return sorted(
        [a for a in modulo.actividades if a.activo and a.nivel is not None and int(a.nivel) == int(nivel)],
        key=lambda a: (a.orden or 0, a.id),
    )


def _nombre_nivel(modulo_id: int, numero: int) -> str | None:
    nivel = Nivel.query.filter_by(modulo_id=modulo_id, numero=numero).first()
    return nivel.nombre if nivel else None


def _total_preguntas_actividad(actividad: Actividad) -> int:
    preguntas = actividad.preguntas if isinstance(actividad.preguntas, list) else []
    total = len([p for p in preguntas if isinstance(p, dict)])
    return max(total, 1)


def _actividades_desbloqueadas(modulo: Modulo, estudiante_id: int) -> dict[int, bool]:
    """Desbloquea nivel 1 siempre; niveles siguientes si el anterior fue aprobado."""
    activas = [a for a in modulo.actividades if a.activo and a.nivel is not None]
    por_nivel: dict[int, list[Actividad]] = {}
    for actividad in activas:
        por_nivel.setdefault(int(actividad.nivel), []).append(actividad)

    desbloqueadas: dict[int, bool] = {}
    niveles_ordenados = sorted(por_nivel.keys())
    nivel_anterior_aprobado = True
    for nivel in niveles_ordenados:
        items = sorted(por_nivel[nivel], key=lambda a: (a.orden or 0, a.id))
        for actividad in items:
            desbloqueadas[actividad.id] = nivel_anterior_aprobado
        nivel_anterior_aprobado = all(_actividad_aprobada(estudiante_id, a.id) for a in items)

    for actividad in activas:
        desbloqueadas.setdefault(actividad.id, True)
    return desbloqueadas


def _resumen_nivel(modulo: Modulo, numero: int, estudiante_id: int, desbloqueadas: dict[int, bool] | None = None) -> dict:
    actividades = _actividades_nivel_ordenadas(modulo, numero)
    if desbloqueadas is None:
        desbloqueadas = _actividades_desbloqueadas(modulo, estudiante_id)

    total_correctas = 0
    total_preguntas = 0
    tiene_intento = False
    for actividad in actividades:
        mejor = _mejor_progreso(estudiante_id, actividad.id)
        total_preg = _total_preguntas_actividad(actividad)
        total_preguntas += total_preg
        if mejor:
            tiene_intento = True
            total_correctas += min(int(mejor.respuestas_correctas or 0), int(mejor.total_preguntas or total_preg))

    porcentaje = _porcentaje(total_correctas, total_preguntas) if actividades else 0.0
    estrellas = _estrellas(porcentaje) if tiene_intento else 0
    nombre = _nombre_nivel(modulo.id, numero)
    titulo = f"Nivel {numero} - {nombre}" if nombre else f"Nivel {numero}"

    return {
        "numero": numero,
        "nombre": nombre,
        "titulo": titulo,
        "cantidad": len(actividades),
        "desbloqueado": all(desbloqueadas.get(a.id, False) for a in actividades) if actividades else (numero == 1),
        "aprobado": all(_actividad_aprobada(estudiante_id, a.id) for a in actividades) if actividades else False,
        "porcentaje": porcentaje,
        "tiene_intento": tiene_intento,
        "estrellas": estrellas,
        "medalla": _medalla(estrellas),
        "total_correctas": total_correctas,
        "total_preguntas": total_preguntas,
    }


def _niveles_modulo(modulo: Modulo, estudiante_id: int) -> list[dict]:
    """Agrupa las actividades activas por nivel para la pantalla de niveles."""
    numeros = _numeros_nivel(modulo)
    desbloqueadas = _actividades_desbloqueadas(modulo, estudiante_id)
    return [_resumen_nivel(modulo, numero, estudiante_id, desbloqueadas) for numero in numeros]


def _primera_actividad_nivel(modulo: Modulo, nivel: int | None, estudiante_id: int) -> Actividad | None:
    """Devuelve la primera actividad disponible del nivel (o del primer nivel)."""
    niveles = _numeros_nivel(modulo)
    if nivel is None:
        nivel = niveles[0] if niveles else None
    if nivel is None:
        return None

    actividades = _actividades_nivel_ordenadas(modulo, int(nivel))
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
    niveles_data = _niveles_modulo(modulo, estudiante_id)
    total_estrellas = _estrellas_modulo(modulo, estudiante_id)

    nombre = (modulo.nombre or "").strip().lower()
    if "matem" in nombre:
        actividades = sorted([a for a in modulo.actividades if a.activo and a.nivel is not None], key=lambda a: (a.nivel, a.orden or 0, a.id))
        desbloqueadas = _actividades_desbloqueadas(modulo, estudiante_id)
        items = []
        for actividad in actividades:
            mejor = _mejor_progreso(estudiante_id, actividad.id)
            items.append({"actividad": actividad, "desbloqueada": desbloqueadas.get(actividad.id, True), "mejor": mejor})

        niveles = {}
        for item in items:
            nivel = int(item["actividad"].nivel or 1)
            niveles.setdefault(nivel, []).append(item)

        resumen_niveles = {}
        for nivel in (1, 2, 3):
            acts = niveles.get(nivel, [])
            resumen = _resumen_nivel(modulo, nivel, estudiante_id, desbloqueadas) if acts else {
                "numero": nivel, "nombre": _nombre_nivel(modulo.id, nivel), "titulo": f"Nivel {nivel}",
                "cantidad": 0, "desbloqueado": (nivel == 1), "aprobado": False, "porcentaje": 0,
                "tiene_intento": False, "estrellas": 0, "medalla": None, "total_correctas": 0, "total_preguntas": 0,
            }
            # objetivo: primera actividad no aprobada del nivel (para iniciar secuencia)
            objetivo = None
            for i in acts:
                if i["desbloqueada"] and not (i["mejor"] and (i["mejor"].porcentaje or 0) >= 80):
                    objetivo = i["actividad"]
                    break
            if objetivo is None and acts:
                for i in acts:
                    if i["desbloqueada"]:
                        objetivo = i["actividad"]
                        break
            resumen_niveles[nivel] = {
                "desbloqueado": resumen["desbloqueado"],
                "completadas": sum(1 for i in acts if i["mejor"] and (i["mejor"].porcentaje or 0) >= 80),
                "total": len(acts),
                "porcentaje": resumen["porcentaje"],
                "objetivo": objetivo,
                "estrellas": resumen["estrellas"],
            }

        puntos = 0
        for item in items:
            if item["mejor"]:
                puntos += int(item["mejor"].respuestas_correctas or 0) * 10

        return render_template(
            "estudiante/modulo_matematicas.html",
            modulo=modulo,
            actividades=items,
            niveles=niveles,
            resumen_niveles=resumen_niveles,
            puntos=puntos,
            total_estrellas=total_estrellas,
        )

    return render_template(
        "estudiante/niveles.html",
        modulo=modulo,
        niveles=niveles_data,
        total_estrellas=total_estrellas,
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

    # Video por nivel (no por módulo)
    nivel_obj = Nivel.query.filter_by(modulo_id=modulo.id, numero=nivel).first() if nivel is not None else None
    video_fuente = ((nivel_obj.video_leccion if nivel_obj else None) or "").strip()
    if not video_fuente:
        return redirect(url_for("estudiante.iniciar_actividades", modulo_id=modulo.id, nivel=nivel))

    video = video_fuente
    es_youtube = ("youtube.com" in video) or ("youtu.be" in video)
    es_drive = ("drive.google.com" in video)
    embed_url = video
    # Si es una ruta local relativa (ej. numeros.mp4), servir desde static/videos.
    if not (es_youtube or es_drive) and not video.startswith(("http://", "https://", "/")):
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
    elif es_drive:
        import re
        m = re.search(r"/file/d/([A-Za-z0-9_-]+)", video)
        if m:
            embed_url = f"https://drive.google.com/file/d/{m.group(1)}/preview"
        else:
            embed_url = video
    # La plantilla usa es_youtube para decidir iframe vs <video>.
    es_youtube = es_youtube or es_drive

    nombres_video = {
        "numeros.mp4": "El Sonido de los Números",
        "vocales.mp4": "Las Vocales",
    }
    nombre_archivo = video_fuente.rsplit("/", 1)[-1].rsplit("\\", 1)[-1].lower()
    video_titulo = nombres_video.get(nombre_archivo) or (f"Nivel {nivel} - {modulo.nombre}" if nivel is not None else modulo.nombre)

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
    """Entra al nivel y juega sus actividades activas en orden secuencial."""
    modulo = Modulo.query.get_or_404(modulo_id)
    if not modulo.activo:
        abort(404)

    niveles = _numeros_nivel(modulo)
    if nivel is not None and nivel not in niveles:
        abort(404)

    actividad = _primera_actividad_nivel(modulo, nivel, _usuario_id())
    if not actividad:
        return redirect(url_for("estudiante.ver_niveles", modulo_id=modulo.id))

    return redirect(url_for("estudiante.ver_actividad", actividad_id=actividad.id, secuencia=1))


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

    # Contexto de secuencia por nivel (todas las actividades activas del nivel, en orden)
    nivel_actual = int(actividad.nivel) if actividad.nivel is not None else None
    actividades_nivel = _actividades_nivel_ordenadas(actividad.modulo, nivel_actual) if nivel_actual is not None else [actividad]
    ids_nivel = [a.id for a in actividades_nivel]
    try:
        posicion = ids_nivel.index(actividad.id) + 1
    except ValueError:
        posicion = 1
        actividades_nivel = [actividad]
        ids_nivel = [actividad.id]
    total_en_nivel = len(actividades_nivel)
    siguiente_actividad_id = ids_nivel[posicion] if posicion < total_en_nivel else None
    es_secuencia = request.args.get("secuencia") == "1" or total_en_nivel > 1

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
        tipos_validos = {"opcion_multiple", "verdadero_falso", "completar"}
        tipo = str(item.get("tipo") or "").strip()
        if tipo in tipos_validos:
            pregunta_limpia["tipo"] = tipo
        for clave in ("pista", "explicacion", "audio"):
            valor = str(item.get(clave) or "").strip()
            if valor:
                pregunta_limpia[clave] = valor
        preguntas_limpias.append(pregunta_limpia)

    return render_template(
        "estudiante/actividad.html",
        actividad=actividad,
        preguntas=preguntas_limpias,
        nivel_actual=nivel_actual,
        posicion_nivel=posicion,
        total_en_nivel=total_en_nivel,
        siguiente_actividad_id=siguiente_actividad_id,
        es_secuencia=es_secuencia,
    )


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

    # Secuencia por nivel: si hay siguiente actividad, continuar antes de mostrar resultado final
    nivel_actual = int(actividad.nivel) if actividad.nivel is not None else None
    actividades_nivel = _actividades_nivel_ordenadas(actividad.modulo, nivel_actual) if nivel_actual is not None else [actividad]
    ids_nivel = [a.id for a in actividades_nivel]
    try:
        posicion = ids_nivel.index(actividad.id) + 1
    except ValueError:
        posicion = 1
    total_en_nivel = len(actividades_nivel)
    siguiente_actividad_id = ids_nivel[posicion] if posicion < total_en_nivel else None
    viene_de_secuencia = request.form.get("secuencia") == "1" or request.args.get("secuencia") == "1"

    if siguiente_actividad_id and viene_de_secuencia:
        return redirect(url_for("estudiante.ver_actividad", actividad_id=siguiente_actividad_id, secuencia=1))

    # Resultado final (actividad sola o última del nivel): mostrar resumen de nivel acumulado
    resumen_nivel = None
    if nivel_actual is not None:
        resumen_nivel = _resumen_nivel(actividad.modulo, nivel_actual, estudiante_id)

    porcentaje_mostrar = resumen_nivel["porcentaje"] if resumen_nivel and total_en_nivel > 1 else porcentaje
    correctas_mostrar = resumen_nivel["total_correctas"] if resumen_nivel and total_en_nivel > 1 else correctas
    total_mostrar = resumen_nivel["total_preguntas"] if resumen_nivel and total_en_nivel > 1 else total
    aprobado_mostrar = porcentaje_mostrar >= 80
    estrellas_mostrar = _estrellas(porcentaje_mostrar)

    return render_template(
        "estudiante/resultado.html",
        actividad=actividad,
        correctas=correctas_mostrar,
        total=total_mostrar,
        porcentaje=porcentaje_mostrar,
        aprobado=aprobado_mostrar,
        intentos=progreso.intentos,
        estrellas=estrellas_mostrar,
        total_estrellas=_estrellas_modulo(actividad.modulo, estudiante_id),
        resumen_nivel=resumen_nivel,
        total_en_nivel=total_en_nivel,
        posicion_nivel=posicion,
        resultado_nivel=(total_en_nivel > 1),
    )
