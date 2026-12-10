"""Punto de entrada de la plataforma Aprende Jugando.

Ejecutar en desarrollo:
    python run.py
"""

from app import create_app

app = create_app()

if __name__ == "__main__":
    # host 127.0.0.1 evita exponer el servidor de desarrollo en la red local.
    app.run(debug=True, host="127.0.0.1", port=5000)
