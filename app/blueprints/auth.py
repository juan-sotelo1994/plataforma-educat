import hmac

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from psycopg.errors import UniqueViolation
from werkzeug.security import check_password_hash, generate_password_hash

from nucleo.db import conectar
from nucleo.estados import ahora
from nucleo.seguridad import destino_por_rol

auth_bp = Blueprint('auth', __name__, url_prefix='/acceso')

# La cuenta de administrador vive en app/.env; los estudiantes, en la tabla "estudiantes".


def _es_correo_admin(correo):
    return correo == current_app.config['ADMIN_CORREO'].strip().lower()


def _entrar(rol, nombre, estudiante_id=None):
    session.clear()
    session.update(rol=rol, nombre=nombre, estudiante_id=estudiante_id)
    return redirect(destino_por_rol(rol))


@auth_bp.route('/ingresar', methods=['GET', 'POST'])
def login():
    correo = request.form.get('correo', '').strip().lower()
    if request.method == 'POST':
        contrasena = request.form.get('contrasena', '')
        if _es_correo_admin(correo):
            if hmac.compare_digest(contrasena.encode(), current_app.config['ADMIN_CONTRASENA'].encode()):
                return _entrar('admin', 'Administrador')
        else:
            fila = conectar().execute('SELECT * FROM estudiantes WHERE correo = %s', (correo,)).fetchone()
            if fila and check_password_hash(fila['contrasena_hash'], contrasena):
                if fila['estado'] != 'bloqueado':
                    return _entrar('estudiante', fila['nombre'], fila['id'])
                flash('Su cuenta no está habilitada. Comuníquese con el administrador.', 'error')
                return render_template('auth/login.html', correo=correo)
        flash('Correo o contraseña incorrectos.', 'error')
    return render_template('auth/login.html', correo=correo)


@auth_bp.route('/registro', methods=['GET', 'POST'])
def registro():
    nombre = request.form.get('nombre', '').strip()
    correo = request.form.get('correo', '').strip().lower()
    if request.method == 'POST':
        contrasena = request.form.get('contrasena', '')
        if not nombre or len(nombre) > 100:
            flash('Escriba su nombre (máximo 100 caracteres).', 'error')
        elif '@' not in correo or len(correo) > 200:
            flash('Escriba un correo válido.', 'error')
        elif len(contrasena) < 8:
            flash('La contraseña debe tener al menos 8 caracteres.', 'error')
        elif _es_correo_admin(correo):
            flash('Ya existe una cuenta con ese correo.', 'error')
        else:
            db = conectar()
            try:
                fila = db.execute(
                    'INSERT INTO estudiantes (nombre, correo, contrasena_hash, creado_en) '
                    'VALUES (%s, %s, %s, %s) RETURNING id',
                    (nombre, correo, generate_password_hash(contrasena), ahora())).fetchone()
                return _entrar('estudiante', nombre, fila['id'])
            except UniqueViolation:
                flash('Ya existe una cuenta con ese correo.', 'error')
    return render_template('auth/registro.html', nombre=nombre, correo=correo)


@auth_bp.post('/salir')
def salir():
    session.clear()
    return redirect(url_for('auth.login'))
