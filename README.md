# Aprende Jugando

Plataforma web educativa accesible para ninos de 4 a 7 anos con discapacidad visual.
Proyecto desarrollado con **Flask + PostgreSQL**.

## Estado actual

**Paso 0 completado (base tecnica):**
- Configuracion por `.env` (PostgreSQL, sesion, Gemini).
- Migraciones con Flask-Migrate/Alembic.
- Scripts de base de datos (`start_db.ps1`, `stop_db.ps1`, `seed_db.py`).
- Proteccion CSRF en formularios.
- Paginas de error 400/404/500 y endpoint `/salud`.

## Requisitos

- Python 3
- PostgreSQL (instancia portable local en puerto **5434**, igual que `plataforma_accesible`)

## Puesta en marcha

### 1. Crear/activar entorno virtual

```powershell
cd C:\Users\eduardo\Proyecto-Educativo-
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configurar variables de entorno

```powershell
Copy-Item .env.example .env
```

Ajusta `DATABASE_URL` en `.env` si tu usuario/clave de PostgreSQL es diferente.

### 3. Iniciar PostgreSQL

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start_db.ps1
```

### 4. Crear la base de datos (primera vez)

Si la base `aprende_jugando_db` no existe, créala en la instancia local (puerto 5434):

```powershell
& "C:\Users\eduardo\pgsql\bin\psql.exe" -h 127.0.0.1 -p 5434 -U postgres -c "CREATE DATABASE aprende_jugando_db;"
```

### 5. Aplicar migraciones y cargar datos

```powershell
python -m flask --app run.py db upgrade
python scripts/seed_db.py
```

> Si ya tenías tablas creadas antes de usar migraciones, marca el estado actual con:
> `python -m flask --app run.py db stamp head`

### 6. Ejecutar la aplicación

```powershell
python run.py
```

Abrir <http://127.0.0.1:5000>

Verificación rápida: <http://127.0.0.1:5000/salud>

## Credenciales de prueba

| Rol | Usuario | Contraseña |
|---|---|---|
| Administrador | `admin@aprendejugando.edu.co` | `Admin1234*` |

> Cambiar la contraseña del administrador antes de cualquier despliegue.

> El administrador `admin@aprendejugando.edu.co` es la cuenta **principal**: conserva
> siempre todos los permisos y no puede ser deshabilitada ni modificada por otros
> administradores. Aplica la migración `c3d4e5f6a7b8` con `db upgrade` para crear
> la columna `es_principal`.

## Estructura

```text
app/
  config.py
  extensions.py
  seguridad.py
  models/
  routes/
  services/
  templates/
  static/
migrations/
scripts/
  start_db.ps1
  stop_db.ps1
  seed_db.py
.env.example
run.py
```

## Siguiente paso

- **Paso 1:** accesibilidad base (RF01-RF03) manteniendo el diseño actual.
