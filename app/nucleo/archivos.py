"""Archivos de una solicitud: los que entrega el administrador y el PDF que adjunta el cliente.

En disco llevan un nombre al azar; el nombre original solo se usa al descargar.
"""
import os
import uuid

from flask import abort, current_app, send_file

from nucleo.db import conectar
from nucleo.estados import ahora

MAXIMO_MB = 25  # entrega del administrador, sumando todos los archivos
MAXIMO_PDF_MB = 10  # adjunto del cliente


def _ruta(guardado):
    return os.path.join(current_app.config['CARPETA_ARCHIVOS'], guardado)


def _borrar_del_disco(guardado):
    try:
        os.remove(_ruta(guardado))
    except FileNotFoundError:
        pass


def es_pdf(archivo):
    """Mira el nombre y también el contenido, para no aceptar otro archivo renombrado."""
    inicio = archivo.stream.read(1024)
    archivo.stream.seek(0)
    return archivo.filename.lower().endswith('.pdf') and b'%PDF-' in inicio


def listar(solicitud_id, origen):
    return conectar().execute(
        'SELECT * FROM archivos WHERE solicitud_id = %s AND origen = %s ORDER BY id', (solicitud_id, origen)).fetchall()


def guardar_en_disco(subidos):
    """Escribe los archivos y devuelve [(nombre, guardado, tamaño)] para registrarlos."""
    listos = []
    try:
        for archivo in subidos:
            nombre = archivo.filename.replace('\\', '/').rsplit('/', 1)[-1][-200:]
            guardado = uuid.uuid4().hex
            listos.append((nombre, guardado, 0))
            archivo.save(_ruta(guardado))
            listos[-1] = (nombre, guardado, os.path.getsize(_ruta(guardado)))
    except Exception:
        descartar(listos)
        raise
    return listos


def descartar(listos):
    for _, guardado, _ in listos:
        _borrar_del_disco(guardado)


def registrar(db, solicitud_id, listos, origen):
    db.cursor().executemany(
        'INSERT INTO archivos (solicitud_id, nombre, guardado, tamano, creado_en, origen) '
        'VALUES (%s, %s, %s, %s, %s, %s)',
        [(solicitud_id, *listo, ahora(), origen) for listo in listos])


def _buscar(solicitud_id, archivo_id):
    fila = conectar().execute('SELECT * FROM archivos WHERE id = %s AND solicitud_id = %s',
                              (archivo_id, solicitud_id)).fetchone()
    if fila is None:
        abort(404)
    return fila


def descargar(solicitud_id, archivo_id):
    """Quien llama ya debe haber comprobado que la persona puede ver la solicitud."""
    fila = _buscar(solicitud_id, archivo_id)
    if not os.path.exists(_ruta(fila['guardado'])):
        abort(404)
    return send_file(_ruta(fila['guardado']), as_attachment=True, download_name=fila['nombre'], max_age=0)


def eliminar(solicitud_id, archivo_id):
    """Solo se eliminan entregas del administrador, nunca lo que adjuntó el cliente."""
    fila = _buscar(solicitud_id, archivo_id)
    if fila['origen'] != 'admin':
        abort(404)
    db = conectar()
    db.execute('DELETE FROM archivos WHERE id = %s', (archivo_id,))
    _borrar_del_disco(fila['guardado'])


def tamano(octetos):
    if octetos < 1024 * 1024:
        return f'{max(1, round(octetos / 1024))} KB'
    return f'{octetos / 1024 / 1024:.1f} MB'.replace('.', ',')


def init_app(app):
    os.makedirs(app.config['CARPETA_ARCHIVOS'], exist_ok=True)
    app.add_template_filter(tamano)
    app.jinja_env.globals.update(MAXIMO_MB=MAXIMO_MB, MAXIMO_PDF_MB=MAXIMO_PDF_MB)
