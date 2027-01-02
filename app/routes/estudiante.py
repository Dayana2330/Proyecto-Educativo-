from __future__ import annotations

from datetime import datetime
import json
import re

from flask import Blueprint, abort, redirect, render_template, request, session, url_for

from app.extensions import db
from app.models import Actividad, Modulo, Nivel, Progreso, Tema, TemaItem
from app.seguridad import rol_requerido

estudiante_bp = Blueprint("estudiante", __name__, url_prefix="/estudiante")

UMBRAL_APROBACION_DEFECTO = 80


@estudiante_bp.after_request
def _evitar_cache_vistas_estudiante(respuesta):
    """La vista del estudiante siempre debe reflejar los cambios del admin."""
    if respuesta.mimetype == "text/html":
        respuesta.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        respuesta.headers["Pragma"] = "no-cache"
        respuesta.headers["Expires"] = "0"
    return respuesta

NOMBRES_VIDEO_LEGADO = {
    "numeros.mp4": "El Sonido de los Números",
    "vocales.mp4": "Las Vocales",
}


def _usuario_id() -> int:
    return int(session["usuario_id"])


def _porcentaje(correctas: int, total: int) -> int:
    """Porcentaje proporcional al total real de preguntas, redondeado como Math.round."""
    if total <= 0:
        return 0
    correctas = max(0, min(int(correctas), int(total)))
    return int((correctas / total) * 100 + 0.5)


def _normalizar_respuesta(valor) -> str:
    if valor is None:
        return ""
    return str(valor).strip().lower()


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


def _umbral_nivel(nivel: Nivel | None) -> int:
    if nivel is None:
        return UMBRAL_APROBACION_DEFECTO
    valor = nivel.puntaje_minimo_aprobacion
    if valor is None:
        return UMBRAL_APROBACION_DEFECTO
    try:
        return max(0, min(100, int(valor)))
    except (TypeError, ValueError):
        return UMBRAL_APROBACION_DEFECTO


def _actividad_aprobada(estudiante_id: int, actividad_id: int, umbral: int = UMBRAL_APROBACION_DEFECTO) -> bool:
    mejor = _mejor_progreso(estudiante_id, actividad_id)
    return bool(mejor and float(mejor.porcentaje or 0) >= umbral)


def _preguntas_limpias(actividad: Actividad) -> list[dict]:
    """Preguntas válidas de la actividad, tal como se muestran al estudiante."""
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
    return preguntas_limpias


def _total_preguntas_actividad(actividad: Actividad) -> int:
    return max(len(_preguntas_limpias(actividad)), 1)


def _niveles_modulo_ordenados(modulo: Modulo) -> list[Nivel]:
    return (
        Nivel.query.filter_by(modulo_id=modulo.id)
        .order_by(Nivel.orden.asc(), Nivel.numero.asc(), Nivel.id.asc())
        .all()
    )


def _final_valida(nivel: Nivel | None) -> Actividad | None:
    """Actividad final activa y perteneciente al mismo módulo del nivel."""
    if nivel is None:
        return None
    final = nivel.actividad_final
    if final is not None and final.activo and final.modulo_id == nivel.modulo_id:
        return final
    return None


def _nivel_tiene_contenido(nivel: Nivel) -> bool:
    if (nivel.video_leccion or "").strip():
        return True
    if _final_valida(nivel) is not None:
        return True
    for tema in nivel.temas:
        for item in tema.items:
            if item.tipo == "video" and (item.video_url or "").strip():
                return True
            if item.tipo == "actividad" and item.actividad is not None and item.actividad.activo:
                return True
    # Compatibilidad: actividades asignadas desde el banco con el campo legado "nivel".
    if (
        Actividad.query.filter_by(
            modulo_id=nivel.modulo_id, nivel=nivel.numero, activo=True
        ).first()
        is not None
    ):
        return True
    return False


def _niveles_con_contenido(modulo: Modulo) -> list[Nivel]:
    return [n for n in _niveles_modulo_ordenados(modulo) if _nivel_tiene_contenido(n)]


def _ruta_nivel(nivel: Nivel) -> tuple[list[dict], list[dict], dict | None]:
    """Construye la ruta del nivel desde una única colección ordenada de TemaItem.

    Devuelve ``(bloques, pasos, final_paso)``. Los ítems de cada tema se leen en
    una sola consulta ordenada por ``Tema.orden, Tema.id, TemaItem.orden,
    TemaItem.id``, sin separar videos de actividades, de modo que la posición de
    cada ítem se respeta exactamente. La Actividad Final se separa como último
    paso destacado del nivel.
    """
    pasos: list[dict] = []
    bloques: list[dict] = []
    actividades_vistas: set[int] = set()
    hay_video = False

    temas = (
        Tema.query.filter_by(nivel_id=nivel.id)
        .order_by(Tema.orden.asc(), Tema.id.asc())
        .all()
    )
    items_por_tema: dict[int, list[TemaItem]] = {tema.id: [] for tema in temas}
    if temas:
        items_ordenados = (
            TemaItem.query.join(Tema, TemaItem.tema_id == Tema.id)
            .filter(Tema.nivel_id == nivel.id)
            .order_by(
                Tema.orden.asc(),
                Tema.id.asc(),
                TemaItem.orden.asc(),
                TemaItem.id.asc(),
            )
            .all()
        )
        for item in items_ordenados:
            items_por_tema.setdefault(item.tema_id, []).append(item)

    for numero_tema, tema in enumerate(temas, start=1):
        items_bloque: list[dict] = []
        for item in items_por_tema.get(tema.id, []):
            if item.tipo == "video":
                url = (item.video_url or "").strip()
                if not url:
                    continue
                paso = {
                    "tipo": "video",
                    "titulo": (item.titulo or "").strip() or "Video",
                    "video_url": url,
                    "tema": tema.titulo,
                    "tema_numero": numero_tema,
                    "item_id": item.id,
                    "es_final": False,
                }
                pasos.append(paso)
                items_bloque.append(paso)
                hay_video = True
            elif item.tipo == "actividad":
                actividad = item.actividad
                if actividad is None or not actividad.activo:
                    continue
                if actividad.id in actividades_vistas:
                    continue
                actividades_vistas.add(actividad.id)
                paso = {
                    "tipo": "actividad",
                    "actividad": actividad,
                    "titulo": actividad.titulo,
                    "tema": tema.titulo,
                    "tema_numero": numero_tema,
                    "es_final": False,
                }
                pasos.append(paso)
                items_bloque.append(paso)
        bloques.append({"tema": tema, "titulo": tema.titulo, "pasos": items_bloque})

    video_legado = (nivel.video_leccion or "").strip()
    if not hay_video and video_legado:
        paso_legado = {
            "tipo": "video",
            "titulo": "",
            "video_url": video_legado,
            "tema": None,
            "tema_numero": None,
            "item_id": None,
            "es_final": False,
        }
        pasos.insert(0, paso_legado)
        bloques.insert(
            0,
            {"tema": None, "titulo": "Lección del nivel", "pasos": [paso_legado]},
        )

    # Actividades legadas asignadas desde el banco (campo Actividad.nivel).
    legadas = (
        Actividad.query.filter_by(
            modulo_id=nivel.modulo_id, nivel=nivel.numero, activo=True
        )
        .order_by(Actividad.orden.asc(), Actividad.id.asc())
        .all()
    )
    items_legadas: list[dict] = []
    for actividad in legadas:
        if actividad.id in actividades_vistas:
            continue
        actividades_vistas.add(actividad.id)
        paso = {
            "tipo": "actividad",
            "actividad": actividad,
            "titulo": actividad.titulo,
            "tema": None,
            "tema_numero": None,
            "es_final": False,
        }
        pasos.append(paso)
        items_legadas.append(paso)
    if items_legadas:
        bloques.append(
            {
                "tema": None,
                "titulo": "Actividades del nivel",
                "pasos": items_legadas,
            }
        )

    # Actividad final del nivel: siempre se muestra al final del recorrido.
    final = _final_valida(nivel)
    final_paso = None
    if final is not None:
        pasos = [
            paso
            for paso in pasos
            if not (paso["tipo"] == "actividad" and paso["actividad"].id == final.id)
        ]
        for bloque in bloques:
            bloque["pasos"] = [
                paso
                for paso in bloque["pasos"]
                if not (paso["tipo"] == "actividad" and paso["actividad"].id == final.id)
            ]
        bloques = [
            bloque
            for bloque in bloques
            if bloque["tema"] is not None or bloque["pasos"]
        ]
        final_paso = {
            "tipo": "actividad",
            "actividad": final,
            "titulo": final.titulo,
            "tema": None,
            "tema_numero": None,
            "es_final": True,
        }
        pasos.append(final_paso)

    for indice, paso in enumerate(pasos):
        paso["indice"] = indice

    return bloques, pasos, final_paso


def _secuencia_nivel(nivel: Nivel) -> list[dict]:
    """Pasos ordenados del nivel: videos y actividades intercalados en orden exacto."""
    return _ruta_nivel(nivel)[1]


def _url_paso(modulo: Modulo, nivel: Nivel | None, paso: dict) -> str:
    """URL directa del paso lineal (video o actividad) dentro de la ruta del nivel."""
    if paso["tipo"] == "video":
        return url_for(
            "estudiante.ver_leccion",
            modulo_id=modulo.id,
            nivel=nivel.numero if nivel is not None else None,
            paso=paso.get("indice", 0),
            anunciar=1,
        )
    return url_for(
        "estudiante.ver_actividad",
        actividad_id=paso["actividad"].id,
        secuencia=1,
        paso=paso.get("indice"),
        anunciar=1,
    )


def _texto_contexto_accesible(
    nivel_numero: int | None,
    paso: dict | None,
    paso_actual: int,
    total_pasos: int,
) -> str:
    """Texto accesible: Nivel 1 • Tema 1: [Tema] • Paso 1 de 4."""
    partes: list[str] = []
    if nivel_numero:
        partes.append(f"Nivel {nivel_numero}")
    if paso is not None and paso.get("es_final"):
        partes.append("Actividad Final")
    else:
        tema = paso.get("tema") if paso is not None else None
        tema_numero = paso.get("tema_numero") if paso is not None else None
        if tema:
            tema_texto = str(tema).strip()
            if tema_numero and not tema_texto.lower().startswith("tema"):
                partes.append(f"Tema {tema_numero}: {tema_texto}")
            else:
                partes.append(tema_texto)
    if total_pasos:
        partes.append(f"Paso {paso_actual} de {total_pasos}")
    return " • ".join(partes)


def _actividades_de_pasos(pasos: list[dict]) -> list[dict]:
    return [p for p in pasos if p["tipo"] == "actividad"]


def _nivel_de_actividad(actividad: Actividad) -> Nivel | None:
    """Encuentra el nivel al que pertenece una actividad (final, secuencia o legado)."""
    nivel = (
        Nivel.query.filter_by(modulo_id=actividad.modulo_id, actividad_final_id=actividad.id)
        .order_by(Nivel.orden.asc(), Nivel.numero.asc(), Nivel.id.asc())
        .first()
    )
    if nivel is not None:
        return nivel

    item = (
        TemaItem.query.join(Tema, TemaItem.tema_id == Tema.id)
        .join(Nivel, Tema.nivel_id == Nivel.id)
        .filter(
            TemaItem.tipo == "actividad",
            TemaItem.actividad_id == actividad.id,
            Nivel.modulo_id == actividad.modulo_id,
        )
        .order_by(Nivel.orden.asc(), Nivel.numero.asc(), Nivel.id.asc(), TemaItem.id.asc())
        .first()
    )
    if item is not None and item.tema is not None:
        return item.tema.nivel

    if actividad.nivel is not None:
        nivel = Nivel.query.filter_by(
            modulo_id=actividad.modulo_id, numero=actividad.nivel
        ).first()
        if nivel is not None:
            return nivel
    return None


def _nivel_aprobado(nivel: Nivel, estudiante_id: int) -> bool:
    """Un nivel se aprueba con su Actividad Final; sin ella, con sus actividades."""
    final = _final_valida(nivel)
    if final is not None:
        return _actividad_aprobada(estudiante_id, final.id, _umbral_nivel(nivel))

    pasos = _secuencia_nivel(nivel)
    actividades = [p["actividad"] for p in _actividades_de_pasos(pasos)]
    if actividades:
        return all(
            _actividad_aprobada(estudiante_id, a.id, UMBRAL_APROBACION_DEFECTO)
            for a in actividades
        )
    # Un nivel sin contenido no bloquea el avance (compatibilidad con datos previos).
    return True


def _estado_niveles(modulo: Modulo, estudiante_id: int) -> dict[int, dict]:
    """Calcula desbloqueo y aprobación de cada nivel en el orden del módulo."""
    estado: dict[int, dict] = {}
    anterior_aprobado = True
    for nivel in _niveles_modulo_ordenados(modulo):
        desbloqueado = anterior_aprobado
        aprobado = _nivel_aprobado(nivel, estudiante_id)
        estado[nivel.id] = {
            "nivel": nivel,
            "desbloqueado": desbloqueado,
            "aprobado": aprobado,
        }
        anterior_aprobado = aprobado
    return estado


def _nivel_desbloqueado(nivel: Nivel, estudiante_id: int) -> bool:
    estado = _estado_niveles(nivel.modulo, estudiante_id)
    info = estado.get(nivel.id)
    if info is not None:
        return bool(info["desbloqueado"])
    return nivel.numero == 1


def _nivel_y_acceso_actividad(actividad: Actividad, estudiante_id: int) -> tuple[Nivel | None, bool]:
    """Devuelve el nivel de la actividad y si el estudiante puede acceder a ella."""
    nivel = _nivel_de_actividad(actividad)
    if nivel is not None:
        return nivel, _nivel_desbloqueado(nivel, estudiante_id)
    desbloqueadas = _actividades_desbloqueadas(actividad.modulo, estudiante_id)
    return None, bool(desbloqueadas.get(actividad.id, False))


def _actividades_desbloqueadas(modulo: Modulo, estudiante_id: int) -> dict[int, bool]:
    estado = _estado_niveles(modulo, estudiante_id)
    desbloqueadas: dict[int, bool] = {}
    for info in estado.values():
        nivel = info["nivel"]
        for paso in _secuencia_nivel(nivel):
            if paso["tipo"] == "actividad":
                desbloqueadas[paso["actividad"].id] = bool(info["desbloqueado"])
    return desbloqueadas


def _estrellas_modulo(modulo: Modulo, estudiante_id: int) -> int:
    """Total de estrellas coleccionadas en las actividades activas del módulo."""
    actividades: dict[int, Actividad] = {}
    for nivel in _niveles_con_contenido(modulo):
        for paso in _secuencia_nivel(nivel):
            if paso["tipo"] == "actividad":
                actividades[paso["actividad"].id] = paso["actividad"]
    total = 0
    for actividad in actividades.values():
        mejor = _mejor_progreso(estudiante_id, actividad.id)
        if mejor:
            total += _estrellas(float(mejor.porcentaje or 0))
    return total


def _resumen_nivel(
    nivel: Nivel,
    estudiante_id: int,
    desbloqueado: bool | None = None,
) -> dict:
    pasos = _secuencia_nivel(nivel)
    actividades = _actividades_de_pasos(pasos)
    umbral_final = _umbral_nivel(nivel)
    final = _final_valida(nivel)

    total_correctas = 0
    total_preguntas = 0
    tiene_intento = False
    completadas = 0
    for paso in actividades:
        actividad = paso["actividad"]
        mejor = _mejor_progreso(estudiante_id, actividad.id)
        total_preg = _total_preguntas_actividad(actividad)
        umbral = umbral_final if paso.get("es_final") else UMBRAL_APROBACION_DEFECTO
        if mejor and float(mejor.porcentaje or 0) >= umbral:
            completadas += 1

    if final is not None:
        # El porcentaje y las estrellas del nivel se rigen por la Actividad Final.
        mejor_final = _mejor_progreso(estudiante_id, final.id)
        total_preguntas = _total_preguntas_actividad(final)
        if mejor_final:
            tiene_intento = True
            total_correctas = min(
                int(mejor_final.respuestas_correctas or 0),
                total_preguntas,
            )
        porcentaje = _porcentaje(total_correctas, total_preguntas)
    else:
        for paso in actividades:
            actividad = paso["actividad"]
            mejor = _mejor_progreso(estudiante_id, actividad.id)
            total_preg = _total_preguntas_actividad(actividad)
            total_preguntas += total_preg
            if mejor:
                tiene_intento = True
                total_correctas += min(
                    int(mejor.respuestas_correctas or 0),
                    total_preg,
                )
        porcentaje = _porcentaje(total_correctas, total_preguntas) if actividades else 0.0

    estrellas = _estrellas(porcentaje) if tiene_intento else 0
    if desbloqueado is None:
        desbloqueado = _nivel_desbloqueado(nivel, estudiante_id)
    aprobado = _nivel_aprobado(nivel, estudiante_id)
    titulo = f"Nivel {nivel.numero} - {nivel.nombre}" if nivel.nombre else f"Nivel {nivel.numero}"
    primer_paso = pasos[0] if pasos else None
    url_inicio = _url_paso(nivel.modulo, nivel, primer_paso) if primer_paso is not None else None

    return {
        "numero": nivel.numero,
        "url_inicio": url_inicio,
        "total_pasos": len(pasos),
        "nombre": nivel.nombre,
        "descripcion": nivel.descripcion or "",
        "titulo": titulo,
        "cantidad": len(actividades),
        "tiene_contenido": bool(pasos),
        "desbloqueado": bool(desbloqueado),
        "aprobado": bool(aprobado),
        "porcentaje": porcentaje,
        "tiene_intento": tiene_intento,
        "estrellas": estrellas,
        "medalla": _medalla(estrellas),
        "total_correctas": total_correctas,
        "total_preguntas": total_preguntas,
        "completadas": completadas,
        "total": len(actividades),
        "umbral_final": umbral_final,
    }


def _niveles_modulo(modulo: Modulo, estudiante_id: int) -> list[dict]:
    """Resumen de todos los niveles del módulo en el orden definido por el admin."""
    estado = _estado_niveles(modulo, estudiante_id)
    resumenes = []
    for nivel in _niveles_modulo_ordenados(modulo):
        info = estado.get(nivel.id, {})
        resumenes.append(
            _resumen_nivel(
                nivel,
                estudiante_id,
                desbloqueado=info.get("desbloqueado", nivel.numero == 1),
            )
        )
    return resumenes


def _preparar_video(video_fuente: str | None) -> dict:
    """Normaliza la URL/archivo del video y detecta YouTube/Vimeo/Drive para incrustar."""
    video = (video_fuente or "").strip()
    sin_video = not video
    es_youtube = ("youtube.com" in video) or ("youtu.be" in video)
    es_drive = "drive.google.com" in video
    es_vimeo = "vimeo.com" in video
    embed_url = video

    if not (es_youtube or es_drive or es_vimeo) and not video.startswith(("http://", "https://", "/")):
        nombre_archivo_video = video.replace("\\", "/").rsplit("/", 1)[-1]
        video = url_for("static", filename=f"videos/{nombre_archivo_video}")

    if es_youtube:
        m = re.search(r"(?:v=|youtu\.be/|embed/|shorts/|live/)([A-Za-z0-9_-]{6,})", video)
        if m:
            embed_url = f"https://www.youtube-nocookie.com/embed/{m.group(1)}"
        else:
            embed_url = video.replace("youtube.com", "youtube-nocookie.com")
    elif es_drive:
        m = re.search(r"/file/d/([A-Za-z0-9_-]+)", video) or re.search(
            r"[?&]id=([A-Za-z0-9_-]+)", video
        )
        if m:
            embed_url = f"https://drive.google.com/file/d/{m.group(1)}/preview"
        else:
            embed_url = video
    elif es_vimeo:
        m = re.search(r"vimeo\.com/(?:.*?/)?(\d+)", video)
        if m:
            embed_url = f"https://player.vimeo.com/video/{m.group(1)}"
        else:
            embed_url = video

    return {
        "video_url": video,
        "video_embed_url": embed_url,
        "es_youtube": es_youtube or es_drive or es_vimeo,
        "sin_video": sin_video,
    }


def _titulo_video(paso: dict, nivel: Nivel, modulo: Modulo) -> str:
    titulo = (paso.get("titulo") or "").strip()
    if titulo:
        return titulo
    nombre_archivo = (paso.get("video_url") or "").replace("\\", "/").rsplit("/", 1)[-1].lower()
    return NOMBRES_VIDEO_LEGADO.get(nombre_archivo) or f"Nivel {nivel.numero} - {modulo.nombre}"


def _siguiente_url_paso(modulo: Modulo, nivel: Nivel, siguiente: dict | None) -> tuple[str, str]:
    """Devuelve (url, texto_boton) para continuar con el siguiente paso exacto."""
    if siguiente is None:
        return (
            url_for("estudiante.ver_niveles", modulo_id=modulo.id),
            "Finalizar y volver a niveles",
        )
    return (
        _url_paso(modulo, nivel, siguiente),
        "Continuar / Siguiente",
    )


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

    estudiante_id = _usuario_id()
    niveles = _niveles_con_contenido(modulo)
    nivel_num = request.args.get("nivel", type=int)
    nivel_obj = next((n for n in niveles if n.numero == nivel_num), None)
    if nivel_obj is None:
        if not niveles:
            return redirect(url_for("estudiante.ver_niveles", modulo_id=modulo.id))
        nivel_obj = niveles[0]

    if not _nivel_desbloqueado(nivel_obj, estudiante_id):
        return redirect(url_for("estudiante.ver_niveles", modulo_id=modulo.id))

    pasos = _secuencia_nivel(nivel_obj)
    total_pasos = len(pasos)
    paso = request.args.get("paso", type=int)
    if paso is None:
        paso = 0

    if total_pasos == 0:
        return render_template(
            "estudiante/leccion.html",
            modulo=modulo,
            video_url="",
            video_embed_url="",
            es_youtube=False,
            video_titulo=f"Nivel {nivel_obj.numero} - {modulo.nombre}",
            sin_video=True,
            nivel=nivel_obj.numero,
            actividad_id=None,
            siguiente_url=url_for("estudiante.ver_niveles", modulo_id=modulo.id),
            texto_siguiente="Volver a niveles",
            paso_actual=0,
            total_pasos=0,
            es_final=False,
            tema=None,
            tema_numero=None,
            contexto_accesible=_texto_contexto_accesible(
                nivel_obj.numero, None, 0, 0
            ),
        )

    if paso < 0 or paso >= total_pasos:
        return redirect(
            url_for("estudiante.ver_leccion", modulo_id=modulo.id, nivel=nivel_obj.numero)
        )

    actual = pasos[paso]
    if actual["tipo"] == "actividad":
        return redirect(
            url_for(
                "estudiante.ver_actividad",
                actividad_id=actual["actividad"].id,
                secuencia=1,
                paso=paso,
            )
        )

    siguiente = pasos[paso + 1] if paso + 1 < total_pasos else None
    siguiente_url, texto_siguiente = _siguiente_url_paso(modulo, nivel_obj, siguiente)
    info_video = _preparar_video(actual.get("video_url"))
    actividad_siguiente = siguiente["actividad"] if siguiente and siguiente["tipo"] == "actividad" else None
    paso_actual = paso + 1

    return render_template(
        "estudiante/leccion.html",
        modulo=modulo,
        video_url=info_video["video_url"],
        video_embed_url=info_video["video_embed_url"],
        es_youtube=info_video["es_youtube"],
        video_titulo=_titulo_video(actual, nivel_obj, modulo),
        sin_video=info_video["sin_video"],
        nivel=nivel_obj.numero,
        actividad_id=actividad_siguiente.id if actividad_siguiente else None,
        siguiente_url=siguiente_url,
        texto_siguiente=texto_siguiente,
        paso_actual=paso_actual,
        total_pasos=total_pasos,
        es_final=bool(actual.get("es_final")),
        tema=actual.get("tema"),
        tema_numero=actual.get("tema_numero"),
        contexto_accesible=_texto_contexto_accesible(
            nivel_obj.numero, actual, paso_actual, total_pasos
        ),
    )


@estudiante_bp.get("/modulo/<int:modulo_id>")
@estudiante_bp.get("/modulo/<int:modulo_id>/nivel/<int:nivel>")
@rol_requerido("estudiante")
def iniciar_actividades(modulo_id: int, nivel: int | None = None):
    """Entra directamente al primer paso lineal del nivel (sin pantalla intermedia)."""
    modulo = Modulo.query.get_or_404(modulo_id)
    if not modulo.activo:
        abort(404)

    estudiante_id = _usuario_id()
    niveles = _niveles_modulo_ordenados(modulo)
    if not niveles:
        return redirect(url_for("estudiante.ver_niveles", modulo_id=modulo.id))

    nivel_obj = None
    if nivel is not None:
        nivel_obj = next((n for n in niveles if n.numero == nivel), None)
        if nivel_obj is None:
            abort(404)
    else:
        nivel_obj = next(
            (
                n
                for n in niveles
                if _nivel_tiene_contenido(n) and _nivel_desbloqueado(n, estudiante_id)
            ),
            next((n for n in niveles if _nivel_tiene_contenido(n)), niveles[0]),
        )

    if not _nivel_desbloqueado(nivel_obj, estudiante_id):
        return redirect(url_for("estudiante.ver_niveles", modulo_id=modulo.id))

    pasos = _secuencia_nivel(nivel_obj)
    if not pasos:
        return redirect(url_for("estudiante.ver_niveles", modulo_id=modulo.id))

    return redirect(_url_paso(modulo, nivel_obj, pasos[0]))


def _contexto_actividad(actividad: Actividad, nivel: Nivel | None) -> dict:
    """Calcula posición lineal, tema, actividad final y siguiente paso del nivel."""
    pasos = _secuencia_nivel(nivel) if nivel is not None else []
    actividades = _actividades_de_pasos(pasos)
    ids_actividades = [p["actividad"].id for p in actividades]

    if actividad.id in ids_actividades:
        posicion = ids_actividades.index(actividad.id) + 1
        total = len(ids_actividades)
    else:
        # Respaldo legado cuando la actividad no está en la secuencia del nivel.
        posicion = 1
        total = 1

    es_final = bool(
        nivel is not None
        and nivel.actividad_final_id == actividad.id
        and nivel.modulo_id == actividad.modulo_id
    )
    tema_paso = None
    tema_numero = None
    indice_paso = None
    siguiente_paso = None
    if nivel is not None:
        indice_paso = next(
            (
                i
                for i, p in enumerate(pasos)
                if p["tipo"] == "actividad" and p["actividad"].id == actividad.id
            ),
            None,
        )
        if indice_paso is not None:
            paso_actual_obj = pasos[indice_paso]
            tema_paso = paso_actual_obj.get("tema")
            tema_numero = paso_actual_obj.get("tema_numero")
            es_final = bool(paso_actual_obj.get("es_final")) or es_final
            if indice_paso + 1 < len(pasos):
                siguiente_paso = pasos[indice_paso + 1]
        elif es_final:
            # La actividad final no estaba en la secuencia (por ejemplo, inactiva).
            siguiente_paso = None
    elif actividad.nivel is not None:
        legadas = sorted(
            [
                a
                for a in actividad.modulo.actividades
                if a.activo and a.nivel is not None and int(a.nivel) == int(actividad.nivel)
            ],
            key=lambda a: (a.orden or 0, a.id),
        )
        ids_legadas = [a.id for a in legadas]
        if actividad.id in ids_legadas:
            posicion = ids_legadas.index(actividad.id) + 1
            total = len(ids_legadas)
            if posicion < total:
                siguiente_act = legadas[posicion]
                siguiente_paso = {
                    "tipo": "actividad",
                    "actividad": siguiente_act,
                    "titulo": siguiente_act.titulo,
                    "es_final": False,
                }

    total_pasos = len(pasos) if pasos else total
    paso_actual = (indice_paso + 1) if indice_paso is not None else posicion
    nivel_actual = (
        nivel.numero
        if nivel is not None
        else (int(actividad.nivel) if actividad.nivel is not None else None)
    )
    contexto_accesible = _texto_contexto_accesible(
        nivel_actual,
        {
            "tema": tema_paso,
            "tema_numero": tema_numero,
            "es_final": es_final,
        },
        paso_actual,
        total_pasos,
    )

    return {
        "pasos": pasos,
        "indice_paso": indice_paso,
        "posicion": posicion,
        "total": total,
        "paso_actual": paso_actual,
        "total_pasos": total_pasos,
        "es_final": es_final,
        "tema": tema_paso,
        "tema_numero": tema_numero,
        "contexto_accesible": contexto_accesible,
        "siguiente_paso": siguiente_paso,
        "hay_siguiente_paso": siguiente_paso is not None,
        "siguiente_actividad_id": (
            siguiente_paso["actividad"].id
            if siguiente_paso is not None and siguiente_paso["tipo"] == "actividad"
            else None
        ),
        "nivel_actual": nivel_actual,
    }


@estudiante_bp.route("/actividad/<int:actividad_id>", methods=["GET"])
@rol_requerido("estudiante")
def ver_actividad(actividad_id: int):
    estudiante_id = _usuario_id()
    actividad = Actividad.query.get_or_404(actividad_id)
    if not actividad.activo or not actividad.modulo or not actividad.modulo.activo:
        abort(404)

    nivel, permitido = _nivel_y_acceso_actividad(actividad, estudiante_id)
    if not permitido:
        abort(403)

    contexto = _contexto_actividad(actividad, nivel)
    preguntas_limpias = _preguntas_limpias(actividad)
    es_secuencia = (
        request.args.get("secuencia") == "1"
        or contexto["total"] > 1
        or contexto["hay_siguiente_paso"]
    )

    return render_template(
        "estudiante/actividad.html",
        actividad=actividad,
        preguntas=preguntas_limpias,
        nivel_actual=contexto["nivel_actual"],
        posicion_nivel=contexto["posicion"],
        total_en_nivel=contexto["total"],
        paso_actual=contexto["paso_actual"],
        total_pasos=contexto["total_pasos"],
        tema_numero=contexto["tema_numero"],
        contexto_accesible=contexto["contexto_accesible"],
        siguiente_actividad_id=contexto["siguiente_actividad_id"],
        hay_siguiente_paso=contexto["hay_siguiente_paso"],
        es_actividad_final=contexto["es_final"],
        es_secuencia=es_secuencia,
        tema=contexto["tema"],
        puntaje_minimo=(
            _umbral_nivel(nivel)
            if contexto["es_final"] and nivel is not None
            else None
        ),
    )


@estudiante_bp.post("/actividad/<int:actividad_id>/resultado")
@rol_requerido("estudiante")
def guardar_resultado(actividad_id: int):
    estudiante_id = _usuario_id()
    actividad = Actividad.query.get_or_404(actividad_id)
    if not actividad.activo or not actividad.modulo or not actividad.modulo.activo:
        abort(404)

    nivel, permitido = _nivel_y_acceso_actividad(actividad, estudiante_id)
    if not permitido:
        abort(403)
    contexto = _contexto_actividad(actividad, nivel)
    es_final = contexto["es_final"]
    umbral = _umbral_nivel(nivel) if es_final else UMBRAL_APROBACION_DEFECTO

    preguntas = _preguntas_limpias(actividad)
    total_real = len(preguntas)
    # El denominador siempre es el total de preguntas válidas de la actividad.
    total = max(total_real, 1)

    respuestas_raw = request.form.get("respuestas")
    respuestas = None
    if respuestas_raw:
        try:
            respuestas = json.loads(respuestas_raw)
        except (TypeError, ValueError):
            respuestas = None

    # Calificación estricta en servidor: solo se confía en el arreglo de
    # respuestas enviado; cada respuesta incorrecta o ausente suma 0. El campo
    # "correctas" del cliente se ignora para no inflar el puntaje.
    correctas = 0
    if isinstance(respuestas, list) and total_real > 0:
        for indice, pregunta in enumerate(preguntas):
            if indice >= len(respuestas):
                break
            respuesta = respuestas[indice]
            if _normalizar_respuesta(respuesta) == _normalizar_respuesta(pregunta["correcta"]):
                correctas += 1

    porcentaje = _porcentaje(correctas, total)

    anterior = Progreso.query.filter_by(estudiante_id=estudiante_id, actividad_id=actividad.id).first()
    if anterior:
        # Cada intento actualiza el puntaje real de la actividad (sin inflar
        # aciertos ni conservar notas antiguas que oculten el resultado actual).
        anterior.intentos = (anterior.intentos or 1) + 1
        anterior.respuestas_correctas = correctas
        anterior.total_preguntas = total
        anterior.porcentaje = porcentaje
        anterior.fecha_completado = datetime.utcnow()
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

    aprobado_mostrar = porcentaje >= umbral
    siguiente_paso = contexto["siguiente_paso"]
    siguiente_url = None
    if not es_final and siguiente_paso is not None:
        siguiente_url = _url_paso(actividad.modulo, nivel, siguiente_paso)
        # Las actividades normales no muestran resultado.html: guardan el
        # intento en silencio y avanzan directo al siguiente paso de la ruta.
        return redirect(siguiente_url)

    # Solo la Actividad Final (o el último paso de un nivel sin final) muestra
    # la pantalla de resultado con el porcentaje real de este intento.
    resumen_nivel = _resumen_nivel(nivel, estudiante_id) if nivel is not None else None
    total_en_nivel = contexto["total"]
    posicion = contexto["posicion"]

    porcentaje_mostrar = porcentaje
    total_mostrar = total
    correctas_mostrar = correctas
    estrellas_mostrar = _estrellas(porcentaje_mostrar)

    siguiente_nivel = None
    if es_final and aprobado_mostrar and nivel is not None:
        con_contenido = _niveles_con_contenido(actividad.modulo)
        for indice, candidato in enumerate(con_contenido):
            if candidato.id == nivel.id and indice + 1 < len(con_contenido):
                siguiente_nivel = con_contenido[indice + 1]
                break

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
        paso_actual=contexto["paso_actual"],
        total_pasos=contexto["total_pasos"],
        contexto_accesible=contexto["contexto_accesible"],
        resultado_nivel=(total_en_nivel > 1 and not es_final),
        nivel_numero=contexto["nivel_actual"],
        es_actividad_final=es_final,
        puntaje_minimo=umbral,
        siguiente_nivel=siguiente_nivel,
        siguiente_paso=siguiente_paso,
        siguiente_url=siguiente_url,
        hay_siguiente_paso=bool(siguiente_url),
    )
