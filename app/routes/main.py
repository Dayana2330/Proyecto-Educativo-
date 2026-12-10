from flask import Blueprint, render_template

from app.extensions import db

main_bp = Blueprint("main", __name__)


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
