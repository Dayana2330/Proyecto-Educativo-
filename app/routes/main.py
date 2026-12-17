import io
import threading
import wave
from collections import OrderedDict
from pathlib import Path

from flask import Blueprint, current_app, render_template, request, send_file

from app.extensions import db

main_bp = Blueprint("main", __name__)

_TTS_CACHE: OrderedDict[tuple[str, str, str, str], bytes] = OrderedDict()
_TTS_CACHE_LOCK = threading.Lock()
_TTS_CACHE_MAX = 300

_PIPER_VOICE = None
_PIPER_LOCK = threading.Lock()


def _obtener_voz_piper():
    """Carga una sola vez la voz local Piper (offline)."""
    global _PIPER_VOICE
    if _PIPER_VOICE is not None:
        return _PIPER_VOICE
    with _PIPER_LOCK:
        if _PIPER_VOICE is not None:
            return _PIPER_VOICE
        from piper_tts import PiperVoice

        modelo = current_app.config.get("TTS_MODEL", "")
        ruta = Path(modelo)
        if not ruta.is_absolute():
            # Ruta relativa a la raiz del proyecto.
            ruta = Path(current_app.root_path).parent / ruta
        if not ruta.exists():
            raise FileNotFoundError(f"Modelo TTS no encontrado: {ruta}")
        _PIPER_VOICE = PiperVoice.load(str(ruta))
        return _PIPER_VOICE


@main_bp.route("/")
def index():
    return render_template("inicio.html")


@main_bp.get("/salud")
def salud():
    """Comprobacion minima de que la app y la base de datos responden."""
    try:
        db.session.execute(db.text("SELECT 1"))
        estado_db = "ok"
    except Exception:
        estado_db = "error"

    codigo = 200 if estado_db == "ok" else 500
    return {"app": "ok", "db": estado_db}, codigo


@main_bp.post("/api/tts")
def tts():
    """Genera audio TTS con una sola voz local para todo el sistema."""
    data = request.get_json(silent=True) or {}
    texto = (data.get("text") or "").strip()
    if not texto:
        return {"error": "texto requerido"}, 400

    # Limite de seguridad para evitar abuso.
    texto = texto[:1200]
    # Normaliza Unicode (conserva ñ y tildes) para una pronunciacion estable.
    import unicodedata
    texto = unicodedata.normalize("NFC", texto)

    try:
        voz = _obtener_voz_piper()
    except Exception:
        return {"error": "tts no disponible"}, 503

    # Ajuste de velocidad desde la UI (Piper usa length_scale: menor = mas rapido).
    rate_req = data.get("rate")
    velocidad = 1.05
    if isinstance(rate_req, (int, float)):
        velocidad = max(0.5, min(1.8, float(rate_req)))
    length_scale = max(0.55, min(1.6, 1.0 / velocidad))

    modelo = current_app.config.get("TTS_MODEL", "piper")
    clave_cache = (modelo, f"{length_scale:.3f}", "local", texto)
    with _TTS_CACHE_LOCK:
        audio_bytes = _TTS_CACHE.get(clave_cache)
        if audio_bytes is not None:
            _TTS_CACHE.move_to_end(clave_cache)

    if audio_bytes is None:
        try:
            from piper_tts import SynthesisConfig

            syn = SynthesisConfig(length_scale=length_scale)
            buffer = io.BytesIO()
            with wave.open(buffer, "wb") as wav_file:
                voz.synthesize_wav(texto, wav_file, syn_config=syn)
            audio_bytes = buffer.getvalue()
        except Exception:
            return {"error": "no se pudo generar audio"}, 502

        if audio_bytes:
            with _TTS_CACHE_LOCK:
                _TTS_CACHE[clave_cache] = audio_bytes
                _TTS_CACHE.move_to_end(clave_cache)
                while len(_TTS_CACHE) > _TTS_CACHE_MAX:
                    _TTS_CACHE.popitem(last=False)

    if not audio_bytes:
        return {"error": "audio vacio"}, 502

    return send_file(
        io.BytesIO(audio_bytes),
        mimetype="audio/wav",
        as_attachment=False,
        download_name="voz.wav",
        max_age=0,
    )
