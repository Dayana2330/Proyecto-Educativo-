import re
from functools import wraps

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from sqlalchemy import or_

from app.extensions import db
from app.models import Actividad, Administrador, Estudiante, Modulo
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

def contrasena_segura(clave):
    if len(clave) < 8:
        return False
    tiene_letra = re.search(r'[A-Za-z]', clave)
    tiene_numero = re.search(r'\d', clave)
    tiene_especial = re.search(r'[^A-Za-z0-9]', clave)
    return bool(tiene_letra and tiene_numero and tiene_especial)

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
        nombre_completo = request.form.get('nombre_completo', '').strip()
        correo = request.form.get('correo', '').strip().lower()
        contrasena = request.form.get('contrasena', '').strip()
        confirmar_contrasena = request.form.get('confirmar_contrasena', '').strip()

        datos_form = {'nombre_completo': nombre_completo, 'correo': correo}

        if not nombre_completo or not correo or not contrasena or not confirmar_contrasena:
            flash('Todos los campos son obligatorios.', 'error')
        elif '@' not in correo or '.' not in correo:
            flash('Por favor ingresa un correo electrónico válido.', 'error')
        elif Administrador.query.filter_by(correo=correo).first():
            flash('Ya existe un administrador registrado con ese correo electrónico.', 'error')
        elif not contrasena_segura(contrasena):
            flash('La contraseña debe tener mínimo 8 caracteres, incluir letras, números y caracteres especiales.', 'error')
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

@admin_bp.route('/estudiantes', methods=['GET', 'POST'])
@login_admin_requerido
@permiso_requerido('estudiantes')
def gestionar_estudiantes():
    datos_form = {}

    if request.method == 'POST':
        nombre_completo = request.form.get('nombre_completo', '').strip()
        codigo_acceso = (request.form.get('codigo_acceso') or '').strip()
        nombre_acudiente = request.form.get('nombre_acudiente', '').strip()
        autorizacion_datos = 'autorizacion_datos' in request.form
        tema_contraste = request.form.get('tema_contraste', 'blanco_negro')
        tamano_letra = int(request.form.get('tamano_letra', 16))
        volumen_audio = int(request.form.get('volumen_audio', 50))
        velocidad_audio = float(request.form.get('velocidad_audio', 1.0))

        datos_form = {
            'nombre_completo': nombre_completo,
            'codigo_acceso': codigo_acceso,
            'nombre_acudiente': nombre_acudiente,
            'autorizacion_datos': autorizacion_datos
        }

        if not nombre_completo or not nombre_acudiente:
            flash('El nombre del estudiante y del acudiente son obligatorios.', 'error')
        elif not (codigo_acceso.isdigit() and len(codigo_acceso) == 4):
            flash('El codigo de acceso debe tener exactamente 4 números.', 'error')
        elif not autorizacion_datos:
            flash('Debes marcar la autorización de tratamiento de datos del menor (Ley 1581 de 2012).', 'error')
        elif Estudiante.query.filter(Estudiante.nombre_completo.ilike(nombre_completo)).first():
            flash('Ya existe un estudiante registrado con ese nombre completo.', 'error')
        elif Estudiante.query.filter_by(codigo_acceso=codigo_acceso).first():
            flash('Ya existe un estudiante con ese codigo de acceso.', 'error')
        else:
            nuevo_est = Estudiante(
                nombre_completo=nombre_completo,
                codigo_acceso=codigo_acceso,
                nombre_acudiente=nombre_acudiente,
                autorizacion_datos=True,
                tema_contraste=tema_contraste,
                tamano_letra=max(20, min(32, tamano_letra)),
                volumen_audio=max(0, min(100, volumen_audio)),
                velocidad_audio=max(0.5, min(2.0, velocidad_audio))
            )
            db.session.add(nuevo_est)
            db.session.commit()

            flash(f'Estudiante "{nombre_completo}" registrado correctamente. Codigo de acceso: {codigo_acceso}.', 'exito')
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

    nombre_completo = request.form.get('nombre_completo', '').strip()
    codigo_acceso = (request.form.get('codigo_acceso') or '').strip()
    nombre_acudiente = request.form.get('nombre_acudiente', '').strip()

    if not nombre_completo or not nombre_acudiente:
        flash('El nombre del estudiante y del acudiente no pueden quedar vacíos.', 'error')
        return redirect(url_for('admin.gestionar_estudiantes', ver=1, q=busqueda))
    if not (codigo_acceso.isdigit() and len(codigo_acceso) == 4):
        flash('El codigo de acceso debe tener exactamente 4 números.', 'error')
        return redirect(url_for('admin.gestionar_estudiantes', ver=1, q=busqueda))

    duplicado = Estudiante.query.filter(Estudiante.nombre_completo.ilike(nombre_completo)).first()
    if duplicado and duplicado.id != est.id:
        flash('Ya existe otro estudiante con ese nombre completo.', 'error')
        return redirect(url_for('admin.gestionar_estudiantes', ver=1, q=busqueda))

    codigo_existente = Estudiante.query.filter_by(codigo_acceso=codigo_acceso).first()
    if codigo_existente and codigo_existente.id != est.id:
        flash('Ya existe otro estudiante con ese codigo de acceso.', 'error')
        return redirect(url_for('admin.gestionar_estudiantes', ver=1, q=busqueda))

    est.nombre_completo = nombre_completo
    est.codigo_acceso = codigo_acceso
    est.nombre_acudiente = nombre_acudiente
    est.tema_contraste = request.form.get('tema_contraste', 'blanco_negro')
    est.tamano_letra = max(20, min(32, int(request.form.get('tamano_letra', 20))))
    est.volumen_audio = max(0, min(100, int(request.form.get('volumen_audio', 50))))
    est.velocidad_audio = max(0.5, min(2.0, float(request.form.get('velocidad_audio', 1.0))))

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


@admin_bp.route('/modulos', methods=['GET', 'POST'])
@login_admin_requerido
@permiso_requerido('modulos')
def gestionar_modulos():
    datos_form = {}

    if request.method == 'POST':
        nombre = (request.form.get('nombre') or '').strip()
        descripcion_audio = (request.form.get('descripcion_audio') or '').strip()
        datos_form = {'nombre': nombre, 'descripcion_audio': descripcion_audio}

        if not nombre or not descripcion_audio:
            flash('El nombre y la descripción de audio son obligatorios.', 'error')
        elif _nombre_duplicado(Modulo, 'nombre', nombre):
            flash('Ya existe un módulo con ese nombre.', 'error')
        else:
            db.session.add(Modulo(nombre=nombre, descripcion_audio=descripcion_audio, activo=True))
            db.session.commit()
            flash(f'Módulo "{nombre}" creado correctamente.', 'exito')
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
    flash(f'El módulo "{modulo.nombre}" ha sido {estado}.', 'exito')
    return redirect(url_for('admin.gestionar_modulos', ver=1, q=busqueda))


@admin_bp.route('/modulos/<int:modulo_id>/editar', methods=['POST'])
@login_admin_requerido
@permiso_requerido('modulos')
def editar_modulo(modulo_id):
    modulo = Modulo.query.get_or_404(modulo_id)
    busqueda = (request.form.get('q') or '').strip()
    nombre = (request.form.get('nombre') or '').strip()
    descripcion_audio = (request.form.get('descripcion_audio') or '').strip()

    if not nombre or not descripcion_audio:
        flash('El nombre y la descripción de audio son obligatorios.', 'error')
        return redirect(url_for('admin.gestionar_modulos', ver=1, q=busqueda))
    if _nombre_duplicado(Modulo, 'nombre', nombre, excluir_id=modulo.id):
        flash('Ya existe otro módulo con ese nombre.', 'error')
        return redirect(url_for('admin.gestionar_modulos', ver=1, q=busqueda))

    modulo.nombre = nombre
    modulo.descripcion_audio = descripcion_audio
    db.session.commit()
    flash(f'Módulo "{modulo.nombre}" actualizado.', 'exito')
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

        if not modulo:
            flash('Selecciona un módulo válido.', 'error')
        elif nivel < 1:
            flash('El nivel debe ser un número entre 1 y 10.', 'error')
        elif not titulo or not instruccion_audio:
            flash('El título y la instrucción de audio son obligatorios.', 'error')
        elif error_preguntas:
            flash(error_preguntas, 'error')
        else:
            db.session.add(Actividad(
                modulo_id=modulo.id,
                nivel=nivel,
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

    if not modulo:
        flash('Selecciona un módulo válido.', 'error')
    elif nivel < 1:
        flash('El nivel debe ser un número entre 1 y 10.', 'error')
    elif not titulo or not instruccion_audio:
        flash('El título y la instrucción de audio son obligatorios.', 'error')
    elif error_preguntas:
        flash(error_preguntas, 'error')
    else:
        actividad.modulo_id = modulo.id
        actividad.nivel = nivel
        actividad.titulo = titulo
        actividad.instruccion_audio = instruccion_audio
        actividad.preguntas = preguntas
        db.session.commit()
        flash(f'Actividad "{actividad.titulo}" actualizada.', 'exito')

    return redirect(url_for('admin.gestionar_actividades', ver=1, q=busqueda))
