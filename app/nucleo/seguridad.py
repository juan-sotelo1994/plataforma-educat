import hmac
import secrets
from functools import wraps

from flask import abort, flash, redirect, request, session, url_for

from nucleo.archivos import MAXIMO_MB, MAXIMO_PDF_MB
from nucleo.db import conectar

INICIO_POR_ROL = {'admin': 'admin.inicio', 'estudiante': 'estudiante.inicio'}


def destino_por_rol(rol):
    return url_for(INICIO_POR_ROL.get(rol, 'auth.login'))


def _cuenta_vigente():
    """La cuenta del cliente todavía existe y no está bloqueada (se revisa en cada página)."""
    fila = conectar().execute('SELECT estado FROM estudiantes WHERE id = %s', (session['estudiante_id'],)).fetchone()
    return fila is not None and fila['estado'] != 'bloqueado'


def requiere_rol(rol_permitido):
    """Sin sesión manda al login; con otro rol, a su propio inicio."""
    def decorador(vista):
        @wraps(vista)
        def envuelta(*args, **kwargs):
            rol = session.get('rol')
            if rol is None:
                flash('Inicie sesión para continuar.', 'error')
                return redirect(url_for('auth.login'))
            if rol != rol_permitido:
                flash('No tiene acceso a esa sección.', 'error')
                return redirect(destino_por_rol(rol))
            if rol == 'estudiante' and not _cuenta_vigente():
                session.clear()
                flash('Su cuenta no está habilitada. Comuníquese con el administrador.', 'error')
                return redirect(url_for('auth.login'))
            return vista(*args, **kwargs)
        return envuelta
    return decorador


def _token_csrf():
    return session.setdefault('csrf', secrets.token_hex(16))


def _verificar_csrf():
    """Todo formulario POST debe traer el token de la sesión (evita envíos desde otros sitios)."""
    if request.method == 'POST':
        # Solo estos dos formularios reciben archivos; los demás siguen limitados a 1 MB
        if request.endpoint == 'admin.detalle' and session.get('rol') == 'admin':
            request.max_content_length = (MAXIMO_MB + 1) * 1024 * 1024
        elif request.endpoint == 'estudiante.nueva' and session.get('rol') == 'estudiante':
            request.max_content_length = (MAXIMO_PDF_MB + 1) * 1024 * 1024
        esperado = session.get('csrf', '')
        recibido = request.form.get('csrf', '')
        if not esperado or not hmac.compare_digest(esperado.encode(), recibido.encode()):
            abort(400)


def init_app(app):
    app.before_request(_verificar_csrf)
    app.jinja_env.globals['csrf_token'] = _token_csrf
