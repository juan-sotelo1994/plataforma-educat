from datetime import datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from nucleo import archivos
from nucleo.db import conectar, contar_plazos, obtener_historial
from nucleo.estados import ESTADOS, ESTADOS_CLIENTE, MESES, ahora
from nucleo.seguridad import requiere_rol

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')

CONSULTA = ('SELECT s.*, e.nombre AS estudiante, e.correo FROM solicitudes s '
            'JOIN estudiantes e ON e.id = s.estudiante_id ')


PENDIENTES_PRIMERO = "ORDER BY s.estado IN ('terminado', 'rechazado'), s.fecha_limite"


def _contar(tabla):
    """Cuántas filas hay en cada estado. tabla es un nombre fijo del código, nunca algo del usuario."""
    return {fila['estado']: fila['total'] for fila in conectar().execute(
        f'SELECT estado, COUNT(*) AS total FROM {tabla} GROUP BY estado')}


@admin_bp.context_processor
def _datos_del_menu():
    return {'conteos': _contar('solicitudes'), 'conteos_clientes': _contar('estudiantes')}


def _por_mes(cuantos=6):
    """Solicitudes recibidas en los últimos meses: [{'mes', 'valor', 'alto'}] para el gráfico de barras."""
    hoy = ahora()
    meses = [divmod(hoy.year * 12 + hoy.month - 1 - atras, 12) for atras in reversed(range(cuantos))]
    totales = {(int(f['anio']), int(f['mes']) - 1): f['total'] for f in conectar().execute(
        'SELECT EXTRACT(YEAR FROM creado_en) AS anio, EXTRACT(MONTH FROM creado_en) AS mes, COUNT(*) AS total '
        'FROM solicitudes WHERE creado_en >= %s GROUP BY 1, 2', (datetime(meses[0][0], meses[0][1] + 1, 1),))}
    maximo = max(totales.values(), default=1)
    return [{'mes': MESES[mes], 'valor': totales.get((anio, mes), 0),
             'alto': totales.get((anio, mes), 0) * 100 / maximo} for anio, mes in meses]


@admin_bp.get('/')
@requiere_rol('admin')
def inicio():
    db = conectar()
    proximas = db.execute(
        CONSULTA + "WHERE s.estado NOT IN ('terminado', 'rechazado') ORDER BY s.fecha_limite LIMIT 6").fetchall()
    nuevos = db.execute(
        "SELECT * FROM estudiantes WHERE estado = 'pendiente' ORDER BY id DESC LIMIT 6").fetchall()
    return render_template('admin/inicio.html', plazos=contar_plazos(), proximas=proximas, nuevos=nuevos,
                           barras=_por_mes(), hoy=ahora())


@admin_bp.get('/solicitudes')
@requiere_rol('admin')
def solicitudes():
    estado = request.args.get('estado')
    if estado not in ESTADOS:
        estado = None
    # Primero lo pendiente, y dentro de eso lo que se entrega antes
    lista = conectar().execute(
        CONSULTA + 'WHERE %s::text IS NULL OR s.estado = %s ' + PENDIENTES_PRIMERO, (estado, estado)).fetchall()
    return render_template('admin/solicitudes.html', solicitudes=lista, filtro=estado)


@admin_bp.get('/clientes')
@requiere_rol('admin')
def clientes():
    estado = request.args.get('estado')
    if estado not in ESTADOS_CLIENTE:
        estado = None
    lista = conectar().execute(
        'SELECT e.*, (SELECT COUNT(*) FROM solicitudes s WHERE s.estudiante_id = e.id) AS solicitudes '
        'FROM estudiantes e WHERE %s::text IS NULL OR e.estado = %s '
        "ORDER BY e.estado = 'pendiente' DESC, e.id DESC", (estado, estado)).fetchall()
    return render_template('admin/clientes.html', clientes=lista, filtro=estado)


@admin_bp.post('/clientes/<int:cliente_id>/estado')
@requiere_rol('admin')
def estado_cliente(cliente_id):
    estado = request.form.get('estado')
    if estado not in ('aprobado', 'bloqueado'):
        abort(400)
    fila = conectar().execute('UPDATE estudiantes SET estado = %s WHERE id = %s RETURNING nombre',
                              (estado, cliente_id)).fetchone()
    if fila is None:
        abort(404)
    flash(f"{fila['nombre']}: cuenta {'habilitada' if estado == 'aprobado' else 'no habilitada'}.", 'ok')
    return redirect(url_for('admin.clientes'))


@admin_bp.route('/solicitud/<int:solicitud_id>', methods=['GET', 'POST'])
@requiere_rol('admin')
def detalle(solicitud_id):
    db = conectar()
    solicitud = db.execute(CONSULTA + 'WHERE s.id = %s', (solicitud_id,)).fetchone()
    if solicitud is None:
        abort(404)
    if request.method == 'POST':
        estado = request.form.get('estado')
        mensaje = request.form.get('mensaje', '').strip()
        subidos = [a for a in request.files.getlist('archivos') if a.filename]
        if estado not in ESTADOS:
            abort(400)
        if len(mensaje) > 2000:
            flash('El mensaje es demasiado largo (máximo 2000 caracteres).', 'error')
        elif estado == solicitud['estado'] and not mensaje and not subidos:
            flash('Elija otro estado, escriba un mensaje o adjunte un archivo.', 'error')
        else:
            listos = archivos.guardar_en_disco(subidos)
            try:
                with db.transaction():
                    db.execute('UPDATE solicitudes SET estado = %s WHERE id = %s', (estado, solicitud_id))
                    db.execute('INSERT INTO historial (solicitud_id, estado, mensaje, creado_en) VALUES (%s, %s, %s, %s)',
                               (solicitud_id, estado, mensaje, ahora()))
                    archivos.registrar(db, solicitud_id, listos, 'admin')
            except Exception:
                archivos.descartar(listos)
                raise
            flash('Cambios guardados. El cliente ya los puede ver.', 'ok')
        return redirect(url_for('admin.detalle', solicitud_id=solicitud_id))
    return render_template('admin/detalle.html', s=solicitud, historial=obtener_historial(solicitud_id),
                           archivos=archivos.listar(solicitud_id, 'admin'),
                           adjuntos=archivos.listar(solicitud_id, 'cliente'))


@admin_bp.get('/solicitud/<int:solicitud_id>/archivo/<int:archivo_id>')
@requiere_rol('admin')
def descargar(solicitud_id, archivo_id):
    return archivos.descargar(solicitud_id, archivo_id)


@admin_bp.post('/solicitud/<int:solicitud_id>/archivo/<int:archivo_id>/eliminar')
@requiere_rol('admin')
def eliminar_archivo(solicitud_id, archivo_id):
    archivos.eliminar(solicitud_id, archivo_id)
    flash('Archivo eliminado.', 'ok')
    return redirect(url_for('admin.detalle', solicitud_id=solicitud_id))
