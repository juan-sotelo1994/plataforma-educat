from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from nucleo import archivos
from nucleo.db import conectar, contar_plazos, obtener_historial
from nucleo.estados import ESTADOS, FORMATO, ahora, leer_fecha
from nucleo.seguridad import requiere_rol

estudiante_bp = Blueprint('estudiante', __name__, url_prefix='/estudiante')

LIMITES = {'titulo': 120, 'materia': 80, 'descripcion': 5000}


# Secciones del menú del cliente: (nombre, estados que incluye)
VISTAS = {
    'curso': ('En curso', ('recibido', 'en_revision', 'en_proceso')),
    'terminadas': ('Terminadas', ('terminado',)),
    'rechazadas': ('Rechazadas', ('rechazado',)),
}


@estudiante_bp.context_processor
def _datos_del_menu():
    conteos = {fila['estado']: fila['total'] for fila in conectar().execute(
        'SELECT estado, COUNT(*) AS total FROM solicitudes WHERE estudiante_id = %s GROUP BY estado',
        (session.get('estudiante_id'),))}
    cantidades = {clave: sum(conteos.get(e, 0) for e in estados) for clave, (_, estados) in VISTAS.items()}
    return {'VISTAS': VISTAS, 'cantidades': {**cantidades, 'todas': sum(conteos.values())},
            'conteos': conteos, 'LIMITES': LIMITES, 'minimo': ahora().strftime(FORMATO), 'datos': {}}


def _pagina_solicitudes(filtro=None, **ventana):
    """Lista de solicitudes. ventana: abrir_ventana, datos y error del formulario emergente."""
    estados = VISTAS[filtro][1] if filtro else tuple(ESTADOS)
    lista = conectar().execute(
        'SELECT * FROM solicitudes WHERE estudiante_id = %s AND estado = ANY(%s) ORDER BY id DESC',
        (session['estudiante_id'], list(estados))).fetchall()
    return render_template('estudiante/solicitudes.html', solicitudes=lista, filtro=filtro, **ventana)


@estudiante_bp.get('/')
@requiere_rol('estudiante')
def inicio():
    db = conectar()
    cliente = session['estudiante_id']
    proximas = db.execute(
        "SELECT * FROM solicitudes WHERE estudiante_id = %s AND estado NOT IN ('terminado', 'rechazado') "
        'ORDER BY fecha_limite LIMIT 5', (cliente,)).fetchall()
    # Lo que ha hecho el administrador: cambios de estado y mensajes (no el "Recibido" automático)
    novedades = db.execute(
        'SELECT h.*, s.titulo FROM historial h JOIN solicitudes s ON s.id = h.solicitud_id '
        "WHERE s.estudiante_id = %s AND NOT (h.estado = 'recibido' AND h.mensaje = '') "
        'ORDER BY h.id DESC LIMIT 5', (cliente,)).fetchall()
    entregados = db.execute(
        'SELECT COUNT(*) AS total FROM archivos a JOIN solicitudes s ON s.id = a.solicitud_id '
        "WHERE s.estudiante_id = %s AND a.origen = 'admin'", (cliente,)).fetchone()['total']
    return render_template('estudiante/inicio.html', plazos=contar_plazos(cliente), proximas=proximas,
                           novedades=novedades, entregados=entregados, hoy=ahora())


@estudiante_bp.get('/solicitudes')
@requiere_rol('estudiante')
def solicitudes():
    filtro = request.args.get('ver')
    return _pagina_solicitudes(filtro if filtro in VISTAS else None)


@estudiante_bp.route('/nueva', methods=['GET', 'POST'])
@requiere_rol('estudiante')
def nueva():
    if request.method == 'GET':
        return _pagina_solicitudes(abrir_ventana=True)
    datos = {campo: request.form.get(campo, '').strip() for campo in (*LIMITES, 'fecha_limite')}
    pdf = request.files.get('pdf')  # opcional; sin archivo llega vacío
    limite = leer_fecha(datos['fecha_limite'])
    error = None
    if not all(datos[campo] for campo in LIMITES):
        error = 'Complete todos los campos.'
    elif any(len(datos[campo]) > maximo for campo, maximo in LIMITES.items()):
        error = 'Uno de los textos es demasiado largo.'
    elif limite is None or limite <= ahora():
        error = 'La fecha de entrega debe ser posterior a este momento.'
    elif pdf and not archivos.es_pdf(pdf):
        error = 'El archivo adjunto debe ser un PDF.'
    if error:
        if pdf:
            error += ' Vuelva a adjuntar el PDF antes de enviar.'
        return _pagina_solicitudes(abrir_ventana=True, datos=datos, error=error)

    db = conectar()
    creado = ahora()
    listos = archivos.guardar_en_disco([pdf] if pdf else [])
    try:
        with db.transaction():
            solicitud_id = db.execute(
                'INSERT INTO solicitudes (estudiante_id, titulo, materia, descripcion, fecha_limite, creado_en) '
                'VALUES (%s, %s, %s, %s, %s, %s) RETURNING id',
                (session['estudiante_id'], datos['titulo'], datos['materia'], datos['descripcion'],
                 limite, creado)).fetchone()['id']
            db.execute('INSERT INTO historial (solicitud_id, estado, creado_en) VALUES (%s, %s, %s)',
                       (solicitud_id, 'recibido', creado))
            archivos.registrar(db, solicitud_id, listos, 'cliente')
    except Exception:
        archivos.descartar(listos)
        raise
    flash('Solicitud enviada. Aquí podrá ver cómo avanza.', 'ok')
    return redirect(url_for('estudiante.detalle', solicitud_id=solicitud_id))


def _solicitud_propia(solicitud_id):
    """Solo el dueño puede ver su solicitud y sus archivos."""
    solicitud = conectar().execute(
        'SELECT * FROM solicitudes WHERE id = %s AND estudiante_id = %s',
        (solicitud_id, session['estudiante_id'])).fetchone()
    if solicitud is None:
        abort(404)
    return solicitud


@estudiante_bp.get('/solicitud/<int:solicitud_id>')
@requiere_rol('estudiante')
def detalle(solicitud_id):
    return render_template('estudiante/detalle.html', s=_solicitud_propia(solicitud_id),
                           historial=obtener_historial(solicitud_id), archivos=archivos.listar(solicitud_id, 'admin'),
                           adjuntos=archivos.listar(solicitud_id, 'cliente'))


@estudiante_bp.get('/solicitud/<int:solicitud_id>/archivo/<int:archivo_id>')
@requiere_rol('estudiante')
def descargar(solicitud_id, archivo_id):
    _solicitud_propia(solicitud_id)
    return archivos.descargar(solicitud_id, archivo_id)
