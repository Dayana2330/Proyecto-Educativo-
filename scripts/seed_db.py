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

import sys
from pathlib import Path

# Permite ejecutar el script desde la raiz del proyecto:
#   python scripts/seed_db.py
RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
if str(RAIZ_PROYECTO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROYECTO))

from app import create_app
from app.extensions import db
from app.models import Actividad, Administrador, Estudiante, Modulo

CORREO_ADMIN = "admin@aprendejugando.edu.co"
PASSWORD_ADMIN = "Admin1234*"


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


def crear_actividades(modulos: dict[str, Modulo]) -> None:
    ejemplos = [
        {
            "modulo": "Español",
            "nivel": 1,
            "titulo": "Reconoce la vocal inicial",
            "instruccion_audio": "Escucha la palabra y elige la vocal con la que empieza.",
            "preguntas": [
                {"pregunta": "La palabra avion empieza con la vocal...", "opciones": ["A", "E", "I"], "correcta": "A"},
                {"pregunta": "La palabra elefante empieza con la vocal...", "opciones": ["A", "E", "O"], "correcta": "E"},
                {"pregunta": "La palabra isla empieza con la vocal...", "opciones": ["I", "U", "E"], "correcta": "I"},
            ],
        },
        {
            "modulo": "Matemáticas",
            "nivel": 1,
            "titulo": "Cuenta y elige",
            "instruccion_audio": "Escucha la pregunta y elige el numero correcto.",
            "preguntas": [
                {"pregunta": "Cuantos dedos hay en una mano?", "opciones": ["Cinco", "Cuatro", "Seis"], "correcta": "Cinco"},
                {"pregunta": "Cuantas patas tiene un perro?", "opciones": ["Cuatro", "Dos", "Tres"], "correcta": "Cuatro"},
                {"pregunta": "Cuantos ojos tienes?", "opciones": ["Dos", "Uno", "Tres"], "correcta": "Dos"},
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
            continue
        db.session.add(
            Actividad(
                modulo_id=modulo.id,
                nivel=item["nivel"],
                titulo=item["titulo"],
                instruccion_audio=item["instruccion_audio"],
                preguntas=item["preguntas"],
                activo=True,
            )
        )


def cargar_datos() -> None:
    crear_administrador()
    modulos = crear_modulos()
    crear_estudiantes()
    crear_actividades(modulos)
    db.session.commit()

    print("Datos iniciales cargados correctamente.")
    print(f"  Administrador: {CORREO_ADMIN} / {PASSWORD_ADMIN}")
    print("  Estudiantes:   Sofia Gomez (1001), Mateo Diaz (1002)")
    print("  Modulos:       Español, Matematicas")


if __name__ == "__main__":
    app = create_app()
    with app.app_context():
        cargar_datos()
