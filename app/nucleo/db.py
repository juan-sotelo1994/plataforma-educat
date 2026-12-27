"""Base de datos PostgreSQL (DATABASE_URL en app/.env). Las tablas se crean solas al arrancar."""
import os
from datetime import timedelta

import psycopg
from flask import current_app, g
from psycopg.rows import dict_row

from nucleo.estados import ahora

TABLAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'esquema.sql')


def conectar():
    """Conexión de la petición actual; se cierra al terminar.

    Cada sentencia se guarda sola. Para que varias se guarden juntas: with db.transaction().
    """
    if 'db' not in g:
        g.db = psycopg.connect(
            current_app.config['DATABASE_URL'], autocommit=True, row_factory=dict_row, connect_timeout=5,
            options=f"-c search_path={current_app.config['ESQUEMA']}")
    return g.db


def _cerrar(_=None):
    conexion = g.pop('db', None)
    if conexion is not None:
        conexion.close()


def obtener_historial(solicitud_id):
    return conectar().execute(
        'SELECT * FROM historial WHERE solicitud_id = %s ORDER BY id DESC', (solicitud_id,)).fetchall()


def contar_plazos(estudiante_id=None):
    """Solicitudes sin terminar que ya vencieron o vencen en 48 horas; de todos o de un solo cliente."""
    hoy = ahora()
    return conectar().execute(
        'SELECT COUNT(*) FILTER (WHERE fecha_limite < %s) AS vencidas, '
        'COUNT(*) FILTER (WHERE fecha_limite BETWEEN %s AND %s) AS pronto '
        "FROM solicitudes WHERE estado NOT IN ('terminado', 'rechazado') "
        'AND (%s::bigint IS NULL OR estudiante_id = %s)',
        (hoy, hoy, hoy + timedelta(hours=48), estudiante_id, estudiante_id)).fetchone()


def init_app(app):
    app.teardown_appcontext(_cerrar)
    with app.app_context(), open(TABLAS, encoding='utf-8') as archivo:
        conectar().execute(archivo.read())
