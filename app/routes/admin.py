import os
import re
import uuid
from functools import wraps
from pathlib import Path

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, session, url_for
from sqlalchemy import or_
from werkzeug.utils import secure_filename

from app.config import Config
from app.extensions import db
from app.models import Actividad, Administrador, Estudiante, Modulo, Nivel
from app.seguridad import normalizar_nombre, rol_requerido

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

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

    imagen, error_imagen = _guardar_imagen_modulo(archivo_imagen)
    if error_imagen:
        flash(error_imagen, 'error')
        return redirect(url_for('admin.gestionar_modulos', ver=1, q=busqueda))
    if imagen:
        _eliminar_imagen_modulo(modulo.imagen)
        modulo.imagen = imagen

    modulo.nombre = nombre
    modulo.descripcion_audio = descripcion_audio
    db.session.commit()
    flash(f'M?dulo "{modulo.nombre}" actualizado.', 'exito')
    return redirect(url_for('admin.gestionar_modulos', ver=1, q=busqueda))


def _cargar_preguntas(raw):
    import json

    if not raw:
        return None, 'Debes ingresar al menos una pregunta en formato JSON.'
    try:
        preguntas = json.loads(raw)
    except Exception:
        return None, 'El formato de preguntas no es JSON válido.'
    if not isinstance(preguntas, list) or not preguntas:
        return None, 'Las preguntas deben ser una lista JSON con al menos una pregunta.'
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
    1: {'nombre': 'Basico', 'color': '#2f8e36', 'descripcion': 'Nivel inicial: conceptos base y primeros ejercicios.'},
    2: {'nombre': 'Intermedio', 'color': '#e46b11', 'descripcion': 'Nivel medio: refuerzo y mayor dificultad.'},
    3: {'nombre': 'Avanzado', 'color': '#5d34a8', 'descripcion': 'Nivel final: retos y aplicacion de lo aprendido.'},
}

def _asegurar_niveles_modulo(modulo_id: int):
    existentes = {n.numero for n in Nivel.query.filter_by(modulo_id=modulo_id).all()}
    for numero, info in NIVELES_BASE.items():
        if numero not in existentes:
            db.session.add(Nivel(modulo_id=modulo_id, numero=numero, nombre=info['nombre']))
    if len(existentes) < 3:
        db.session.commit()


def _contexto_niveles(modulo_id=None, busqueda=''):
    consulta_modulos = Modulo.query
    if busqueda:
        consulta_modulos = consulta_modulos.filter(Modulo.nombre.ilike(f'%{busqueda}%'))
    modulos = consulta_modulos.order_by(Modulo.nombre.asc()).all()
    modulo_seleccionado = Modulo.query.get(modulo_id) if modulo_id else (modulos[0] if modulos else None)

    resumen = []
    disponibles = []
    if modulo_seleccionado:
        _asegurar_niveles_modulo(modulo_seleccionado.id)
        niveles_db = Nivel.query.filter_by(modulo_id=modulo_seleccionado.id).order_by(Nivel.numero.asc()).all()
        actividades = (
            Actividad.query.filter_by(modulo_id=modulo_seleccionado.id)
            .order_by(Actividad.nivel.asc(), Actividad.orden.asc(), Actividad.id.asc())
            .all()
        )
        disponibles = [a for a in actividades if a.nivel is None]
        numeros = [n.numero for n in niveles_db]
        # incluir niveles que existan en actividades pero no en tabla (compatibilidad)
        for a in actividades:
            if a.nivel is not None and int(a.nivel) not in numeros:
                numeros.append(int(a.nivel))
        for numero in sorted(set(numeros)):
            nivel_db = next((n for n in niveles_db if n.numero == numero), None)
            base = NIVELES_BASE.get(numero, {})
            acts = [a for a in actividades if a.nivel is not None and int(a.nivel) == numero]
            acts.sort(key=lambda x: ((x.orden or 0), x.id))
            resumen.append({
                'id': nivel_db.id if nivel_db else None,
                'numero': numero,
                'nombre': (nivel_db.nombre if nivel_db else base.get('nombre') or f'Nivel {numero}'),
                'color': base.get('color', '#1D569E'),
                'descripcion': base.get('descripcion', 'Nivel personalizado para este m?dulo.'),
                'video_leccion': (nivel_db.video_leccion if nivel_db else None),
                'total': len(acts),
                'activas': sum(1 for a in acts if a.activo),
                'inactivas': sum(1 for a in acts if not a.activo),
                'actividades': acts,
            })

    return modulos, modulo_seleccionado, resumen, disponibles


@admin_bp.route('/niveles')
@login_admin_requerido
@permiso_requerido('actividades')
def gestionar_niveles():
    busqueda = (request.args.get('q') or '').strip()
    modulo_id = request.args.get('modulo_id', type=int)
    modulos, modulo_seleccionado, resumen, disponibles = _contexto_niveles(modulo_id, busqueda)
    return render_template(
        'admin/niveles.html',
        modulos=modulos,
        modulo_seleccionado=modulo_seleccionado,
        resumen=resumen,
        disponibles=disponibles,
        busqueda=busqueda,
    )


def _resolver_video_form(prefix=''):
    fuente = (request.form.get(f'{prefix}video_fuente') or 'url').strip().lower()
    url = (request.form.get(f'{prefix}video_leccion') or '').strip()
    archivo = request.files.get(f'{prefix}video_archivo')
    quitar = request.form.get(f'{prefix}quitar_video') == '1'
    if fuente == 'archivo':
        if archivo and archivo.filename:
            nombre, error = _guardar_video_modulo(archivo)
            return nombre, error, True
        if quitar:
            return None, None, True
        return None, None, False  # conservar
    return (url or None), None, True


@admin_bp.route('/niveles/crear', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def crear_nivel():
    modulo_id = request.form.get('modulo_id', type=int)
    numero = _entero_en_rango(request.form.get('numero'), 1, 10, 0)
    nombre = (request.form.get('nombre') or '').strip()
    busqueda = (request.form.get('q') or '').strip()
    modulo = Modulo.query.get(modulo_id) if modulo_id else None

    if not modulo:
        flash('Selecciona un m?dulo v?lido.', 'error')
        return redirect(url_for('admin.gestionar_niveles', q=busqueda))
    if numero < 1:
        flash('El n?mero de nivel debe estar entre 1 y 10.', 'error')
        return redirect(url_for('admin.gestionar_niveles', modulo_id=modulo.id, q=busqueda))
    if not nombre:
        nombre = NIVELES_BASE.get(numero, {}).get('nombre') or f'Nivel {numero}'

    video_valor, error_video, reemplazo_video = _resolver_video_form()
    if error_video:
        flash(error_video, 'error')
        return redirect(url_for('admin.gestionar_niveles', modulo_id=modulo.id, q=busqueda))

    existente = Nivel.query.filter_by(modulo_id=modulo.id, numero=numero).first()
    if existente:
        existente.nombre = nombre
        if reemplazo_video:
            _eliminar_video_modulo(existente.video_leccion)
            existente.video_leccion = video_valor
        db.session.commit()
        flash(f'El nivel {numero} de "{modulo.nombre}" fue actualizado.', 'exito')
    else:
        db.session.add(Nivel(modulo_id=modulo.id, numero=numero, nombre=nombre, video_leccion=(video_valor if reemplazo_video else None)))
        db.session.commit()
        flash(f'Nivel {numero} "{nombre}" creado en "{modulo.nombre}".', 'exito')
    return redirect(url_for('admin.gestionar_niveles', modulo_id=modulo.id, q=busqueda))


@admin_bp.route('/niveles/<int:nivel_id>/editar', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def editar_nivel(nivel_id):
    nivel = Nivel.query.get_or_404(nivel_id)
    modulo_id = request.form.get('modulo_id', type=int) or nivel.modulo_id
    busqueda = (request.form.get('q') or '').strip()
    nombre = (request.form.get('nombre') or '').strip()

    if not nombre:
        nombre = NIVELES_BASE.get(nivel.numero, {}).get('nombre') or f'Nivel {nivel.numero}'

    video_valor, error_video, reemplazo_video = _resolver_video_form()
    if error_video:
        flash(error_video, 'error')
        return redirect(url_for('admin.gestionar_niveles', modulo_id=modulo_id, q=busqueda))

    nivel.nombre = nombre
    if reemplazo_video:
        _eliminar_video_modulo(nivel.video_leccion)
        nivel.video_leccion = video_valor
    db.session.commit()
    flash(f'Nivel {nivel.numero} actualizado.', 'exito')
    return redirect(url_for('admin.gestionar_niveles', modulo_id=modulo_id, q=busqueda))


@admin_bp.route('/niveles/asignar', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def asignar_actividades_nivel():
    modulo_id = request.form.get('modulo_id', type=int)
    nivel_numero = _entero_en_rango(request.form.get('nivel_numero'), 1, 10, 0)
    actividad_ids = request.form.getlist('actividad_ids', type=int)
    busqueda = (request.form.get('q') or '').strip()
    modulo = Modulo.query.get(modulo_id) if modulo_id else None

    if not modulo or nivel_numero < 1:
        flash('Selecciona un módulo y un nivel válidos.', 'error')
        return redirect(url_for('admin.gestionar_niveles', modulo_id=modulo_id, q=busqueda))
    if not actividad_ids:
        flash('Selecciona al menos una actividad disponible para asignar.', 'error')
        return redirect(url_for('admin.gestionar_niveles', modulo_id=modulo.id, q=busqueda))

    _asegurar_niveles_modulo(modulo.id)
    max_orden = db.session.query(db.func.max(Actividad.orden)).filter_by(modulo_id=modulo.id, nivel=nivel_numero).scalar() or 0
    asignadas = 0
    for aid in actividad_ids:
        act = Actividad.query.filter_by(id=aid, modulo_id=modulo.id).first()
        if act:
            max_orden += 1
            act.nivel = nivel_numero
            act.orden = max_orden
            asignadas += 1
    db.session.commit()
    flash(f'{asignadas} actividad(es) asignada(s) al nivel {nivel_numero}.', 'exito')
    return redirect(url_for('admin.gestionar_niveles', modulo_id=modulo.id, q=busqueda))


@admin_bp.route('/niveles/quitar', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def quitar_actividad_nivel():
    actividad_id = request.form.get('actividad_id', type=int)
    modulo_id = request.form.get('modulo_id', type=int)
    busqueda = (request.form.get('q') or '').strip()
    act = Actividad.query.get(actividad_id) if actividad_id else None
    if not act:
        flash('Actividad no encontrada.', 'error')
        return redirect(url_for('admin.gestionar_niveles', modulo_id=modulo_id, q=busqueda))
    act.nivel = None
    act.orden = 0
    db.session.commit()
    flash(f'La actividad "{act.titulo}" se quit? del nivel y qued? disponible.', 'exito')
    return redirect(url_for('admin.gestionar_niveles', modulo_id=modulo_id or act.modulo_id, q=busqueda))


@admin_bp.route('/niveles/mover', methods=['POST'])
@login_admin_requerido
@permiso_requerido('actividades')
def mover_actividad_nivel():
    actividad_id = request.form.get('actividad_id', type=int)
    direccion = (request.form.get('direccion') or '').strip()
    modulo_id = request.form.get('modulo_id', type=int)
    busqueda = (request.form.get('q') or '').strip()
    act = Actividad.query.get(actividad_id) if actividad_id else None
    if not act or act.nivel is None:
        flash('No se pudo mover la actividad.', 'error')
        return redirect(url_for('admin.gestionar_niveles', modulo_id=modulo_id, q=busqueda))

    actividades = (
        Actividad.query.filter_by(modulo_id=act.modulo_id, nivel=act.nivel)
        .order_by(Actividad.orden.asc(), Actividad.id.asc())
        .all()
    )
    # normalizar orden
    for idx, a in enumerate(actividades, start=1):
        a.orden = idx
    ids = [a.id for a in actividades]
    if act.id in ids:
        i = ids.index(act.id)
        if direccion == 'subir' and i > 0:
            actividades[i].orden, actividades[i - 1].orden = actividades[i - 1].orden, actividades[i].orden
        elif direccion == 'bajar' and i < len(actividades) - 1:
            actividades[i].orden, actividades[i + 1].orden = actividades[i + 1].orden, actividades[i].orden
    db.session.commit()
    return redirect(url_for('admin.gestionar_niveles', modulo_id=modulo_id or act.modulo_id, q=busqueda))
