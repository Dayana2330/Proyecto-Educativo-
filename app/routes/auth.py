from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from app.extensions import db
from app.models import Administrador

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login-admin', methods=['GET', 'POST'])
def login_admin():
    # Si ya tiene sesión activa, ir directo al panel
    if 'admin_id' in session:
        return redirect(url_for('admin.panel'))

    if request.method == 'POST':
        correo = request.form.get('correo', '').strip().lower()
        contrasena = request.form.get('contrasena', '').strip()

        if not correo or '@' not in correo or not contrasena:
            flash('Correo o contraseña incorrectos', 'error')
            return render_template('admin/login.html')

        admin = Administrador.query.filter_by(correo=correo, activo=True).first()

        if not admin:
            flash('Correo o contraseña incorrectos', 'error')
            return render_template('admin/login.html')

        if admin.esta_bloqueado():
            db.session.commit()
            minutos_restantes = int((admin.bloqueado_hasta - datetime.utcnow()).total_seconds() // 60) + 1
            flash(f'Cuenta bloqueada temporalmente por seguridad. Intenta nuevamente en {minutos_restantes} minutos.', 'error')
            return render_template('admin/login.html')

        if not admin.check_password(contrasena):
            admin.registrar_intento_fallido()
            db.session.commit()
            if admin.esta_bloqueado():
                flash('Has superado los 3 intentos fallidos. La cuenta se ha bloqueado por 15 minutos.', 'error')
            else:
                flash('Correo o contraseña incorrectos', 'error')
            return render_template('admin/login.html')

        # Inicio de sesión exitoso -> redirige al Panel Administrativo
        admin.reiniciar_intentos()
        db.session.commit()

        session['admin_id'] = admin.id
        session['admin_nombre'] = admin.nombre_completo

        return redirect(url_for('admin.panel'))

    return render_template('admin/login.html')

@auth_bp.route('/logout-admin')
def logout_admin():
    session.pop('admin_id', None)
    session.pop('admin_nombre', None)
    flash('Has cerrado sesión correctamente.', 'info')
    return redirect(url_for('auth.login_admin'))