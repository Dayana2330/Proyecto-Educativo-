"""Carga datos iniciales de Aprende Jugando.

Uso:
    python scripts/seed_db.py

Crea:
- Un administrador inicial.
- Modulos base (Espanol y Matematicas).
- Estudiantes de prueba.
- Actividades de ejemplo (si no existen).

El script es idempotente: si los datos ya existen, no los duplica.
"""

import re
import sys
from pathlib import Path

# Permite ejecutar el script desde la raiz del proyecto:
#   python scripts/seed_db.py
RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
if str(RAIZ_PROYECTO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROYECTO))

from sqlalchemy.orm.attributes import flag_modified

from app import create_app
from app.extensions import db
from app.models import Actividad, Administrador, Estudiante, Modulo, Nivel

CORREO_ADMIN = "admin@aprendejugando.edu.co"
PASSWORD_ADMIN = "Admin1234*"

NOMBRES_BASE_NIVELES = {1: "Basico", 2: "Intermedio", 3: "Avanzado"}
VIDEOS_BASE_NIVELES = {
    "Español": {1: "vocales.mp4", 2: "vocales.mp4", 3: "vocales.mp4"},
    "Matemáticas": {1: "numeros.mp4", 2: "numeros.mp4", 3: "numeros.mp4"},
}


def crear_administrador() -> Administrador:
    # Primero se busca por la marca de principal (su correo pudo haberse
    # actualizado desde el panel) y luego por el correo historico.
    admin = Administrador.query.filter_by(es_principal=True).first()
    if admin is None:
        admin = Administrador.query.filter_by(correo=CORREO_ADMIN).first()
    if admin:
        # Garantiza que el administrador principal siga protegido y activo.
        if not admin.es_principal:
            admin.es_principal = True
        if not admin.activo:
            admin.activo = True
        return admin

    admin = Administrador(
        nombre_completo="Administrador Principal",
        correo=CORREO_ADMIN,
        es_principal=True,
    )
    admin.set_password(PASSWORD_ADMIN)
    db.session.add(admin)
    db.session.flush()
    return admin


def crear_modulos() -> dict[str, Modulo]:
    datos = [
        {
            "nombre": "Español",
            "descripcion_audio": "Modulo de Español. Aprenderemos letras, sonidos y cuentos interactivos.",
        },
        {
            "nombre": "Matemáticas",
            "descripcion_audio": "Modulo de Matematicas. Jugaremos con los numeros, conteo y sumas sencillas.",
        },
    ]
    modulos: dict[str, Modulo] = {}
    for item in datos:
        modulo = Modulo.query.filter_by(nombre=item["nombre"]).first()
        if not modulo:
            modulo = Modulo(
                nombre=item["nombre"],
                descripcion_audio=item["descripcion_audio"],
                activo=True,
            )
            db.session.add(modulo)
            db.session.flush()
        modulos[item["nombre"]] = modulo
    return modulos


def crear_estudiantes() -> list[Estudiante]:
    datos = [
        {
            "nombre_completo": "Sofia Gomez",
            "codigo_acceso": "1001",
            "nombre_acudiente": "Ana Gomez",
            "tema_contraste": "blanco_negro",
            "tamano_letra": 20,
            "volumen_audio": 60,
            "velocidad_audio": 1.0,
        },
        {
            "nombre_completo": "Mateo Diaz",
            "codigo_acceso": "1002",
            "nombre_acudiente": "Carlos Diaz",
            "tema_contraste": "blanco_negro",
            "tamano_letra": 20,
            "volumen_audio": 50,
            "velocidad_audio": 1.0,
        },
    ]
    estudiantes: list[Estudiante] = []
    for item in datos:
        est = Estudiante.query.filter(
            Estudiante.nombre_completo.ilike(item["nombre_completo"])
        ).first()
        if not est:
            est = Estudiante(autorizacion_datos=True, **item)
            db.session.add(est)
            db.session.flush()
        elif not est.codigo_acceso:
            est.codigo_acceso = item["codigo_acceso"]
        estudiantes.append(est)
    return estudiantes


CAMPOS_OPCIONALES_PREGUNTA = ("tipo", "pista", "explicacion", "audio")
TIPOS_CON_VARIEDAD = {"verdadero_falso", "completar"}


def _clave_pregunta(texto: str) -> str:
    return " ".join((texto or "").strip().lower().replace("?", "").split())


PREGUNTA_VOCAL_LEGACY = re.compile(
    r"^La palabra\s+(\S+)\s+empieza con la vocal\.\.\.$", re.IGNORECASE
)


def normalizar_preguntas_vocales() -> None:
    """Deja las preguntas de vocales y sus explicaciones sin el sufijo antiguo.

    Solo toca las preguntas guardadas que coinciden con el formato anterior;
    no modifica respuestas ni registros de progreso.
    """
    for actividad in Actividad.query.all():
        preguntas = actividad.preguntas
        if not isinstance(preguntas, list):
            continue

        cambio = False
        for pregunta in preguntas:
            if not isinstance(pregunta, dict):
                continue

            texto = str(pregunta.get("pregunta") or "").strip()
            coincidencia = PREGUNTA_VOCAL_LEGACY.match(texto)
            if coincidencia:
                pregunta["pregunta"] = f"La palabra {coincidencia.group(1)} con que vocal empieza?"
                cambio = True

            explicacion = str(pregunta.get("explicacion") or "")
            if ", porque suena " in explicacion:
                pregunta["explicacion"] = explicacion.split(", porque suena ", 1)[0].rstrip()
                cambio = True

        if cambio:
            # Lista nueva y marca explicita para que SQLAlchemy persista el JSON.
            actividad.preguntas = list(preguntas)
            flag_modified(actividad, "preguntas")


PISTAS_ACCESIBLES = {
    _clave_pregunta("La palabra avion con que vocal empieza?"): (
        "Di la palabra avion muy despacio y escucha el primer sonido que sale de tu boca.",
        "Pista. Di la palabra avion muy despacio y escucha el primer sonido que sale de tu boca.",
    ),
    _clave_pregunta("La palabra avion empieza con la vocal..."): (
        "Di la palabra avion muy despacio y escucha el primer sonido que sale de tu boca.",
        "Pista. Di la palabra avion muy despacio y escucha el primer sonido que sale de tu boca.",
    ),
    _clave_pregunta("La palabra elefante con que vocal empieza?"): (
        "Repite elefante en voz alta y presta oido al primer sonido que oigas.",
        "Pista. Repite elefante en voz alta y presta oido al primer sonido que oigas.",
    ),
    _clave_pregunta("La palabra elefante empieza con la vocal..."): (
        "Repite elefante en voz alta y presta oido al primer sonido que oigas.",
        "Pista. Repite elefante en voz alta y presta oido al primer sonido que oigas.",
    ),
    _clave_pregunta("La palabra isla con que vocal empieza?"): (
        "Susurra isla despacio y escucha como suena el principio de la palabra.",
        "Pista. Susurra isla despacio y escucha como suena el principio de la palabra.",
    ),
    _clave_pregunta("La palabra isla empieza con la vocal..."): (
        "Susurra isla despacio y escucha como suena el principio de la palabra.",
        "Pista. Susurra isla despacio y escucha como suena el principio de la palabra.",
    ),
    _clave_pregunta("La palabra mesa empieza con la letra M. ¿Verdadero o falso?"): (
        "Dicta despacio la palabra mesa y escucha el primer sonido que hace tu boca.",
        "Pista. Dicta despacio la palabra mesa y escucha el primer sonido que hace tu boca.",
    ),
    _clave_pregunta("Cuantos dedos hay en una mano?"): (
        "Toca cada dedo de una mano con la otra y cuenta en voz alta.",
        "Pista. Toca cada dedo de una mano con la otra y cuenta en voz alta.",
    ),
    _clave_pregunta("Cuantas patas tiene un perro?"): (
        "Escucha la palabra perro y cuenta en voz alta las patas con las que camina.",
        "Pista. Escucha la palabra perro y cuenta en voz alta las patas con las que camina.",
    ),
    _clave_pregunta("Cuantos ojos tienes?"): (
        "Toca suavemente tu cara con los dedos y cuenta en voz alta.",
        "Pista. Toca suavemente tu cara con los dedos y cuenta en voz alta.",
    ),
    _clave_pregunta("Dos mas dos es ______."): (
        "Da dos golpecitos suaves en la mesa, haz una pausa y da otros dos. Cuenta todos en voz alta.",
        "Pista. Da dos golpecitos suaves en la mesa, haz una pausa y da otros dos. Cuenta todos en voz alta.",
    ),
}


def actualizar_pistas_accesibles() -> None:
    """Sustituye las pistas antiguas por pistas solo de sonido, voz y tacto."""
    for actividad in Actividad.query.all():
        preguntas = actividad.preguntas
        if not isinstance(preguntas, list):
            continue

        cambio = False
        for pregunta in preguntas:
            if not isinstance(pregunta, dict):
                continue
            clave = _clave_pregunta(str(pregunta.get("pregunta") or ""))
            if clave not in PISTAS_ACCESIBLES:
                continue
            pista, audio = PISTAS_ACCESIBLES[clave]
            if pregunta.get("pista") != pista or pregunta.get("audio") != audio:
                pregunta["pista"] = pista
                pregunta["audio"] = audio
                cambio = True

        if cambio:
            actividad.preguntas = list(preguntas)
            flag_modified(actividad, "preguntas")


def hacer_pistas_accesibles() -> int:
    """Asegura que TODAS las actividades tengan pistas solo de sonido, voz y tacto.

    Se aplica a las actividades ya guardadas y a cualquier actividad que se
    cree mas adelante, sin tocar enunciados, opciones ni respuestas correctas.
    """
    from app.services.gemini_service import pista_accesible_para

    ajustadas = 0
    for actividad in Actividad.query.all():
        preguntas = actividad.preguntas
        if not isinstance(preguntas, list):
            continue

        cambio = False
        for pregunta in preguntas:
            if not isinstance(pregunta, dict):
                continue
            segura = pista_accesible_para(pregunta)
            if pregunta.get("pista") != segura:
                pregunta["pista"] = segura
                cambio = True
            if str(pregunta.get("audio") or "").strip() and pregunta.get("audio") != f"Pista. {segura}":
                pregunta["audio"] = f"Pista. {segura}"
                cambio = True

        if cambio:
            actividad.preguntas = list(preguntas)
            flag_modified(actividad, "preguntas")
            ajustadas += 1

    return ajustadas


def completar_preguntas_ejemplo(actividad: Actividad, preguntas_ejemplo: list[dict]) -> None:
    """Añade pistas, explicaciones y variedad sin borrar respuestas ni progreso."""
    actuales = list(actividad.preguntas) if isinstance(actividad.preguntas, list) else []
    if not actuales:
        return

    por_clave = {
        _clave_pregunta(str(item.get("pregunta") or "")): item
        for item in preguntas_ejemplo
        if isinstance(item, dict)
    }
    cambio = False

    for pregunta in actuales:
        if not isinstance(pregunta, dict):
            continue
        ejemplo = por_clave.get(_clave_pregunta(str(pregunta.get("pregunta") or "")))
        if not ejemplo:
            continue
        for clave in CAMPOS_OPCIONALES_PREGUNTA:
            if not str(pregunta.get(clave) or "").strip() and ejemplo.get(clave):
                pregunta[clave] = ejemplo[clave]
                cambio = True

    claves_actuales = {
        _clave_pregunta(str(item.get("pregunta") or ""))
        for item in actuales
        if isinstance(item, dict)
    }
    for ejemplo in preguntas_ejemplo:
        clave = _clave_pregunta(str(ejemplo.get("pregunta") or ""))
        if ejemplo.get("tipo") in TIPOS_CON_VARIEDAD and clave not in claves_actuales:
            actuales.append(dict(ejemplo))
            claves_actuales.add(clave)
            cambio = True

    if cambio:
        # Lista nueva para que SQLAlchemy detecte el cambio en la columna JSON.
        actividad.preguntas = list(actuales)


def crear_actividades(modulos: dict[str, Modulo]) -> None:
    ejemplos = [
        {
            "modulo": "Español",
            "nivel": 1,
            "titulo": "Reconoce la vocal inicial",
            "instruccion_audio": "Escucha la palabra y elige la vocal con la que empieza.",
            "preguntas": [
                {
                    "pregunta": "La palabra avion con que vocal empieza?",
                    "opciones": ["A", "E", "I"],
                    "correcta": "A",
                    "tipo": "opcion_multiple",
                    "pista": "Di la palabra avion muy despacio y escucha el primer sonido que sale de tu boca.",
                    "explicacion": "La palabra avion comienza con la vocal A",
                    "audio": "Pista. Di la palabra avion muy despacio y escucha el primer sonido que sale de tu boca.",
                },
                {
                    "pregunta": "La palabra elefante con que vocal empieza?",
                    "opciones": ["A", "E", "O"],
                    "correcta": "E",
                    "tipo": "opcion_multiple",
                    "pista": "Repite elefante en voz alta y presta oido al primer sonido que oigas.",
                    "explicacion": "La palabra elefante comienza con la vocal E",
                    "audio": "Pista. Repite elefante en voz alta y presta oido al primer sonido que oigas.",
                },
                {
                    "pregunta": "La palabra isla con que vocal empieza?",
                    "opciones": ["I", "U", "E"],
                    "correcta": "I",
                    "tipo": "opcion_multiple",
                    "pista": "Susurra isla despacio y escucha como suena el principio de la palabra.",
                    "explicacion": "La palabra isla comienza con la vocal I",
                    "audio": "Pista. Susurra isla despacio y escucha como suena el principio de la palabra.",
                },
                {
                    "pregunta": "La palabra mesa empieza con la letra M. ¿Verdadero o falso?",
                    "opciones": ["Verdadero", "Falso"],
                    "correcta": "Verdadero",
                    "tipo": "verdadero_falso",
                    "pista": "Dicta despacio la palabra mesa y escucha el primer sonido que hace tu boca.",
                    "explicacion": "Mesa empieza con la M, asi que la afirmacion es verdadera.",
                    "audio": "Pista. Dicta despacio la palabra mesa y escucha el primer sonido que hace tu boca.",
                },
            ],
        },
        {
            "modulo": "Matemáticas",
            "nivel": 1,
            "titulo": "Cuenta y elige",
            "instruccion_audio": "Escucha la pregunta y elige el numero correcto.",
            "preguntas": [
                {
                    "pregunta": "Cuantos dedos hay en una mano?",
                    "opciones": ["Cinco", "Cuatro", "Seis"],
                    "correcta": "Cinco",
                    "tipo": "opcion_multiple",
                    "pista": "Toca cada dedo de una mano con la otra y cuenta en voz alta.",
                    "explicacion": "Una mano tiene cinco dedos: cuatro dedos y el pulgar.",
                    "audio": "Pista. Toca cada dedo de una mano con la otra y cuenta en voz alta.",
                },
                {
                    "pregunta": "Cuantas patas tiene un perro?",
                    "opciones": ["Cuatro", "Dos", "Tres"],
                    "correcta": "Cuatro",
                    "tipo": "opcion_multiple",
                    "pista": "Escucha la palabra perro y cuenta en voz alta las patas con las que camina.",
                    "explicacion": "Un perro tiene cuatro patas: dos delanteras y dos traseras.",
                    "audio": "Pista. Escucha la palabra perro y cuenta en voz alta las patas con las que camina.",
                },
                {
                    "pregunta": "Cuantos ojos tienes?",
                    "opciones": ["Dos", "Uno", "Tres"],
                    "correcta": "Dos",
                    "tipo": "opcion_multiple",
                    "pista": "Toca suavemente tu cara con los dedos y cuenta en voz alta.",
                    "explicacion": "Las personas tenemos dos ojos para ver.",
                    "audio": "Pista. Toca suavemente tu cara con los dedos y cuenta en voz alta.",
                },
                {
                    "pregunta": "Dos mas dos es ______.",
                    "opciones": ["Cuatro", "Cinco", "Tres"],
                    "correcta": "Cuatro",
                    "tipo": "completar",
                    "pista": "Da dos golpecitos suaves en la mesa, haz una pausa y da otros dos. Cuenta todos en voz alta.",
                    "explicacion": "Dos mas dos es cuatro. Al juntar dos y dos obtenemos cuatro.",
                    "audio": "Pista. Da dos golpecitos suaves en la mesa, haz una pausa y da otros dos. Cuenta todos en voz alta.",
                },
            ],
        },
    ]

    for item in ejemplos:
        modulo = modulos.get(item["modulo"])
        if not modulo:
            continue
        existe = Actividad.query.filter_by(
            modulo_id=modulo.id,
            titulo=item["titulo"],
            nivel=item["nivel"],
        ).first()
        if existe:
            completar_preguntas_ejemplo(existe, item["preguntas"])
            continue

        actividad = Actividad(
            modulo_id=modulo.id,
            nivel=item["nivel"],
            titulo=item["titulo"],
            instruccion_audio=item["instruccion_audio"],
            preguntas=item["preguntas"],
            activo=True,
        )
        db.session.add(actividad)
        db.session.flush()
        completar_preguntas_ejemplo(actividad, item["preguntas"])


def crear_niveles(modulos: dict[str, Modulo]) -> None:
    """Asegura los niveles base con su video de lección sin sobrescribir los del administrador."""
    for nombre_modulo, videos_nivel in VIDEOS_BASE_NIVELES.items():
        modulo = modulos.get(nombre_modulo)
        if not modulo:
            continue
        for numero, video_base in videos_nivel.items():
            nivel = Nivel.query.filter_by(modulo_id=modulo.id, numero=numero).first()
            if nivel is None:
                db.session.add(
                    Nivel(
                        modulo_id=modulo.id,
                        numero=numero,
                        nombre=NOMBRES_BASE_NIVELES.get(numero, f"Nivel {numero}"),
                        video_leccion=video_base,
                    )
                )
            elif not (nivel.video_leccion or "").strip():
                nivel.video_leccion = video_base


def cargar_datos() -> None:
    crear_administrador()
    modulos = crear_modulos()
    crear_niveles(modulos)
    crear_estudiantes()
    crear_actividades(modulos)
    normalizar_preguntas_vocales()
    actualizar_pistas_accesibles()
    ajustadas = hacer_pistas_accesibles()
    db.session.commit()
    print(f"  Pistas adaptadas para discapacidad visual: {ajustadas} actividad(es)")

    print("Datos iniciales cargados correctamente.")
    print(f"  Administrador: {CORREO_ADMIN} / {PASSWORD_ADMIN}")
    print("  Estudiantes:   Sofia Gomez (1001), Mateo Diaz (1002)")
    print("  Modulos:       Español, Matematicas")


if __name__ == "__main__":
    app = create_app()
    with app.app_context():
        cargar_datos()
