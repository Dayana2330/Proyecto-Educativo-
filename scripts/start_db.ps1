# Inicia la instancia PostgreSQL local del proyecto (puerto 5434).
# Misma instancia portable usada por la plataforma accesible.
# Uso:  powershell -ExecutionPolicy Bypass -File scripts\start_db.ps1

$ErrorActionPreference = "Stop"

$PGBIN = "C:\Users\eduardo\pgsql\bin"
$PGDATA = Join-Path $env:LOCALAPPDATA "plataforma_accesible\pgdata"
$PGLOG = Join-Path $env:LOCALAPPDATA "plataforma_accesible\postgres.log"

if (-not (Test-Path $PGDATA)) {
    throw "No existe la carpeta de datos $PGDATA. Revisa el README para crearla."
}

& "$PGBIN\pg_ctl.exe" -D $PGDATA -l $PGLOG -o "-p 5434 -c listen_addresses=127.0.0.1" start
& "$PGBIN\pg_isready.exe" -h 127.0.0.1 -p 5434
