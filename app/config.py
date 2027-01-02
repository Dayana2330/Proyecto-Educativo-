import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Carga las variables de .env sin sobreescribir las del sistema.
load_dotenv(BASE_DIR / ".env")


class Config:
    """Configuracion base usada en desarrollo."""

    SECRET_KEY = os.getenv(
        "SECRET_KEY",
        "dev-aprende-jugando-cambiar-en-produccion-2026",
    )

    # PostgreSQL local del proyecto (misma configuracion portable que
    # plataforma_accesible, pero con su propia base de datos).
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://postgres@127.0.0.1:5434/aprende_jugando_db",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    # Sesiones: cookie inaccesible para JavaScript y caducidad deslizante.
    # En produccion usar HTTPS y activar SESSION_COOKIE_SECURE=1.
    SESSION_COOKIE_NAME = "aprende_jugando_sesion"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv(
        "SESSION_COOKIE_SECURE", "0"
    ).lower() in {"1", "true", "si", "sí"}
    PERMANENT_SESSION_LIFETIME = timedelta(
        minutes=int(os.getenv("SESSION_MINUTOS", "30"))
    )

    # RF06: umbral de aprobacion para desbloqueo de niveles.
    UMBRAL_APROBACION = int(os.getenv("UMBRAL_APROBACION", "80"))

    # RF12: pistas con IA. La clave solo vive en el servidor.
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    GEMINI_TIMEOUT = float(os.getenv("GEMINI_TIMEOUT", "10"))
    GEMINI_MODELO = os.getenv("GEMINI_MODELO", "gemini-3.5-flash-lite")

    # Voz TTS local (una sola voz para todo el sistema, sin depender de internet).
    TTS_MODEL = os.getenv("TTS_MODEL", "instance/tts/es_ES-sharvard-medium.onnx")

    # Limites definidos en el SRS.
    VOLUMEN_MIN = 0
    VOLUMEN_MAX = 100
    VOLUMEN_DEFAULT = 50
    VELOCIDAD_MIN = 0.5
    VELOCIDAD_MAX = 2.0
    VELOCIDAD_DEFAULT = 1.0
    NOMBRE_MIN = 3
    NOMBRE_MAX = 100
    INTENTOS_ADMIN_MAX = 3
    BLOQUEO_ADMIN_MINUTOS = 15

    # Carga de archivos (modulos).
    # MAX_CONTENT_LENGTH limita el tamano total del request (Flask). Se fija alto
    # para permitir videos; la imagen se valida aparte con MAX_IMAGEN_MODULO_BYTES.
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH_MB", "200")) * 1024 * 1024
    MAX_IMAGEN_MODULO_BYTES = int(os.getenv("MAX_IMAGEN_MODULO_MB", "15")) * 1024 * 1024
    EXTENSIONES_IMAGEN = {"png", "jpg", "jpeg", "gif", "webp"}
    IMAGENES_MODULOS_DIR = "uploads/modulos"
    MAX_VIDEO_MODULO_BYTES = int(os.getenv("MAX_VIDEO_MODULO_MB", "200")) * 1024 * 1024
    EXTENSIONES_VIDEO = {"mp4", "webm", "mov"}
    VIDEOS_MODULOS_DIR = "videos"
