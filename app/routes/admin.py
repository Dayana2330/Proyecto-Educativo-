import os
import re
import uuid
from functools import wraps
from pathlib import Path

from flask import Blueprint, current_app, flash, g, jsonify, redirect, render_template, request, session, url_for
from sqlalchemy import or_
from werkzeug.utils import secure_filename

from app.config import Config
from app.extensions import db
from app.models import Actividad, Administrador, Estudiante, Modulo, Nivel, Tema, TemaItem
from app.seguridad import normalizar_nombre, rol_requerido

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.after_request
def _evitar_cache_panel_admin(respuesta):
    """El panel admin siempre debe mostrar los datos recién guardados."""
    if respuesta.mimetype == "text/html":
        respuesta.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        respuesta.headers["Pragma"] = "no-cache"
        respuesta.headers["Expires"] = "0"
    return respuesta


login_admin_requerido = rol_requerido("admin")

def permiso_requerido(nombre_permiso):
    def decorador_ext(f):
        @wraps(f)
        def decorador_int(*args, **kwargs):
            permisos = g.admin_actual.obtener_permisos()
            if not permisos.get(nombre_permiso, False):
                flash('No tienes permisos asignados para acceder a esta sección.', 'error')
                return redirect(url_for('admin.panel'))
            return f(*args, **kwargs)
        return decorador_int
    return decorador_ext

PATRON_PALABRA_NOMBRE = re.compile(r"^[^\W\d_]+(?:[-'][^\W\d_]+)*$")


def contrasena_segura(clave):
    if len(clave) < 8 or len(clave) > 15:
        return False
    tiene_letra = re.search(r'[A-Za-z]', clave)
    tiene_numero = re.search(r'\d', clave)
    tiene_especial = re.search(r'[^A-Za-z0-9]', clave)
    return bool(tiene_letra and tiene_numero and tiene_especial)


def validar_nombre_completo(nombre):
    """Devuelve (nombre_normalizado, error). Exige nombre y apellido."""
    nombre = " ".join((nombre or "").split())

    if len(nombre) < Config.NOMBRE_MIN or len(nombre) > Config.NOMBRE_MAX:
        return None, (
            f'El nombre debe tener entre {Config.NOMBRE_MIN} y '
            f'{Config.NOMBRE_MAX} caracteres.'
        )

    palabras = nombre.split(" ")
    if len(palabras) < 2:
        return None, 'El nombre debe incluir mínimo un nombre y un apellido.'

    if not all(PATRON_PALABRA_NOMBRE.match(palabra) for palabra in palabras):
        return None, 'El nombre solo puede contener letras, sin números ni símbolos.'

    return nombre, None

@admin_bp.route('/panel')
@login_admin_requerido
def panel():
    permisos = g.admin_actual.obtener_permisos()
    total_activos = sum(1 for v in permisos.values() if v)
    return render_template(
        'admin/panel.html',
        permisos=permisos,
        total_activos=total_activos
    )

@admin_bp.route('/administradores', methods=['GET', 'POST'])
@login_admin_requerido
@permiso_requerido('administradores')
def gestionar_administradores():
    datos_form = {}

    if request.method == 'POST':
        nombre_completo = " ".join((request.form.get('nombre_completo') or '').split())
        correo = request.form.get('correo', '').strip().lower()
        contrasena = request.form.get('contrasena', '').strip()
        confirmar_contrasena = request.form.get('confirmar_contrasena', '').strip()

        datos_form = {'nombre_completo': nombre_completo, 'correo': correo}
        _, error_nombre = validar_nombre_completo(nombre_completo)

        if not nombre_completo or not correo or not contrasena or not confirmar_contrasena:
            flash('Todos los campos son obligatorios.', 'error')
        elif error_nombre:
            flash(error_nombre, 'error')
        elif '@' not in correo or '.' not in correo:
            flash('Por favor ingresa un correo electrónico válido.', 'error')
        elif Administrador.query.filter_by(correo=correo).first():
            flash('Ya existe un administrador registrado con ese correo electrónico.', 'error')
        elif not contrasena_segura(contrasena):
            flash('La contraseña debe tener entre 8 y 15 caracteres, incluir letras, números y caracteres especiales.', 'error')
        elif contrasena != confirmar_contrasena:
            flash('Las contraseñas no coinciden.', 'error')
        else:
            nuevo_admin = Administrador(
                nombre_completo=nombre_completo,
                correo=correo
            )
            nuevo_admin.set_password(contrasena)
            db.session.add(nuevo_admin)
            db.session.commit()

            flash(f'Administrador "{nombre_completo}" creado exitosamente.', 'exito')
            return redirect(url_for('admin.gestionar_administradores', ver=1))

    busqueda = request.args.get('q', '').strip()
    ver_registros = request.args.get('ver') == '1' or bool(busqueda)
    administradores = []

    if ver_registros:
        consulta = Administrador.query
        if busqueda:
            filtro = f'%{busqueda}%'
            consulta = consulta.filter(
                or_(
                    Administrador.nombre_completo.ilike(filtro),
                    Administrador.correo.ilike(filtro)
                )
            )
        administradores = consulta.order_by(Administrador.creado_en.desc()).all()

    return render_template(
        'admin/administradores.html',
        administradores=administradores,
        mostrar_lista=ver_registros,
        busqueda=busqueda,
        datos_form=datos_form
    )

@admin_bp.route('/administradores/<int:admin_id>/estado', methods=['POST'])
@login_admin_requerido
@permiso_requerido('administradores')
def cambiar_estado_administrador(admin_id):
    admin = Administrador.query.get_or_404(admin_id)
    busqueda = request.form.get('q', '').strip()

    if admin.es_principal:
        flash('El administrador principal está protegido: no se puede deshabilitar.', 'error')
        return redirect(url_for('admin.gestionar_administradores', ver=1, q=busqueda))

    if admin.id == session.get('admin_id'):
        flash('No puedes deshabilitar tu propia cuenta mientras tienes la sesión iniciada.', 'error')
        return redirect(url_for('admin.gestionar_administradores', ver=1, q=busqueda))

    admin.activo = not admin.activo
    db.session.commit()

    accion = 'habilitado' if admin.activo else 'deshabilitado'
    flash(f'El administrador "{admin.nombre_completo}" ha sido {accion}.', 'exito')
    return redirect(url_for('admin.gestionar_administradores', ver=1, q=busqueda))

@admin_bp.route('/administradores/<int:admin_id>/permisos', methods=['POST'])
@login_admin_requerido
@permiso_requerido('administradores')
def actualizar_permisos_administrador(admin_id):
    admin = Administrador.query.get_or_404(admin_id)
    busqueda = request.form.get('q', '').strip()

    # El administrador principal conserva siempre todos sus beneficios.
    if admin.es_principal:
        flash('Los permisos del administrador principal están protegidos y no pueden modificarse.', 'error')
        return redirect(url_for('admin.gestionar_administradores', ver=1, q=busqueda))

    # Evitar que el administrador en sesión se quite a sí mismo el permiso de administradores por accidente
    perm_admin = 'perm_administradores' in request.form
    if admin.id == session.get('admin_id') and not perm_admin:
        flash('No puedes quitarte a ti mismo el permiso de gestionar administradores.', 'error')
        return redirect(url_for('admin.gestionar_administradores', ver=1, q=busqueda))

    nuevos_permisos = {
        'estudiantes': 'perm_estudiantes' in request.form,
        'modulos': 'perm_modulos' in request.form,
        'actividades': 'perm_actividades' in request.form,
        'resultados': 'perm_resultados' in request.form,
        'administradores': perm_admin
    }

    admin.permisos = nuevos_permisos
    db.session.commit()

    flash(f'Permisos actualizados para "{admin.nombre_completo}".', 'exito')
    return redirect(url_for('admin.gestionar_administradores', ver=1, q=busqueda))

@admin_bp.route('/administradores/<int:admin_id>/editar', methods=['POST'])
@login_admin_requerido
@permiso_requerido('administradores')
def editar_administrador(admin_id):
    admin = Administrador.query.get_or_404(admin_id)
    busqueda = request.form.get('q', '').strip()
    destino = url_for('admin.gestionar_administradores', ver=1, q=busqueda)

    # Solo el propio administrador principal puede modificar sus datos.
    if admin.es_principal and admin.id != session.get('admin_id'):
        flash('Solo el administrador principal puede modificar sus propios datos.', 'error')
        return redirect(destino)

    nombre_completo = " ".join((request.form.get('nombre_completo') or '').split())
    correo = request.form.get('correo', '').strip().lower()
    nueva_contrasena = request.form.get('nueva_contrasena', '').strip()
    confirmar_contrasena = request.form.get('confirmar_contrasena', '').strip()

    if not nombre_completo or not correo:
        flash('El nombre y el correo electrónico son obligatorios.', 'error')
        return redirect(destino)

    nombre_validado, error_nombre = validar_nombre_completo(nombre_completo)
    if error_nombre:
        flash(error_nombre, 'error')
        return redirect(destino)

    if '@' not in correo or '.' not in correo:
        flash('Por favor ingresa un correo electrónico válido.', 'error')
        return redirect(destino)

    duplicado = Administrador.query.filter_by(correo=correo).first()
    if duplicado and duplicado.id != admin.id:
        flash('Ya existe otro administrador registrado con ese correo electrónico.', 'error')
        return redirect(destino)

    if nueva_contrasena or confirmar_contrasena:
        if not nueva_contrasena or not confirmar_contrasena:
            flash('Completa ambas contraseñas para cambiarla.', 'error')
            return redirect(destino)
        if not contrasena_segura(nueva_contrasena):
            flash('La contraseña debe tener entre 8 y 15 caracteres, incluir letras, números y caracteres especiales.', 'error')
            return redirect(destino)
        if nueva_contrasena != confirmar_contrasena:
            flash('Las contraseñas no coinciden.', 'error')
            return redirect(destino)
        admin.set_password(nueva_contrasena)
        admin.reiniciar_intentos()

    admin.nombre_completo = nombre_validado
    admin.correo = correo
    db.session.commit()

    if admin.id == session.get('admin_id'):
        session['admin_nombre'] = admin.nombre_completo
        session['nombre'] = admin.nombre_completo

    flash(f'Datos del administrador "{admin.nombre_completo}" actualizados.', 'exito')
    return redirect(destino)

@admin_bp.route('/estudiantes', methods=['GET', 'POST'])
@login_admin_requerido
@permiso_requerido('estudiantes')
def gestionar_estudiantes():
    datos_form = {}

    if request.method == 'POST':
        nombre_completo = " ".join((request.form.get('nombre_completo') or '').split())
        codigo_acceso = (request.form.get('codigo_acceso') or '').strip()
        nombre_acudiente = " ".join((request.form.get('nombre_acudiente') or '').split())
        autorizacion_datos = 'autorizacion_datos' in request.form
        tema_contraste = request.form.get('tema_contraste', 'blanco_negro')
        tamano_letra = _entero_en_rango(request.form.get('tamano_letra'), 16, 32, 20)
        volumen_audio = _entero_en_rango(request.form.get('volumen_audio'), 0, 100, 50)
        try:
            velocidad_audio = float(request.form.get('velocidad_audio', 1.0))
        except (TypeError, ValueError):
            velocidad_audio = 1.0
        velocidad_audio = max(0.5, min(2.0, velocidad_audio))

        datos_form = {
            'nombre_completo': nombre_completo,
            'codigo_acceso': codigo_acceso,
            'nombre_acudiente': nombre_acudiente,
            'autorizacion_datos': autorizacion_datos
        }

        nombre_est_validado, error_est = validar_nombre_completo(nombre_completo)
        nombre_acu_validado, error_acu = validar_nombre_completo(nombre_acudiente)

        if not nombre_completo or not nombre_acudiente:
            flash('El nombre del estudiante y del acudiente son obligatorios.', 'error')
        elif error_est:
            flash(f'Nombre del estudiante: {error_est}', 'error')
        elif error_acu:
            flash(f'Nombre del acudiente: {error_acu}', 'error')
        elif not (codigo_acceso.isdigit() and len(codigo_acceso) == 4):
            flash('El codigo de acceso debe tener exactamente 4 números.', 'error')
        elif not autorizacion_datos:
            flash('Debes marcar la autorización de tratamiento de datos del menor (Ley 1581 de 2012).', 'error')
        elif Estudiante.query.filter(Estudiante.nombre_completo.ilike(nombre_est_validado)).first():
            flash('Ya existe un estudiante registrado con ese nombre completo.', 'error')
        elif Estudiante.query.filter_by(codigo_acceso=codigo_acceso).first():
            flash('Ya existe un estudiante con ese codigo de acceso.', 'error')
        else:
            nuevo_est = Estudiante(
                nombre_completo=nombre_est_validado,
                codigo_acceso=codigo_acceso,
                nombre_acudiente=nombre_acu_validado,
                autorizacion_datos=True,
                tema_contraste=tema_contraste,
                tamano_letra=tamano_letra,
                volumen_audio=volumen_audio,
                velocidad_audio=velocidad_audio
            )
            db.session.add(nuevo_est)
            db.session.commit()

            flash(f'Estudiante "{nombre_est_validado}" registrado correctamente. Codigo de acceso: {codigo_acceso}.', 'exito')
            return redirect(url_for('admin.gestionar_estudiantes', ver=1))

    busqueda = request.args.get('q', '').strip()
    ver_registros = request.args.get('ver') == '1' or bool(busqueda)
    estudiantes = []

    if ver_registros:
        consulta = Estudiante.query
        if busqueda:
            consulta = consulta.filter(Estudiante.nombre_completo.ilike(f'%{busqueda}%'))
        estudiantes = consulta.order_by(Estudiante.creado_en.desc()).all()

    return render_template(
        'admin/estudiantes.html',
        estudiantes=estudiantes,
        mostrar_lista=ver_registros,
        busqueda=busqueda,
        datos_form=datos_form
    )

@admin_bp.route('/estudiantes/<int:estudiante_id>/estado', methods=['POST'])
@login_admin_requerido
@permiso_requerido('estudiantes')
def cambiar_estado_estudiante(estudiante_id):
    est = Estudiante.query.get_or_404(estudiante_id)
    busqueda = request.form.get('q', '').strip()

    est.activo = not est.activo
    db.session.commit()

    estado_txt = 'habilitado' if est.activo else 'deshabilitado'
    flash(f'El estudiante "{est.nombre_completo}" ha sido {estado_txt}.', 'exito')
    return redirect(url_for('admin.gestionar_estudiantes', ver=1, q=busqueda))

@admin_bp.route('/estudiantes/<int:estudiante_id>/editar', methods=['POST'])
@login_admin_requerido
@permiso_requerido('estudiantes')
def editar_estudiante(estudiante_id):
    est = Estudiante.query.get_or_404(estudiante_id)
    busqueda = request.form.get('q', '').strip()

    nombre_completo = " ".join((request.form.get('nombre_completo') or '').split())
    codigo_acceso = (request.form.get('codigo_acceso') or '').strip()
    nombre_acudiente = " ".join((request.form.get('nombre_acudiente') or '').split())

    if not nombre_completo or not nombre_acudiente:
        flash('El nombre del estudiante y del acudiente no pueden quedar vacíos.', 'error')
        return redirect(url_for('admin.gestionar_estudiantes', ver=1, q=busqueda))

    nombre_est_validado, error_est = validar_nombre_completo(nombre_completo)
    if error_est:
        flash(f'Nombre del estudiante: {error_est}', 'error')
        return redirect(url_for('admin.gestionar_estudiantes', ver=1, q=busqueda))

    nombre_acu_validado, error_acu = validar_nombre_completo(nombre_acudiente)
    if error_acu:
        flash(f'Nombre del acudiente: {error_acu}', 'error')
        return redirect(url_for('admin.gestionar_estudiantes', ver=1, q=busqueda))

    if not (codigo_acceso.isdigit() and len(codigo_acceso) == 4):
        flash('El codigo de acceso debe tener exactamente 4 números.', 'error')
        return redirect(url_for('admin.gestionar_estudiantes', ver=1, q=busqueda))

    duplicado = Estudiante.query.filter(Estudiante.nombre_completo.ilike(nombre_est_validado)).first()
    if duplicado and duplicado.id != est.id:
        flash('Ya existe otro estudiante con ese nombre completo.', 'error')
        return redirect(url_for('admin.gestionar_estudiantes', ver=1, q=busqueda))

    codigo_existente = Estudiante.query.filter_by(codigo_acceso=codigo_acceso).first()
    if codigo_existente and codigo_existente.id != est.id:
        flash('Ya existe otro estudiante con ese codigo de acceso.', 'error')
        return redirect(url_for('admin.gestionar_estudiantes', ver=1, q=busqueda))

    try:
        velocidad_audio = float(request.form.get('velocidad_audio', 1.0))
    except (TypeError, ValueError):
        velocidad_audio = 1.0

    est.nombre_completo = nombre_est_validado
    est.codigo_acceso = codigo_acceso
    est.nombre_acudiente = nombre_acu_validado
    est.tema_contraste = request.form.get('tema_contraste', 'blanco_negro')
    est.tamano_letra = _entero_en_rango(request.form.get('tamano_letra'), 16, 32, 20)
    est.volumen_audio = _entero_en_rango(request.form.get('volumen_audio'), 0, 100, 50)
    est.velocidad_audio = max(0.5, min(2.0, velocidad_audio))

    db.session.commit()
    flash(f'Datos y perfil de accesibilidad de "{est.nombre_completo}" actualizados.', 'exito')
    return redirect(url_for('admin.gestionar_estudiantes', ver=1, q=busqueda))


def _nombre_duplicado(modelo, campo, valor, excluir_id=None):
    valor_norm = normalizar_nombre(valor)
    for item in modelo.query.all():
        actual = normalizar_nombre(getattr(item, campo) or "")
        if actual == valor_norm and item.id != excluir_id:
            return True
    return False


def _entero_en_rango(valor, minimo, maximo, por_defecto):
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        return por_defecto
    return max(minimo, min(maximo, numero))


def _guardar_imagen_modulo(archivo):
    """Valida y guarda la imagen de un modulo. Devuelve (nombre_archivo, error)."""
    if archivo is None or not archivo.filename:
        return None, None

    nombre_seguro = secure_filename(archivo.filename)
    if "." not in nombre_seguro:
        return None, "La imagen debe tener una extensi\u00f3n v\u00e1lida (PNG, JPG, JPEG, GIF o WEBP)."

    extension = nombre_seguro.rsplit(".", 1)[1].lower()
    if extension not in current_app.config["EXTENSIONES_IMAGEN"]:
        return None, "Formato de imagen no permitido. Usa PNG, JPG, JPEG, GIF o WEBP."

    archivo.stream.seek(0, os.SEEK_END)
    tamanio = archivo.stream.tell()
    archivo.stream.seek(0)
    limite = int(current_app.config.get("MAX_IMAGEN_MODULO_BYTES", 15 * 1024 * 1024))
    if tamanio > limite:
        limite_mb = max(1, limite // (1024 * 1024))
        return None, f"La imagen supera el l\u00edmite de {limite_mb} MB y no se puede agregar."

    carpeta = Path(current_app.static_folder) / current_app.config["IMAGENES_MODULOS_DIR"]
    carpeta.mkdir(parents=True, exist_ok=True)
    nombre_unico = f"{uuid.uuid4().hex}_{nombre_seguro}"
    archivo.save(str(carpeta / nombre_unico))
    return nombre_unico, None


def _eliminar_imagen_modulo(nombre):
    if not nombre:
        return
    ruta = Path(current_app.static_folder) / current_app.config["IMAGENES_MODULOS_DIR"] / nombre
    try:
        ruta.unlink()
    except FileNotFoundError:
        pass


def _guardar_video_modulo(archivo):
    """Valida y guarda un video de leccion subido. Devuelve (nombre_archivo, error)."""
    if archivo is None or not archivo.filename:
        return None, None

    nombre_seguro = secure_filename(archivo.filename)
    if "." not in nombre_seguro:
        return None, "El video debe tener una extensi\u00f3n v\u00e1lida (MP4, WEBM o MOV)."

    extension = nombre_seguro.rsplit(".", 1)[1].lower()
    permitidas = current_app.config.get("EXTENSIONES_VIDEO", {"mp4", "webm", "mov"})
    if extension not in permitidas:
        return None, "Formato de video no permitido. Usa MP4, WEBM o MOV."

    archivo.stream.seek(0, os.SEEK_END)
    tamanio = archivo.stream.tell()
    archivo.stream.seek(0)
    limite = int(current_app.config.get("MAX_VIDEO_MODULO_BYTES", 200 * 1024 * 1024))
    if tamanio > limite:
        limite_mb = max(1, limite // (1024 * 1024))
        return None, f"El video supera el l\u00edmite de {limite_mb} MB y no se puede agregar."

    carpeta = Path(current_app.static_folder) / current_app.config.get("VIDEOS_MODULOS_DIR", "videos")
    carpeta.mkdir(parents=True, exist_ok=True)
    nombre_unico = f"{uuid.uuid4().hex}_{nombre_seguro}"
    archivo.save(str(carpeta / nombre_unico))
    return nombre_unico, None


def _eliminar_video_modulo(nombre):
    """Elimina un video subido localmente (solo archivos con prefijo uuid_)."""
    if not nombre:
        return
    nombre = str(nombre).strip()
    # No borrar URLs ni rutas absolutas ni videos base conocidos sin prefijo uuid.
    if nombre.startswith(("http://", "https://", "/")):
        return
    if not re.match(r"^[a-f0-9]{32}_.+", nombre):
        return
    ruta = Path(current_app.static_folder) / current_app.config.get("VIDEOS_MODULOS_DIR", "videos") / nombre
    try:
        ruta.unlink()
    except FileNotFoundError:
        pass


@admin_bp.route('/modulos', methods=['GET', 'POST'])
@login_admin_requerido
@permiso_requerido('modulos')
def gestionar_modulos():
    datos_form = {}

    if request.method == 'POST':
        nombre = (request.form.get('nombre') or '').strip()
        descripcion_audio = (request.form.get('descripcion_audio') or '').strip()
        archivo_imagen = request.files.get('imagen')
        datos_form = {'nombre': nombre, 'descripcion_audio': descripcion_audio}

        if not nombre or not descripcion_audio:
            flash('El nombre y la descripci?n de audio son obligatorios.', 'error')
        elif _nombre_duplicado(Modulo, 'nombre', nombre):
            flash('Ya existe un m?dulo con ese nombre.', 'error')
        else:
            imagen, error_imagen = _guardar_imagen_modulo(archivo_imagen)
            if error_imagen:
                flash(error_imagen, 'error')
            else:
                db.session.add(Modulo(
                    nombre=nombre,
                    descripcion_audio=descripcion_audio,
                    imagen=imagen,
                    activo=True,
                ))
                db.session.commit()
                flash(f'M?dulo "{nombre}" creado correctamente.', 'exito')
                return redirect(url_for('admin.gestionar_modulos', ver=1))

    busqueda = request.args.get('q', '').strip()
    ver_registros = request.args.get('ver') == '1' or bool(busqueda)
    modulos = []
    if ver_registros:
        consulta = Modulo.query
        if busqueda:
            consulta = consulta.filter(Modulo.nombre.ilike(f'%{busqueda}%'))
        modulos = consulta.order_by(Modulo.id.desc()).all()

    return render_template(
        'admin/modulos.html',
        modulos=modulos,
        mostrar_lista=ver_registros,
        busqueda=busqueda,
        datos_form=datos_form,
    )


@admin_bp.route('/modulos/<int:modulo_id>/estado', methods=['POST'])
@login_admin_requerido
@permiso_requerido('modulos')
def cambiar_estado_modulo(modulo_id):
    modulo = Modulo.query.get_or_404(modulo_id)
    busqueda = (request.form.get('q') or '').strip()
    modulo.activo = not modulo.activo
    db.session.commit()
    estado = 'habilitado' if modulo.activo else 'deshabilitado'
    flash(f'El m?dulo "{modulo.nombre}" ha sido {estado}.', 'exito')
    return redirect(url_for('admin.gestionar_modulos', ver=1, q=busqueda))


@admin_bp.route('/modulos/<int:modulo_id>/editar', methods=['POST'])
@login_admin_requerido
@permiso_requerido('modulos')
def editar_modulo(modulo_id):
    modulo = Modulo.query.get_or_404(modulo_id)
    busqueda = (request.form.get('q') or '').strip()
    nombre = (request.form.get('nombre') or '').strip()
    descripcion_audio = (request.form.get('descripcion_audio') or '').strip()
    archivo_imagen = request.files.get('imagen')

    if not nombre or not descripcion_audio:
        flash('El nombre y la descripci?n de audio son obligatorios.', 'error')
        return redirect(url_for('admin.gestionar_modulos', ver=1, q=busqueda))
    if _nombre_duplicado(Modulo, 'nombre', nombre, excluir_id=modulo.id):
        flash('Ya existe otro m?dulo con ese nombre.', 'error')
        return redirect(url_for('admin.gestionar_modulos', ver=1, q=busqueda))

    eliminar_imagen = (request.form.get('eliminar_imagen') or '').strip().lower() in {'1', 'true', 'on', 'si', 'sí'}
    imagen, error_imagen = _guardar_imagen_modulo(archivo_imagen)
    if error_imagen:
        flash(error_imagen, 'error')
        return redirect(url_for('admin.gestionar_modulos', ver=1, q=busqueda))
    if imagen:
        _eliminar_imagen_modulo(modulo.imagen)
        modulo.imagen = imagen
    elif eliminar_imagen and modulo.imagen:
        _eliminar_imagen_modulo(modulo.imagen)
        modulo.imagen = None

    modulo.nombre = nombre
    modulo.descripcion_audio = descripcion_audio
    db.session.commit()
    flash(f'M?dulo "{modulo.nombre}" actualizado.', 'exito')
    return redirect(url_for('admin.gestionar_modulos', ver=1, q=busqueda))


def _cargar_preguntas(raw):
    import json

    from app.services.gemini_service import es_pista_visual, pista_accesible_para

    if not raw:
        return None, 'Debes ingresar al menos una pregunta en formato JSON.'
    try:
        preguntas = json.loads(raw)
    except Exception:
        return None, 'El formato de preguntas no es JSON válido.'
    if not isinstance(preguntas, list) or not preguntas:
        return None, 'Las preguntas deben ser una lista JSON con al menos una pregunta.'

    # Toda actividad nueva o editada queda con pistas solo de sonido, voz y tacto.
    ajustadas = 0
    for pregunta in preguntas:
        if not isinstance(pregunta, dict):
            continue
        original = str(pregunta.get("pista") or pregunta.get("audio") or "").strip()
        segura = pista_accesible_para(pregunta)
        pregunta["pista"] = segura
        if str(pregunta.get("audio") or "").strip() or es_pista_visual(original):
            pregunta["audio"] = f"Pista. {segura}"
        if original != segura:
            ajustadas += 1
    if ajustadas:
        flash(f'Se ajustaron {ajustadas} pista(s) para que sean solo de sonido y tacto.', 'info')
    return preguntas, None


@admin_bp.route('/actividades', methods=['GET', 'POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def gestionar_actividades():
    datos_form = {}
    modulos = Modulo.query.order_by(Modulo.nombre.asc()).all()
    niveles = Nivel.query.order_by(Nivel.modulo_id.asc(), Nivel.numero.asc()).all()
    niveles_por_modulo = {}
    for n in niveles:
        niveles_por_modulo.setdefault(n.modulo_id, []).append({'numero': n.numero, 'nombre': n.nombre})

    if request.method == 'POST':
        modulo_id = request.form.get('modulo_id', type=int)
        nivel = _entero_en_rango(request.form.get('nivel'), 1, 10, 0)
        titulo = (request.form.get('titulo') or '').strip()
        instruccion_audio = (request.form.get('instruccion_audio') or '').strip()
        preguntas_raw = (request.form.get('preguntas_json') or '').strip()
        datos_form = {
            'modulo_id': modulo_id or '',
            'nivel': request.form.get('nivel', ''),
            'titulo': titulo,
            'instruccion_audio': instruccion_audio,
            'preguntas_json': preguntas_raw,
        }

        modulo = Modulo.query.get(modulo_id) if modulo_id else None
        preguntas, error_preguntas = _cargar_preguntas(preguntas_raw)
        nivel_valido = None
        if modulo and nivel >= 1:
            nivel_valido = Nivel.query.filter_by(modulo_id=modulo.id, numero=nivel).first()

        if not modulo:
            flash('Selecciona un módulo válido.', 'error')
        elif nivel < 1:
            flash('Selecciona un nivel válido.', 'error')
        elif not nivel_valido:
            flash('El nivel seleccionado no pertenece al módulo elegido o no existe.', 'error')
        elif not titulo or not instruccion_audio:
            flash('El título y la instrucción de audio son obligatorios.', 'error')
        elif error_preguntas:
            flash(error_preguntas, 'error')
        else:
            db.session.add(Actividad(
                modulo_id=modulo.id,
                nivel=nivel_valido.numero,
                titulo=titulo,
                instruccion_audio=instruccion_audio,
                preguntas=preguntas,
                activo=True,
            ))
            db.session.commit()
            flash(f'Actividad "{titulo}" creada correctamente.', 'exito')
            return redirect(url_for('admin.gestionar_actividades', ver=1))

    busqueda = request.args.get('q', '').strip()
    ver_registros = request.args.get('ver') == '1' or bool(busqueda)
    actividades = []
    if ver_registros:
        consulta = Actividad.query.join(Modulo)
        if busqueda:
            filtro = f'%{busqueda}%'
            consulta = consulta.filter(or_(Actividad.titulo.ilike(filtro), Modulo.nombre.ilike(filtro)))
        actividades = consulta.order_by(Actividad.creado_en.desc()).all()

    return render_template(
        'admin/actividades.html',
        actividades=actividades,
        modulos=modulos,
        mostrar_lista=ver_registros,
        busqueda=busqueda,
        datos_form=datos_form,
        niveles_por_modulo=niveles_por_modulo,
    )


@admin_bp.route('/actividades/<int:actividad_id>/estado', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def cambiar_estado_actividad(actividad_id):
    actividad = Actividad.query.get_or_404(actividad_id)
    busqueda = (request.form.get('q') or '').strip()
    actividad.activo = not actividad.activo
    db.session.commit()
    estado = 'habilitada' if actividad.activo else 'deshabilitada'
    flash(f'La actividad "{actividad.titulo}" ha sido {estado}.', 'exito')
    return redirect(url_for('admin.gestionar_actividades', ver=1, q=busqueda))


@admin_bp.route('/actividades/<int:actividad_id>/editar', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def editar_actividad(actividad_id):
    actividad = Actividad.query.get_or_404(actividad_id)
    busqueda = (request.form.get('q') or '').strip()

    modulo_id = request.form.get('modulo_id', type=int)
    modulo = Modulo.query.get(modulo_id) if modulo_id else None
    nivel = _entero_en_rango(request.form.get('nivel'), 1, 10, 0)
    titulo = (request.form.get('titulo') or '').strip()
    instruccion_audio = (request.form.get('instruccion_audio') or '').strip()
    preguntas, error_preguntas = _cargar_preguntas((request.form.get('preguntas_json') or '').strip())

    nivel_valido = None
    if modulo and nivel >= 1:
        nivel_valido = Nivel.query.filter_by(modulo_id=modulo.id, numero=nivel).first()

    if not modulo:
        flash('Selecciona un módulo válido.', 'error')
    elif nivel < 1:
        flash('Selecciona un nivel válido.', 'error')
    elif not nivel_valido:
        flash('El nivel seleccionado no pertenece al módulo elegido o no existe.', 'error')
    elif not titulo or not instruccion_audio:
        flash('El título y la instrucción de audio son obligatorios.', 'error')
    elif error_preguntas:
        flash(error_preguntas, 'error')
    else:
        actividad.modulo_id = modulo.id
        actividad.nivel = nivel_valido.numero
        actividad.titulo = titulo
        actividad.instruccion_audio = instruccion_audio
        actividad.preguntas = preguntas
        db.session.commit()
        flash(f'Actividad "{actividad.titulo}" actualizada.', 'exito')

    return redirect(url_for('admin.gestionar_actividades', ver=1, q=busqueda))



NIVELES_BASE = {
    1: {'nombre': 'Básico', 'descripcion': 'Nivel inicial: conceptos base y primeros ejercicios.'},
    2: {'nombre': 'Intermedio', 'descripcion': 'Nivel medio: refuerzo y mayor dificultad.'},
    3: {'nombre': 'Avanzado', 'descripcion': 'Nivel final: retos y aplicación de lo aprendido.'},
}


# ---------------------------------------------------------------------------
# NIVELES: constructores de rutas (temas, secuencia y actividad final)
# ---------------------------------------------------------------------------
def _siguiente_orden_nivel(modulo_id: int) -> int:
    max_orden = (
        db.session.query(db.func.max(Nivel.orden))
        .filter(Nivel.modulo_id == modulo_id)
        .scalar()
        or 0
    )
    return int(max_orden) + 1


def _siguiente_orden_tema(nivel_id: int) -> int:
    max_orden = (
        db.session.query(db.func.max(Tema.orden)).filter(Tema.nivel_id == nivel_id).scalar()
        or 0
    )
    return int(max_orden) + 1


def _siguiente_orden_item(tema_id: int) -> int:
    max_orden = (
        db.session.query(db.func.max(TemaItem.orden)).filter(TemaItem.tema_id == tema_id).scalar()
        or 0
    )
    return int(max_orden) + 1


def _resumen_nivel_admin(nivel: Nivel) -> dict:
    temas = sorted(nivel.temas or [], key=lambda t: (t.orden or 0, t.id))
    videos = 0
    actividades_ids = set()
    for tema in temas:
        for item in tema.items:
            if item.tipo == 'video':
                videos += 1
            elif item.tipo == 'actividad' and item.actividad_id:
                actividades_ids.add(item.actividad_id)
    final = nivel.actividad_final
    if final is not None:
        actividades_ids.discard(final.id)
    # Actividades legadas asignadas desde el banco con el campo Actividad.nivel.
    legadas = Actividad.query.filter_by(
        modulo_id=nivel.modulo_id, nivel=nivel.numero, activo=True
    ).all()
    for act in legadas:
        if final is None or act.id != final.id:
            actividades_ids.add(act.id)
    return {
        'temas_count': len(temas),
        'videos_count': videos,
        'actividades_count': len(actividades_ids),
        'tiene_actividad_final': final is not None,
        'actividad_final': final,
    }


def _ordenar_niveles_modulo(modulo_id: int):
    niveles = (
        Nivel.query.filter_by(modulo_id=modulo_id)
        .order_by(Nivel.orden.asc(), Nivel.numero.asc(), Nivel.id.asc())
        .all()
    )
    for idx, nivel in enumerate(niveles, start=1):
        nivel.orden = idx
    return niveles


def _reordenar_temas_nivel(nivel_id: int):
    temas = (
        Tema.query.filter_by(nivel_id=nivel_id)
        .order_by(Tema.orden.asc(), Tema.id.asc())
        .all()
    )
    for idx, tema in enumerate(temas, start=1):
        tema.orden = idx
    return temas


def _reordenar_items_tema(tema_id: int):
    items = (
        TemaItem.query.filter_by(tema_id=tema_id)
        .order_by(TemaItem.orden.asc(), TemaItem.id.asc())
        .all()
    )
    for idx, item in enumerate(items, start=1):
        item.orden = idx
    return items


def _reordenar_por_ids(modelo, ids_recibidos, campo_padre=None, padre_id=None):
    if not isinstance(ids_recibidos, list) or not ids_recibidos:
        return False
    try:
        ids = [int(x) for x in ids_recibidos]
    except (TypeError, ValueError):
        return False
    items = modelo.query.filter(modelo.id.in_(ids)).all()
    if campo_padre is not None:
        items = [i for i in items if getattr(i, campo_padre) == padre_id]
    if not items:
        return False
    por_id = {i.id: i for i in items}
    ordenados = []
    for id_ in ids:
        if id_ in por_id and por_id[id_] not in ordenados:
            ordenados.append(por_id[id_])
    for item in items:
        if item not in ordenados:
            ordenados.append(item)
    for idx, item in enumerate(ordenados, start=1):
        item.orden = idx
    return True


def _actividad_en_temas_modulo(actividad_id: int, modulo_id: int) -> bool:
    """Indica si una actividad sigue formando parte de la secuencia de algún nivel."""
    return (
        TemaItem.query.join(Tema, TemaItem.tema_id == Tema.id)
        .join(Nivel, Tema.nivel_id == Nivel.id)
        .filter(
            TemaItem.tipo == 'actividad',
            TemaItem.actividad_id == actividad_id,
            Nivel.modulo_id == modulo_id,
        )
        .first()
        is not None
    )


def _limpiar_actividad_legada_si_suelta(actividad_id: int, modulo_id: int, numero: int) -> None:
    """Quita el nivel legado de una actividad que ya no está en la secuencia.

    No toca actividades legadas que nunca se agregaron a un tema (por ejemplo,
    creadas desde el banco de actividades): esas siguen funcionando como
    respaldo hasta que el administrador las agregue a la secuencia.
    """
    if _actividad_en_temas_modulo(actividad_id, modulo_id):
        return
    actividad = db.session.get(Actividad, actividad_id)
    if actividad is not None and actividad.nivel == numero:
        actividad.nivel = None
        actividad.orden = 0


def _sincronizar_actividades_nivel(nivel_id: int) -> None:
    """Alinea el campo legado Actividad.nivel/orden con la secuencia de temas."""
    nivel = Nivel.query.get(nivel_id)
    if not nivel:
        return
    modulo_id = nivel.modulo_id
    numero = nivel.numero
    actividades_modulo = Actividad.query.filter_by(modulo_id=modulo_id).all()
    mapa = {a.id: a for a in actividades_modulo}
    temas = (
        Tema.query.filter_by(nivel_id=nivel_id)
        .order_by(Tema.orden.asc(), Tema.id.asc())
        .all()
    )
    orden = 0
    vistos = set()
    for tema in temas:
        items = (
            TemaItem.query.filter_by(tema_id=tema.id)
            .order_by(TemaItem.orden.asc(), TemaItem.id.asc())
            .all()
        )
        for item in items:
            if item.tipo == 'actividad' and item.actividad_id in mapa and item.actividad_id not in vistos:
                orden += 1
                mapa[item.actividad_id].nivel = numero
                mapa[item.actividad_id].orden = orden
                vistos.add(item.actividad_id)


def _video_desde_formulario(requerido: bool = True):
    fuente = (request.form.get('video_fuente') or 'url').strip().lower()
    url = (request.form.get('video_leccion') or '').strip()
    archivo = request.files.get('video_archivo')
    if fuente == 'archivo':
        if archivo and archivo.filename:
            nombre, error = _guardar_video_modulo(archivo)
            return nombre, error
        if requerido:
            return None, 'Selecciona un archivo de video (MP4, WEBM o MOV).'
        return None, None
    if not url:
        if requerido:
            return None, 'Pega un enlace de video válido (YouTube, Google Drive o URL .mp4).'
        return None, None
    if len(url) > 500:
        return None, 'El enlace del video es demasiado largo (máximo 500 caracteres).'
    if not re.match(r'^https?://', url, re.IGNORECASE):
        return None, 'El enlace del video debe comenzar con http:// o https://.'
    return url, None


def _actualizar_video_item(item: TemaItem):
    """Actualiza el video de un TemaItem. Devuelve mensaje de error o None."""
    fuente = (request.form.get('video_fuente') or 'url').strip().lower()
    if fuente == 'archivo':
        archivo = request.files.get('video_archivo')
        if archivo and archivo.filename:
            nombre, error = _guardar_video_modulo(archivo)
            if error:
                return error
            _eliminar_video_modulo(item.video_url)
            item.video_url = nombre
        # sin archivo nuevo se conserva el video actual
        return None
    url = (request.form.get('video_leccion') or '').strip()
    if not url:
        return 'Pega un enlace de video válido (YouTube, Google Drive o URL .mp4).'
    if len(url) > 500:
        return 'El enlace del video es demasiado largo (máximo 500 caracteres).'
    if not re.match(r'^https?://', url, re.IGNORECASE):
        return 'El enlace del video debe comenzar con http:// o https://.'
    if url != (item.video_url or ''):
        _eliminar_video_modulo(item.video_url)
        item.video_url = url
    return None


@admin_bp.route('/niveles')
@login_admin_requerido
@permiso_requerido('actividades')
def gestionar_niveles():
    busqueda = (request.args.get('q') or '').strip()
    modulo_id = request.args.get('modulo_id', type=int)
    consulta = Modulo.query
    if busqueda:
        consulta = consulta.filter(Modulo.nombre.ilike(f'%{busqueda}%'))
    modulos = consulta.order_by(Modulo.nombre.asc()).all()
    modulo_seleccionado = Modulo.query.get(modulo_id) if modulo_id else (modulos[0] if modulos else None)

    niveles = []
    siguiente_numero = 1
    if modulo_seleccionado:
        niveles_db = (
            Nivel.query.filter_by(modulo_id=modulo_seleccionado.id)
            .order_by(Nivel.orden.asc(), Nivel.numero.asc(), Nivel.id.asc())
            .all()
        )
        for nivel in niveles_db:
            resumen = _resumen_nivel_admin(nivel)
            niveles.append({
                'id': nivel.id,
                'numero': nivel.numero,
                'nombre': nivel.nombre,
                'descripcion': nivel.descripcion or '',
                'temas_count': resumen['temas_count'],
                'actividades_count': resumen['actividades_count'],
                'tiene_actividad_final': resumen['tiene_actividad_final'],
                'actividad_final': resumen['actividad_final'],
            })
        existentes = {n['numero'] for n in niveles}
        for numero in range(1, 11):
            if numero not in existentes:
                siguiente_numero = numero
                break

    return render_template(
        'admin/niveles.html',
        modulos=modulos,
        modulo_seleccionado=modulo_seleccionado,
        niveles=niveles,
        busqueda=busqueda,
        siguiente_numero=siguiente_numero,
    )


@admin_bp.route('/niveles/crear', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def crear_nivel():
    modulo_id = request.form.get('modulo_id', type=int)
    numero = _entero_en_rango(request.form.get('numero'), 1, 10, 0)
    nombre = (request.form.get('nombre') or '').strip()
    descripcion = (request.form.get('descripcion') or '').strip()
    modulo = Modulo.query.get(modulo_id) if modulo_id else None

    if not modulo:
        flash('Selecciona un módulo válido.', 'error')
        return redirect(url_for('admin.gestionar_niveles'))
    if numero < 1:
        flash('El número de nivel debe estar entre 1 y 10.', 'error')
        return redirect(url_for('admin.gestionar_niveles', modulo_id=modulo.id))
    if not nombre:
        flash('El nombre del nivel es obligatorio.', 'error')
        return redirect(url_for('admin.gestionar_niveles', modulo_id=modulo.id))

    existente = Nivel.query.filter_by(modulo_id=modulo.id, numero=numero).first()
    if existente:
        flash(f'Ya existe un nivel con el número {numero} en "{modulo.nombre}".', 'error')
        return redirect(url_for('admin.gestionar_niveles', modulo_id=modulo.id))

    base = NIVELES_BASE.get(numero, {})
    db.session.add(Nivel(
        modulo_id=modulo.id,
        numero=numero,
        nombre=nombre[:80],
        descripcion=(descripcion or base.get('descripcion') or '')[:300] or None,
        orden=_siguiente_orden_nivel(modulo.id),
        puntaje_minimo_aprobacion=80,
    ))
    db.session.commit()
    flash(f'Nivel {numero} "{nombre[:80]}" creado correctamente.', 'exito')
    return redirect(url_for('admin.gestionar_niveles', modulo_id=modulo.id))


@admin_bp.route('/niveles/<int:nivel_id>/editar', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def editar_nivel(nivel_id):
    nivel = Nivel.query.get_or_404(nivel_id)
    nombre = (request.form.get('nombre') or '').strip()
    descripcion = (request.form.get('descripcion') or '').strip()

    if not nombre:
        flash('El nombre del nivel es obligatorio.', 'error')
        return redirect(url_for('admin.gestionar_niveles', modulo_id=nivel.modulo_id))

    nivel.nombre = nombre[:80]
    nivel.descripcion = descripcion[:300] or None
    db.session.commit()
    flash(f'Información del nivel {nivel.numero} actualizada.', 'exito')
    return redirect(url_for('admin.gestionar_niveles', modulo_id=nivel.modulo_id))


@admin_bp.route('/niveles/<int:nivel_id>/eliminar', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def eliminar_nivel(nivel_id):
    nivel = Nivel.query.get_or_404(nivel_id)
    modulo_id = nivel.modulo_id
    numero = nivel.numero
    nombre = nivel.nombre

    # Las actividades vuelven al banco (sin nivel asignado).
    actividades = Actividad.query.filter_by(modulo_id=modulo_id, nivel=numero).all()
    for act in actividades:
        act.nivel = None
        act.orden = 0
    # Eliminar archivos de video locales de la secuencia del nivel.
    for tema in list(nivel.temas):
        for item in list(tema.items):
            if item.tipo == 'video':
                _eliminar_video_modulo(item.video_url)
    db.session.delete(nivel)
    db.session.commit()
    _ordenar_niveles_modulo(modulo_id)
    db.session.commit()
    flash(f'Nivel {numero} "{nombre}" eliminado.', 'exito')
    return redirect(url_for('admin.gestionar_niveles', modulo_id=modulo_id))


@admin_bp.route('/niveles/<int:nivel_id>/mover', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def mover_nivel(nivel_id):
    nivel = Nivel.query.get_or_404(nivel_id)
    direccion = (request.form.get('direccion') or '').strip()
    niveles = _ordenar_niveles_modulo(nivel.modulo_id)
    idx = next((i for i, n in enumerate(niveles) if n.id == nivel.id), None)
    if idx is not None:
        if direccion == 'subir' and idx > 0:
            niveles[idx].orden, niveles[idx - 1].orden = niveles[idx - 1].orden, niveles[idx].orden
        elif direccion == 'bajar' and idx < len(niveles) - 1:
            niveles[idx].orden, niveles[idx + 1].orden = niveles[idx + 1].orden, niveles[idx].orden
    db.session.commit()
    flash('Orden de niveles actualizado.', 'exito')
    return redirect(url_for('admin.gestionar_niveles', modulo_id=nivel.modulo_id))


@admin_bp.route('/niveles/reordenar', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def reordenar_niveles():
    payload = request.get_json(silent=True) or {}
    try:
        modulo_id = int(payload.get('modulo_id'))
    except (TypeError, ValueError):
        return jsonify(ok=False, error='Módulo inválido.'), 400
    modulo = Modulo.query.get(modulo_id)
    if not modulo:
        return jsonify(ok=False, error='Módulo no encontrado.'), 404
    if not _reordenar_por_ids(Nivel, payload.get('orden'), campo_padre='modulo_id', padre_id=modulo_id):
        return jsonify(ok=False, error='No se pudo guardar el orden de los niveles.'), 400
    db.session.commit()
    return jsonify(ok=True)


@admin_bp.route('/niveles/<int:nivel_id>/contenido')
@login_admin_requerido
@permiso_requerido('actividades')
def nivel_contenido(nivel_id):
    nivel = Nivel.query.get_or_404(nivel_id)
    modulo = nivel.modulo
    temas = (
        Tema.query.filter_by(nivel_id=nivel.id)
        .order_by(Tema.orden.asc(), Tema.id.asc())
        .all()
    )
    usadas_modulo = sorted({
        item.actividad_id
        for item in TemaItem.query.join(Tema, TemaItem.tema_id == Tema.id)
        .join(Nivel, Tema.nivel_id == Nivel.id)
        .filter(
            TemaItem.tipo == 'actividad',
            TemaItem.actividad_id.isnot(None),
            Nivel.modulo_id == modulo.id,
        )
        .all()
    })
    temas_data = []
    for tema in temas:
        items = (
            TemaItem.query.filter_by(tema_id=tema.id)
            .order_by(TemaItem.orden.asc(), TemaItem.id.asc())
            .all()
        )
        temas_data.append({
            'obj': tema,
            'id': tema.id,
            'titulo': tema.titulo,
            'orden': tema.orden,
            'items': items,
            'videos_count': sum(1 for i in items if i.tipo == 'video'),
            'actividades_count': sum(1 for i in items if i.tipo == 'actividad' and i.actividad_id),
            'usadas_modulo': usadas_modulo,
        })
    actividades_banco = (
        Actividad.query.filter_by(modulo_id=modulo.id)
        .order_by(Actividad.titulo.asc(), Actividad.id.asc())
        .all()
    )
    actividades_json = []
    for act in actividades_banco:
        preguntas = act.preguntas if isinstance(act.preguntas, list) else []
        actividades_json.append({
            'id': act.id,
            'titulo': act.titulo,
            'nivel_texto': f'Nivel {act.nivel}' if act.nivel is not None else 'Sin nivel asignado',
            'preguntas': len([p for p in preguntas if isinstance(p, dict)]),
            'activo': bool(act.activo),
        })
    abrir_tema_id = request.args.get('abrir', type=int)
    return render_template(
        'admin/nivel_contenido.html',
        nivel=nivel,
        modulo=modulo,
        temas=temas_data,
        actividades_banco=actividades_banco,
        actividades_json=actividades_json,
        abrir_tema_id=abrir_tema_id,
    )


# --------------------------- Temas ---------------------------
@admin_bp.route('/niveles/<int:nivel_id>/temas/crear', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def crear_tema(nivel_id):
    nivel = Nivel.query.get_or_404(nivel_id)
    titulo = (request.form.get('titulo') or '').strip()
    if not titulo:
        flash('El título del tema es obligatorio.', 'error')
        return redirect(url_for('admin.nivel_contenido', nivel_id=nivel.id))

    tema = Tema(
        nivel_id=nivel.id,
        titulo=titulo[:160],
        orden=_siguiente_orden_tema(nivel.id),
    )
    db.session.add(tema)
    db.session.commit()
    flash(f'Tema "{tema.titulo}" agregado.', 'exito')
    return redirect(url_for('admin.nivel_contenido', nivel_id=nivel.id, abrir=tema.id))


@admin_bp.route('/temas/<int:tema_id>/editar', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def editar_tema(tema_id):
    tema = Tema.query.get_or_404(tema_id)
    titulo = (request.form.get('titulo') or '').strip()
    if not titulo:
        flash('El título del tema es obligatorio.', 'error')
    else:
        tema.titulo = titulo[:160]
        db.session.commit()
        flash(f'Tema "{tema.titulo}" actualizado.', 'exito')
    return redirect(url_for('admin.nivel_contenido', nivel_id=tema.nivel_id, abrir=tema.id))


@admin_bp.route('/temas/<int:tema_id>/eliminar', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def eliminar_tema(tema_id):
    tema = Tema.query.get_or_404(tema_id)
    return _eliminar_tema_impl(tema)


def _eliminar_tema_impl(tema: Tema):
    nivel_id = tema.nivel_id
    nivel = tema.nivel
    modulo_id = nivel.modulo_id if nivel else None
    numero = nivel.numero if nivel else None
    titulo = tema.titulo
    actividades_quitadas = set()
    for item in list(tema.items):
        if item.tipo == 'video':
            _eliminar_video_modulo(item.video_url)
        elif item.tipo == 'actividad' and item.actividad_id:
            actividades_quitadas.add(item.actividad_id)
    db.session.delete(tema)
    db.session.flush()
    _reordenar_temas_nivel(nivel_id)
    _sincronizar_actividades_nivel(nivel_id)
    if modulo_id is not None and numero is not None:
        for actividad_id in actividades_quitadas:
            _limpiar_actividad_legada_si_suelta(actividad_id, modulo_id, numero)
    db.session.commit()
    flash(f'Tema "{titulo}" eliminado.', 'exito')
    return redirect(url_for('admin.nivel_contenido', nivel_id=nivel_id))


@admin_bp.route('/temas/<int:tema_id>/mover', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def mover_tema(tema_id):
    tema = Tema.query.get_or_404(tema_id)
    direccion = (request.form.get('direccion') or '').strip()
    temas = _reordenar_temas_nivel(tema.nivel_id)
    idx = next((i for i, t in enumerate(temas) if t.id == tema.id), None)
    if idx is not None:
        if direccion == 'subir' and idx > 0:
            temas[idx].orden, temas[idx - 1].orden = temas[idx - 1].orden, temas[idx].orden
        elif direccion == 'bajar' and idx < len(temas) - 1:
            temas[idx].orden, temas[idx + 1].orden = temas[idx + 1].orden, temas[idx].orden
    db.session.commit()
    flash('Orden de temas actualizado.', 'exito')
    return redirect(url_for('admin.nivel_contenido', nivel_id=tema.nivel_id, abrir=tema.id))


@admin_bp.route('/temas/reordenar', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def reordenar_temas():
    payload = request.get_json(silent=True) or {}
    try:
        nivel_id = int(payload.get('nivel_id'))
    except (TypeError, ValueError):
        return jsonify(ok=False, error='Nivel inválido.'), 400
    nivel = Nivel.query.get(nivel_id)
    if not nivel:
        return jsonify(ok=False, error='Nivel no encontrado.'), 404
    if not _reordenar_por_ids(Tema, payload.get('orden'), campo_padre='nivel_id', padre_id=nivel_id):
        return jsonify(ok=False, error='No se pudo guardar el orden de los temas.'), 400
    db.session.commit()
    return jsonify(ok=True)


# --------------------------- Ítems de la secuencia ---------------------------
@admin_bp.route('/temas/<int:tema_id>/videos/agregar', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def agregar_video_tema(tema_id):
    tema = Tema.query.get_or_404(tema_id)
    titulo = (request.form.get('titulo') or '').strip()
    if not titulo:
        flash('El título del video es obligatorio.', 'error')
        return redirect(url_for('admin.nivel_contenido', nivel_id=tema.nivel_id, abrir=tema.id))
    video_valor, error = _video_desde_formulario(requerido=True)
    if error:
        flash(error, 'error')
        return redirect(url_for('admin.nivel_contenido', nivel_id=tema.nivel_id, abrir=tema.id))

    db.session.add(TemaItem(
        tema_id=tema.id,
        tipo='video',
        titulo=titulo[:160],
        video_url=video_valor,
        orden=_siguiente_orden_item(tema.id),
    ))
    db.session.commit()
    flash(f'Video "{titulo[:160]}" agregado al tema "{tema.titulo}".', 'exito')
    return redirect(url_for('admin.nivel_contenido', nivel_id=tema.nivel_id, abrir=tema.id))


@admin_bp.route('/temas/items/<int:item_id>/editar-video', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def editar_video_item(item_id):
    item = TemaItem.query.get_or_404(item_id)
    if item.tipo != 'video':
        flash('El elemento seleccionado no es un video.', 'error')
        return redirect(url_for('admin.nivel_contenido', nivel_id=item.tema.nivel_id, abrir=item.tema_id))
    tema = item.tema
    titulo = (request.form.get('titulo') or '').strip()
    if not titulo:
        flash('El título del video es obligatorio.', 'error')
        return redirect(url_for('admin.nivel_contenido', nivel_id=tema.nivel_id, abrir=tema.id))
    error = _actualizar_video_item(item)
    if error:
        flash(error, 'error')
    else:
        item.titulo = titulo[:160]
        db.session.commit()
        flash('Video actualizado.', 'exito')
    return redirect(url_for('admin.nivel_contenido', nivel_id=tema.nivel_id, abrir=tema.id))


@admin_bp.route('/temas/<int:tema_id>/actividades/agregar', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def agregar_actividad_tema(tema_id):
    tema = Tema.query.get_or_404(tema_id)
    nivel = tema.nivel
    ids = request.form.getlist('actividad_ids', type=int)
    if not ids:
        flash('Selecciona al menos una actividad del banco.', 'error')
        return redirect(url_for('admin.nivel_contenido', nivel_id=nivel.id, abrir=tema.id))

    ya_en_modulo = {
        item.actividad_id
        for item in TemaItem.query.join(Tema, TemaItem.tema_id == Tema.id)
        .join(Nivel, Tema.nivel_id == Nivel.id)
        .filter(
            TemaItem.tipo == 'actividad',
            TemaItem.actividad_id.isnot(None),
            Nivel.modulo_id == nivel.modulo_id,
        )
        .all()
    }
    agregadas = 0
    omitidas = 0
    for aid in ids:
        if aid in ya_en_modulo:
            omitidas += 1
            continue
        act = Actividad.query.filter_by(id=aid, modulo_id=nivel.modulo_id).first()
        if not act:
            omitidas += 1
            continue
        db.session.add(TemaItem(
            tema_id=tema.id,
            tipo='actividad',
            titulo=act.titulo,
            actividad_id=act.id,
            orden=_siguiente_orden_item(tema.id),
        ))
        ya_en_modulo.add(aid)
        agregadas += 1
        db.session.flush()

    _sincronizar_actividades_nivel(nivel.id)
    db.session.commit()
    if agregadas:
        flash(f'{agregadas} actividad(es) agregada(s) a la secuencia del tema.', 'exito')
    if omitidas:
        flash(f'{omitidas} actividad(es) no se agregaron porque ya estaban en este nivel o no son válidas.', 'info')
    return redirect(url_for('admin.nivel_contenido', nivel_id=nivel.id, abrir=tema.id))


@admin_bp.route('/temas/items/<int:item_id>/eliminar', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def eliminar_item_tema(item_id):
    item = TemaItem.query.get_or_404(item_id)
    tema = item.tema
    nivel = tema.nivel
    tema_id = tema.id
    nivel_id = tema.nivel_id
    modulo_id = nivel.modulo_id if nivel else None
    numero = nivel.numero if nivel else None
    actividad_quitada = item.actividad_id if item.tipo == 'actividad' else None
    if item.tipo == 'video':
        _eliminar_video_modulo(item.video_url)
    db.session.delete(item)
    db.session.flush()
    _reordenar_items_tema(tema_id)
    _sincronizar_actividades_nivel(nivel_id)
    if actividad_quitada and modulo_id is not None and numero is not None:
        _limpiar_actividad_legada_si_suelta(actividad_quitada, modulo_id, numero)
    db.session.commit()
    flash('Elemento eliminado del tema.', 'exito')
    return redirect(url_for('admin.nivel_contenido', nivel_id=nivel_id, abrir=tema_id))


@admin_bp.route('/temas/items/<int:item_id>/mover', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def mover_item_tema(item_id):
    item = TemaItem.query.get_or_404(item_id)
    direccion = (request.form.get('direccion') or '').strip()
    tema_id = item.tema_id
    nivel_id = item.tema.nivel_id
    items = _reordenar_items_tema(tema_id)
    idx = next((i for i, it in enumerate(items) if it.id == item.id), None)
    if idx is not None:
        if direccion == 'subir' and idx > 0:
            items[idx].orden, items[idx - 1].orden = items[idx - 1].orden, items[idx].orden
        elif direccion == 'bajar' and idx < len(items) - 1:
            items[idx].orden, items[idx + 1].orden = items[idx + 1].orden, items[idx].orden
    _sincronizar_actividades_nivel(nivel_id)
    db.session.commit()
    flash('Orden de la secuencia actualizado.', 'exito')
    return redirect(url_for('admin.nivel_contenido', nivel_id=nivel_id, abrir=tema_id))


@admin_bp.route('/temas/items/reordenar', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def reordenar_items_tema():
    payload = request.get_json(silent=True) or {}
    try:
        tema_id = int(payload.get('tema_id'))
    except (TypeError, ValueError):
        return jsonify(ok=False, error='Tema inválido.'), 400
    tema = Tema.query.get(tema_id)
    if not tema:
        return jsonify(ok=False, error='Tema no encontrado.'), 404
    if not _reordenar_por_ids(TemaItem, payload.get('orden'), campo_padre='tema_id', padre_id=tema_id):
        return jsonify(ok=False, error='No se pudo guardar el orden de la secuencia.'), 400
    _sincronizar_actividades_nivel(tema.nivel_id)
    db.session.commit()
    return jsonify(ok=True)


# --------------------------- Actividad final ---------------------------
@admin_bp.route('/niveles/<int:nivel_id>/actividad-final', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def asignar_actividad_final(nivel_id):
    nivel = Nivel.query.get_or_404(nivel_id)
    actividad_id = request.form.get('actividad_id', type=int)
    if actividad_id:
        actividad = Actividad.query.filter_by(id=actividad_id, modulo_id=nivel.modulo_id).first()
        if not actividad:
            flash('La actividad seleccionada no pertenece al módulo del nivel.', 'error')
            return redirect(url_for('admin.nivel_contenido', nivel_id=nivel.id))
        nivel.actividad_final_id = actividad.id
        db.session.commit()
        flash(f'Actividad Final asignada: "{actividad.titulo}".', 'exito')
    else:
        nivel.actividad_final_id = None
        db.session.commit()
        flash('Actividad Final eliminada.', 'exito')
    return redirect(url_for('admin.nivel_contenido', nivel_id=nivel.id))


@admin_bp.route('/niveles/<int:nivel_id>/puntaje', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def guardar_puntaje_aprobacion(nivel_id):
    nivel = Nivel.query.get_or_404(nivel_id)
    try:
        puntaje = int(request.form.get('puntaje_minimo_aprobacion', '80'))
    except (TypeError, ValueError):
        flash('El puntaje mínimo debe ser un número entero entre 0 y 100.', 'error')
        return redirect(url_for('admin.nivel_contenido', nivel_id=nivel.id))
    if puntaje < 0 or puntaje > 100:
        flash('El puntaje mínimo debe estar entre 0 y 100.', 'error')
        return redirect(url_for('admin.nivel_contenido', nivel_id=nivel.id))
    nivel.puntaje_minimo_aprobacion = puntaje
    db.session.commit()
    flash(f'Puntaje mínimo de aprobación guardado: {puntaje}%.', 'exito')
    return redirect(url_for('admin.nivel_contenido', nivel_id=nivel.id))
