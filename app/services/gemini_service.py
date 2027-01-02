"""Ayuda con pistas generadas por Gemini sin revelar respuestas (RF12).

Regla principal: al modelo NUNCA se le envia la opcion correcta ni la
explicacion de la respuesta. Ademas, la salida se revisa en el servidor antes
de mostrarla; si no pasa la revision, se usa la pista escrita por el admin.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import unicodedata
import urllib.error
import urllib.request
from collections import OrderedDict
from typing import Any

from flask import current_app

MAX_PISTAS = 3
MODELO_POR_DEFECTO = "gemini-3.5-flash-lite"
URL_GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"

SYSTEM_PROMPT = """Eres un maestro amable que acompana a un nino de 6 a 9 anos CON DISCAPACIDAD VISUAL.
El nino NO puede ver ni leer texto escrito: solo oye y puede tocar o moverse.
Reglas obligatorias:
1. NUNCA digas ni insinues la respuesta correcta: ni la letra, ni el numero, ni el texto de la opcion correcta, ni la posicion de esa opcion.
2. NUNCA uses frases como "la respuesta es", "es la", "la correcta", "marca", "elige la" ni nombres la opcion ganadora.
3. NUNCA uses palabras de vista, imagen o posicion: mirar, ver, ojos, dibujo, dibujar, imagen, foto, pantalla, color, forma, parece, palitos, puntito, delgada, escribir, leer, senalar, izquierda, derecha, arriba, abajo, delanteras, traseras.
4. Usa SOLO sonidos, palabras dichas en voz alta, ritmo, tacto o movimientos sencillos: repetir, escuchar, dar palmas, separar sonidos, tocar algo, dar un paso.
5. Si hablas de una letra o un numero, habla SOLO de como suena, nunca de como se ve o se dibuja.
6. Escribe como maximo 2 frases cortas, con menos de 25 palabras, en espanol simple y sin tildes. Evita adivinanzas enredadas. Menciona algo concreto de ESTA pregunta o de sus opciones para que la pista sea unica; no des una frase general que sirva para cualquier pregunta.
7. Si el nino ya eligio una opcion equivocada, habla solo del sonido de esa opcion y de por que no encaja, sin decir cual es la correcta.
8. Si no puedes ayudar sin revelar la respuesta, da una pista general sobre el tema usando solo el oido.
9. NUNCA repitas una pista anterior ni uses la misma idea o las mismas palabras. Cada pista debe ensenar algo nuevo o proponer una accion distinta.
10. Responde unicamente con un objeto JSON: {"pista": "texto de la pista"}. Sin explicaciones adicionales."""

INSTRUCCIONES_NIVEL = {
    1: "Pista 1 de 3: invita a escuchar con calma la pregunta y a repetir las palabras en voz alta. Solo oido, sin acercarse a la respuesta.",
    2: "Pista 2 de 3: propone una accion sonora o tactil diferente (separar la palabra en sonidos, dar palmas por cada sonido, tocar algo al hablar, comparar dos sonidos). Nada de ver ni dibujar.",
    3: "Pista 3 de 3: ayuda a descartar la opcion que el nino eligio, o a comparar dos opciones por su sonido, sin decir cual es la correcta y sin repetir las pistas anteriores.",
}

# Palabras prohibidas para garantizar accesibilidad visual (solo se usa oido, voz y tacto).
REFERENCIAS_VISUALES = (
    r"mirar|mira|miras|mirada|mirada|ver|ves|vemos|vista|ojo|ojos|observa|observar",
    r"dibujar|dibuja|dibujo|dibujito|imagen|foto|fotografia|pantalla|figura|dibujada",
    r"color|colores|forma|formas|parece|techo|casita|peine|palito|palitos|raya|linea|puntito",
    r"delgada|delgado|ancho|ancha|escrito|escribir|escribe|leer|lee|senalar|senala|apuntar|apunta",
    r"izquierda|derecha|arriba|abajo|delanteras|traseras|frente a|detras de|senalar con el dedo",
)

PISTAS_BASE_AUDITIVAS = (
    "Escucha la pregunta con calma y repite las palabras en voz alta.",
    "Di la palabra despacio y separa cada sonido con la voz.",
    "Escucha cada opcion en voz alta y piensa cual encaja con lo que preguntan.",
)

PALABRAS_COMUNES = frozenset({
    "a", "al", "antes", "como", "con", "de", "del", "di", "dice", "el", "en", "es",
    "escucha", "fijate", "la", "las", "lo", "los", "muy", "no", "o", "para", "pista",
    "piensa", "por", "primero", "que", "sal", "sale", "si", "sonido", "suena", "tu",
    "un", "una", "vas", "voz", "alta", "despacio", "boca", "palabra", "abres",
})

FRASES_PROHIBIDAS = (
    "la respuesta",
    "respuesta correcta",
    "es la correcta",
    "es el correcto",
    "opcion correcta",
    "la letra es",
    "marca la",
    "selecciona la",
    "primera opcion",
    "segunda opcion",
    "tercera opcion",
    "cuarta opcion",
    "quinta opcion",
    "la primera es",
    "la segunda es",
    "la tercera es",
)

_CACHE: OrderedDict[str, tuple[str, bool]] = OrderedDict()
_CACHE_LOCK = threading.Lock()
_CACHE_MAX = 200

_VARIANTES: dict[str, int] = {}
_VARIANTE_LOCK = threading.Lock()
_MAX_VARIANTES = 4

_HISTORIAL: OrderedDict[str, list[str]] = OrderedDict()
_MAX_HISTORIAL_PREGUNTAS = 100
_MAX_HISTORIAL_PISTAS = 8

_HISTORIAL_RECIENTE: list[str] = []
_MAX_HISTORIAL_RECIENTE = 24


def _sin_tildes(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFKD", str(texto or ""))
    return "".join(c for c in descompuesto if not unicodedata.combining(c)).casefold()


def _limpiar_texto(texto: str) -> str:
    limpio = re.sub(r"[`*_#]+", "", str(texto or ""))
    limpio = " ".join(limpio.split()).strip()[:180]
    if not limpio:
        return ""
    limpio = limpio[0].upper() + limpio[1:]
    if limpio[-1] not in ".!?":
        limpio += "."
    return limpio


def _revela_respuesta(candidato: str, correcta: str) -> bool:
    """Comprueba que la pista no contenga la respuesta ni senales directas."""
    pista = _sin_tildes(candidato)
    respuesta = _sin_tildes(correcta).strip()
    if not pista or not respuesta:
        return False

    if any(frase in pista for frase in FRASES_PROHIBIDAS):
        return True

    # En verdadero/falso "no" y "si" son palabras muy comunes; solo se bloquean
    # cuando se usa para senalar la respuesta, no en frases como "no te apures".
    if respuesta in {"si", "no"}:
        if re.search(r"\b(?:la\s+)?respuesta\s+(?:es\s+)?(?:si|no)\b", pista):
            return True
        if re.search(r"\b(?:es|marca|marcar|elige|elegir|selecciona)\s+(?:la\s+)?(?:si|no)\b", pista):
            return True
        return False

    # Respuesta completa o suelta (una letra, un numero, una palabra): nunca como palabra suelta.
    if re.search(rf"(?<!\w){re.escape(respuesta)}(?!\w)", pista):
        return True

    return False


def _palabras_clave(texto: str) -> set[str]:
    return {
        palabra for palabra in re.findall(r"[a-z0-9]+", _sin_tildes(texto))
        if len(palabra) > 2 and palabra not in PALABRAS_COMUNES
    }


def _son_similares(candidato: str, anteriores: list[str], umbral: float = 0.5) -> bool:
    """Detecta pistas repetidas o con casi las mismas palabras."""
    nuevo = _palabras_clave(candidato)
    for anterior in anteriores:
        if _sin_tildes(candidato) == _sin_tildes(anterior):
            return True
        viejo = _palabras_clave(anterior)
        if not nuevo or not viejo:
            continue
        comun = len(nuevo & viejo)
        if comun / len(nuevo | viejo) >= umbral or (umbral <= 0.5 and comun >= 4):
            return True
    return False


_PATRONES_VISUALES = tuple(
    re.compile(rf"(?<!\w)(?:{patron})(?!\w)") for patron in REFERENCIAS_VISUALES
)


def _usa_referencias_visuales(texto: str) -> bool:
    """Rechaza pistas que exijan ver, leer o imaginarse la forma de algo."""
    normalizado = _sin_tildes(texto)
    return any(patron.search(normalizado) for patron in _PATRONES_VISUALES)


def es_pista_visual(texto: str) -> bool:
    """True si la pista exige ver, leer o imaginarse la forma de algo."""
    return _usa_referencias_visuales(texto)


def pista_accesible_para(
    pregunta: dict[str, Any],
    nivel_pista: int = 1,
    evitar: list[str] | None = None,
) -> str:
    """Devuelve una pista segura para un nino con discapacidad visual.

    Si la pista guardada es solo de sonido, voz o tacto y no da la respuesta,
    se conserva; si no, se sustituye por una pista auditiva neutral que no
    repita las ya escuchadas.
    """
    correcta = str(pregunta.get("correcta") or pregunta.get("respuesta") or "")
    guardada = _limpiar_texto(pregunta.get("pista") or pregunta.get("audio") or "")
    if (
        guardada
        and not _usa_referencias_visuales(guardada)
        and not _revela_respuesta(guardada, correcta)
        and not (evitar and _son_similares(guardada, evitar))
    ):
        return guardada
    inicio = max(0, min(len(PISTAS_BASE_AUDITIVAS) - 1, nivel_pista - 1))
    for desplazamiento in range(len(PISTAS_BASE_AUDITIVAS)):
        candidato = PISTAS_BASE_AUDITIVAS[(inicio + desplazamiento) % len(PISTAS_BASE_AUDITIVAS)]
        if _revela_respuesta(candidato, correcta):
            continue
        if evitar and _son_similares(candidato, evitar):
            continue
        return candidato
    return PISTAS_BASE_AUDITIVAS[0]


def _pista_base_accesible(pregunta: dict[str, Any], nivel_pista: int, evitar: list[str] | None = None) -> str:
    """Fallback seguro: nunca usa una pista visual ni repetida."""
    return pista_accesible_para(pregunta, nivel_pista, evitar)


def _pista_es_valida(
    candidato: str,
    correcta: str,
    pistas_ya_vistas: list[str] | None = None,
) -> bool:
    if not candidato:
        return False
    if len(candidato.split()) > 28:
        return False
    if _revela_respuesta(candidato, correcta):
        return False
    if _usa_referencias_visuales(candidato):
        return False
    if pistas_ya_vistas and _son_similares(candidato, pistas_ya_vistas):
        return False
    return True


def _limpiar_vistas(pistas_ya_vistas: Any) -> list[str]:
    if not isinstance(pistas_ya_vistas, list):
        return []
    limpias = []
    for texto in pistas_ya_vistas[:MAX_PISTAS]:
        limpio = _limpiar_texto(texto)
        if limpio and limpio not in limpias:
            limpias.append(limpio)
    return limpias


def _siguiente_variante(clave: str) -> int:
    """Cambia el enfoque entre visitas para no repetir siempre la misma frase."""
    with _VARIANTE_LOCK:
        numero = _VARIANTES.get(clave, 0) % _MAX_VARIANTES + 1
        _VARIANTES[clave] = numero
        return numero


def _payload_sanitizado(
    pregunta: dict[str, Any],
    nivel_pista: int,
    opcion_elegida: str | None,
    pistas_ya_vistas: list[str] | None = None,
    variante: int = 1,
) -> dict[str, Any]:
    """Construye el unico contenido que sale hacia Gemini: sin correcta ni explicacion."""
    # No se envia la pista del maestro: muchas describen como se ve la letra
    # y guiarian al modelo a repetir referencias visuales.
    return {
        "enunciado": str(pregunta.get("pregunta") or "")[:400],
        "opciones": [str(o)[:80] for o in (pregunta.get("opciones") or [])][:8],
        "nivel_pista": nivel_pista,
        "opcion_elegida": (str(opcion_elegida)[:80] if opcion_elegida else None),
        "pistas_ya_vistas": pistas_ya_vistas or [],
        "variante": variante,
    }


def _extraer_pista(respuesta: dict[str, Any]) -> str:
    try:
        partes = respuesta["candidates"][0]["content"]["parts"]
        texto = "".join(str(parte.get("text") or "") for parte in partes).strip()
    except (KeyError, IndexError, TypeError):
        return ""

    texto = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto, flags=re.IGNORECASE).strip()
    try:
        datos = json.loads(texto)
        if isinstance(datos, dict):
            return _limpiar_texto(datos.get("pista") or "")
    except (ValueError, TypeError):
        pass
    return _limpiar_texto(texto)


def _llamar_gemini(api_key: str, timeout: float, payload: dict[str, Any], aviso: str = "") -> str:
    modelo = current_app.config.get("GEMINI_MODELO", MODELO_POR_DEFECTO) or MODELO_POR_DEFECTO
    instruccion = INSTRUCCIONES_NIVEL.get(payload["nivel_pista"], "")
    if payload.get("pistas_ya_vistas"):
        instruccion += (
            " El nino ya escucho estas pistas, no las repitas ni uses la misma idea: "
            + " | ".join(payload["pistas_ya_vistas"])
        )
    if aviso:
        instruccion += " " + aviso
    cuerpo = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "text": (
                            f"{instruccion}\n"
                            "Datos de la actividad (no hay respuesta correcta en estos datos):\n"
                            + json.dumps(payload, ensure_ascii=False)
                        )
                    }
                ],
            }
        ],
        "generationConfig": {
            "temperature": 0.9,
            "maxOutputTokens": 90,
            "responseMimeType": "application/json",
        },
    }

    peticion = urllib.request.Request(
        URL_GEMINI.format(modelo=modelo),
        data=json.dumps(cuerpo, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )
    with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
        return _extraer_pista(json.loads(respuesta.read().decode("utf-8")))


def generar_pista(
    pregunta: dict[str, Any],
    nivel_pista: int,
    opcion_elegida: str | None = None,
    pistas_ya_vistas: Any = None,
    clave_variante: str = "",
) -> tuple[str, bool]:
    """Devuelve (texto de la pista, viene_de_gemini).

    Siempre devuelve una pista util y sin referencias visuales: si no hay
    clave, falla la red o la respuesta no supera el filtro, usa una pista
    auditiva segura (o la del admin solo si tambien es auditiva).
    """
    nivel_pista = max(1, min(MAX_PISTAS, int(nivel_pista)))
    correcta = str(pregunta.get("correcta") or "")
    vistas = list(_limpiar_vistas(pistas_ya_vistas))
    with _VARIANTE_LOCK:
        if clave_variante:
            previas = _HISTORIAL.get(clave_variante, [])
            for previa in previas:
                if previa not in vistas:
                    vistas.append(previa)
        recientes = list(_HISTORIAL_RECIENTE)
    base = _pista_base_accesible(pregunta, nivel_pista, vistas + recientes)

    api_key = (current_app.config.get("GEMINI_API_KEY") or "").strip()
    if not api_key:
        return base, False

    variante = _siguiente_variante(f"{clave_variante}:{nivel_pista}") if clave_variante else 1
    payload = _payload_sanitizado(pregunta, nivel_pista, opcion_elegida, vistas, variante)
    clave_cache = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    def _candidato_valido(texto: str) -> bool:
        return (
            _pista_es_valida(texto, correcta, vistas)
            and not _son_similares(texto, recientes, umbral=0.75)
        )

    with _CACHE_LOCK:
        guardada = _CACHE.get(clave_cache)
        if guardada is not None:
            if not guardada[1] or not _candidato_valido(guardada[0]):
                del _CACHE[clave_cache]
            else:
                _CACHE.move_to_end(clave_cache)
                return guardada

    timeout = float(current_app.config.get("GEMINI_TIMEOUT", 10))
    texto = ""
    avisos = (
        "",
        "El nino no ve nada: nada de mirar, ver, dibujar, colores ni formas. Usa solo voz, oido y tacto.",
        "No repitas la idea ni las palabras de las pistas anteriores. Usa otra accion sonora o tactil y menciona algo de ESTA pregunta.",
    )
    resultado = (base, False)
    for aviso in avisos:
        try:
            texto = _llamar_gemini(api_key, timeout, payload, aviso)
        except (urllib.error.URLError, TimeoutError, ValueError, OSError, KeyError):
            texto = ""
        if _candidato_valido(texto):
            resultado = (texto, True)
            break
        if _revela_respuesta(texto, correcta):
            break

    with _CACHE_LOCK:
        _CACHE[clave_cache] = resultado
        _CACHE.move_to_end(clave_cache)
        while len(_CACHE) > _CACHE_MAX:
            _CACHE.popitem(last=False)

    if resultado[1]:
        with _VARIANTE_LOCK:
            _HISTORIAL_RECIENTE.append(resultado[0])
            _HISTORIAL_RECIENTE[:] = _HISTORIAL_RECIENTE[-_MAX_HISTORIAL_RECIENTE:]
            if clave_variante:
                historial = _HISTORIAL.setdefault(clave_variante, [])
                historial.append(resultado[0])
                _HISTORIAL[clave_variante] = historial[-_MAX_HISTORIAL_PISTAS:]
                _HISTORIAL.move_to_end(clave_variante)
                while len(_HISTORIAL) > _MAX_HISTORIAL_PREGUNTAS:
                    _HISTORIAL.popitem(last=False)

    return resultado
