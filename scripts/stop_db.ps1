# Detiene la instancia PostgreSQL local del proyecto.
# Uso:  powershell -ExecutionPolicy Bypass -File scripts\stop_db.ps1

$ErrorActionPreference = "Stop"

$PGBIN = "C:\Users\eduardo\pgsql\bin"
$PGDATA = Join-Path $env:LOCALAPPDATA "plataforma_accesible\pgdata"

& "$PGBIN\pg_ctl.exe" -D $PGDATA stop -m fast
