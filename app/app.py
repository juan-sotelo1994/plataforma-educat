import os

import psycopg
from dotenv import load_dotenv
from flask import Flask, redirect, render_template, session, url_for

from blueprints.admin import admin_bp
from blueprints.auth import auth_bp
from blueprints.estudiante import estudiante_bp
from nucleo import archivos, db, estados, seguridad

CARPETA = os.path.dirname(os.path.abspath(__file__))


def crear_app(configuracion=None):
    # Variables secretas desde app/.env (no se sube a GitHub)
    load_dotenv(os.path.join(CARPETA, '.env'))
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get('SECRET_KEY'),
        ADMIN_CORREO=os.environ.get('ADMIN_CORREO', ''),
        ADMIN_CONTRASENA=os.environ.get('ADMIN_CONTRASENA', ''),
        DATABASE_URL=os.environ.get('DATABASE_URL'),
        ESQUEMA='public',
        CARPETA_ARCHIVOS=os.path.join(CARPETA, 'instance', 'archivos'),
        SESSION_COOKIE_SAMESITE='Lax',
        MAX_CONTENT_LENGTH=1024 * 1024,
    )
    app.config.update(configuracion or {})
    if not all(app.config[c] for c in ('SECRET_KEY', 'ADMIN_CORREO', 'ADMIN_CONTRASENA', 'DATABASE_URL')):
        raise RuntimeError('Faltan SECRET_KEY, ADMIN_CORREO, ADMIN_CONTRASENA o DATABASE_URL en app/.env (vea .env.example)')

    app.register_blueprint(auth_bp)
    app.register_blueprint(estudiante_bp)
    app.register_blueprint(admin_bp)
    seguridad.init_app(app)
    estados.init_app(app)
    db.init_app(app)
    archivos.init_app(app)

    @app.get('/')
    def inicio():
        if session.get('rol'):
            return redirect(seguridad.destino_por_rol(session['rol']))
        return redirect(url_for('auth.login'))

    @app.errorhandler(404)
    def no_encontrado(_):
        return render_template('error.html', mensaje='No encontramos esa página.'), 404

    @app.errorhandler(psycopg.DataError)  # texto que PostgreSQL no puede guardar
    @app.errorhandler(400)
    def solicitud_invalida(_):
        return render_template('error.html', mensaje='El formulario venció o no es válido. Vuelva a intentarlo.'), 400

    @app.errorhandler(413)
    def demasiado_grande(_):
        return render_template(
            'error.html', mensaje='Los archivos superan el tamaño máximo permitido. No se guardó nada.'), 413

    return app


if __name__ == '__main__':
    aplicacion = crear_app()
    # Al guardar un cambio en el código o en las pantallas, la plataforma lo toma sola
    aplicacion.config['TEMPLATES_AUTO_RELOAD'] = True
    aplicacion.run(debug=os.environ.get('FLASK_DEBUG') == '1', use_reloader=True,
                   host=os.environ.get('HOST', '127.0.0.1'), port=int(os.environ.get('PORT', 5713)))
