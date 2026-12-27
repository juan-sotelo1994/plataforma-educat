"""Estados de una solicitud y manejo de fechas (hora de Colombia)."""
from datetime import datetime, timedelta, timezone

# Pasos de la barra de progreso, en orden
PASOS = [
    ('recibido', 'Recibido'),
    ('en_revision', 'En revisión'),
    ('en_proceso', 'En proceso'),
    ('terminado', 'Terminado'),
]
ESTADOS = dict(PASOS, rechazado='Rechazado')
COLORES = {'recibido': '#3b82f6', 'en_revision': '#f59e0b', 'en_proceso': '#2bb3a3',
           'terminado': '#4caf6e', 'rechazado': '#8a94a6'}
ESTADOS_CLIENTE = {'pendiente': 'Por revisar', 'aprobado': 'Habilitado', 'bloqueado': 'No habilitado'}
CERRADOS = ('terminado', 'rechazado')

COLOMBIA = timezone(timedelta(hours=-5))
FORMATO = '%Y-%m-%dT%H:%M'  # el mismo que envía <input type="datetime-local">
MESES = ('ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic')


def ahora():
    return datetime.now(COLOMBIA).replace(tzinfo=None)


def leer_fecha(texto):
    """Fecha del formulario, o None si no es válida."""
    try:
        return datetime.strptime(texto, FORMATO)
    except ValueError:
        return None


def fecha(f):
    return f'{f.day} {MESES[f.month - 1]} {f.year}, {f:%H:%M}'


def plazo(solicitud):
    """Tiempo que queda para la entrega: (texto, urgencia)."""
    if solicitud['estado'] in CERRADOS:
        return '', ''
    segundos = (solicitud['fecha_limite'] - ahora()).total_seconds()
    if segundos < 0:
        return 'Plazo vencido', 'vencido'
    horas = int(segundos // 3600)
    if horas < 1:
        return 'Falta menos de 1 hora', 'pronto'
    if horas < 48:
        return f'Faltan {horas} horas' if horas > 1 else 'Falta 1 hora', 'pronto'
    return f'Faltan {horas // 24} días', ''


def init_app(app):
    app.add_template_filter(fecha)
    app.add_template_filter(plazo)
    app.jinja_env.globals.update(PASOS=PASOS, ESTADOS=ESTADOS, COLORES=COLORES, ESTADOS_CLIENTE=ESTADOS_CLIENTE)
