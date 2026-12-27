"""Ejecutar desde la carpeta app:  python -m unittest

Usa la base de DATABASE_URL, pero en un esquema aparte que se borra al terminar: no toca los datos reales.
"""
import io
import os
import re
import tempfile
import unittest
import uuid
from datetime import timedelta

import psycopg
from dotenv import load_dotenv

from app import CARPETA, crear_app
from nucleo.estados import FORMATO, ahora


load_dotenv(os.path.join(CARPETA, '.env'))


def ejecutar(sentencia):
    with psycopg.connect(os.environ['DATABASE_URL'], connect_timeout=5) as conexion:
        conexion.execute(sentencia)


class Flujo(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        esquema = f'prueba_{uuid.uuid4().hex}'
        ejecutar(f'CREATE SCHEMA {esquema}')
        self.addCleanup(ejecutar, f'DROP SCHEMA {esquema} CASCADE')
        self.app = crear_app({
            'TESTING': True, 'SECRET_KEY': 'prueba', 'ADMIN_CORREO': 'admin@prueba.test',
            'ADMIN_CONTRASENA': 'clave-admin', 'ESQUEMA': esquema,
            'CARPETA_ARCHIVOS': os.path.join(carpeta.name, 'archivos')})

    def enviar(self, cliente, ruta, **datos):
        cliente.get('/acceso/ingresar')
        with cliente.session_transaction() as sesion:
            datos['csrf'] = sesion['csrf']
        return cliente.post(ruta, data=datos, follow_redirects=True)

    def estudiante(self, correo='ana@prueba.test'):
        cliente = self.app.test_client()
        self.enviar(cliente, '/acceso/registro', nombre='Ana', correo=correo, contrasena='clave-larga')
        return cliente

    def admin(self):
        cliente = self.app.test_client()
        self.enviar(cliente, '/acceso/ingresar', correo='admin@prueba.test', contrasena='clave-admin')
        return cliente

    def pedir(self, cliente, dias=3, titulo='Ensayo', **mas):
        return self.enviar(cliente, '/estudiante/nueva', titulo=titulo, materia='Historia', descripcion='Dos páginas',
                           fecha_limite=(ahora() + timedelta(days=dias)).strftime(FORMATO), **mas).get_data(as_text=True)

    def test_solicitud_avanza_y_el_estudiante_lo_ve(self):
        ana, admin = self.estudiante(), self.admin()
        self.assertIn('Progreso: Recibido', self.pedir(ana))
        self.assertIn('Ensayo', admin.get('/admin/solicitudes').get_data(as_text=True))
        self.enviar(admin, '/admin/solicitud/1', estado='en_proceso', mensaje='Ya empezamos')
        pagina = ana.get('/estudiante/solicitud/1').get_data(as_text=True)
        self.assertIn('Progreso: En proceso', pagina)
        self.assertIn('Ya empezamos', pagina)
        self.assertEqual(len(re.findall('class="hecho"', pagina)), 2)

    def test_rechaza_fecha_pasada(self):
        ana = self.estudiante()
        pagina = self.pedir(ana, dias=-1, titulo='No perder esto')
        self.assertIn('debe ser posterior', pagina)
        self.assertIn('data-abierta', pagina)  # la ventana sigue abierta con lo escrito
        self.assertIn('value="No perder esto"', pagina)
        self.assertNotIn('data-abierta', ana.get('/estudiante/solicitudes').get_data(as_text=True))
        self.assertIn('data-abierta', ana.get('/estudiante/nueva').get_data(as_text=True))
        self.assertEqual(ana.get('/estudiante/solicitud/1').status_code, 404)

    def test_permisos(self):
        ana, otra = self.estudiante(), self.estudiante('luis@prueba.test')
        self.pedir(ana)
        self.assertEqual(otra.get('/estudiante/solicitud/1').status_code, 404)
        self.enviar(ana, '/admin/solicitud/1', estado='terminado')
        self.assertIn('Progreso: Recibido', ana.get('/estudiante/solicitud/1').get_data(as_text=True))
        self.assertEqual(self.app.test_client().get('/admin/').status_code, 302)

    def test_post_sin_token_y_estado_invalido(self):
        ana, admin = self.estudiante(), self.admin()
        self.pedir(ana)
        self.assertEqual(admin.post('/admin/solicitud/1', data={'estado': 'terminado'}).status_code, 400)
        self.assertEqual(self.enviar(admin, '/admin/solicitud/1', estado='otro').status_code, 400)

    def test_entrega_de_archivos(self):
        ana, otra, admin = self.estudiante(), self.estudiante('luis@prueba.test'), self.admin()
        self.pedir(ana)
        self.enviar(admin, '/admin/solicitud/1', estado='terminado', archivos=[
            (io.BytesIO(b'contenido'), 'Ensayo año 1.pdf'), (io.BytesIO(b'<script>'), '../../malo.html')])
        carpeta = self.app.config['CARPETA_ARCHIVOS']
        self.assertEqual(len(os.listdir(carpeta)), 2)
        self.assertIn('Ensayo año 1.pdf', ana.get('/estudiante/solicitud/1').get_data(as_text=True))

        ruta = '/estudiante/solicitud/1/archivo/1'
        with ana.get(ruta) as descarga:
            self.assertEqual(descarga.data, b'contenido')
        with ana.get('/estudiante/solicitud/1/archivo/2') as descarga:
            self.assertEqual(descarga.headers['Content-Disposition'], 'attachment; filename=malo.html')
        self.assertEqual(otra.get(ruta).status_code, 404)
        self.pedir(otra)
        self.assertEqual(otra.get('/estudiante/solicitud/2/archivo/1').status_code, 404)
        self.assertEqual(self.app.test_client().get(ruta).status_code, 302)

        self.enviar(ana, '/admin/solicitud/1/archivo/1/eliminar')
        self.assertEqual(len(os.listdir(carpeta)), 2)
        self.enviar(admin, '/admin/solicitud/1/archivo/1/eliminar')
        self.assertEqual(len(os.listdir(carpeta)), 1)
        self.assertEqual(ana.get(ruta).status_code, 404)

    def test_limite_de_tamano(self):
        ana, admin = self.estudiante(), self.admin()
        self.pedir(ana)
        for megas, codigo in ((20, 200), (27, 413)):
            r = self.enviar(admin, '/admin/solicitud/1', estado='recibido',
                            archivos=(io.BytesIO(b'x' * megas * 1024 * 1024), 'a.zip'))
            self.assertEqual(r.status_code, codigo)
        r = self.enviar(ana, '/admin/solicitud/1', archivos=(io.BytesIO(b'x' * 2 * 1024 * 1024), 'a.zip'))
        self.assertEqual(r.status_code, 413)

    def test_texto_que_postgres_no_guarda(self):
        respuesta = self.enviar(self.estudiante(), '/estudiante/nueva', titulo='a\x00b', materia='x', descripcion='x',
                                fecha_limite=(ahora() + timedelta(days=1)).strftime(FORMATO))
        self.assertEqual(respuesta.status_code, 400)

    def test_indicadores_y_filtros(self):
        ana, admin = self.estudiante(), self.admin()
        self.assertEqual(admin.get('/admin/').status_code, 200)  # sin datos todavía
        self.pedir(ana, dias=1, titulo='Urgente')
        self.pedir(ana, dias=9, titulo='Con tiempo')
        self.enviar(admin, '/admin/solicitud/2', estado='terminado')
        inicio = admin.get('/admin/').get_data(as_text=True)
        self.assertIn('Solicitudes por estado: 2 en total', inicio)
        self.assertIn('Urgente', inicio)
        self.assertNotIn('Con tiempo', inicio)
        filtradas = admin.get('/admin/solicitudes?estado=terminado').get_data(as_text=True)
        self.assertIn('Con tiempo', filtradas)
        self.assertNotIn('Urgente', filtradas)

    def test_revision_de_clientes(self):
        ana, admin = self.estudiante(), self.admin()
        self.assertIn('ana@prueba.test', admin.get('/admin/clientes?estado=pendiente').get_data(as_text=True))
        self.enviar(admin, '/admin/clientes/1/estado', estado='aprobado')
        self.assertNotIn('ana@prueba.test', admin.get('/admin/clientes?estado=pendiente').get_data(as_text=True))
        self.assertEqual(ana.get('/estudiante/').status_code, 200)

        # Al no habilitarla sale de inmediato y no puede volver a entrar
        self.enviar(admin, '/admin/clientes/1/estado', estado='bloqueado')
        self.assertEqual(ana.get('/estudiante/').status_code, 302)
        entrada = self.enviar(ana, '/acceso/ingresar', correo='ana@prueba.test', contrasena='clave-larga')
        self.assertIn('cuenta no está habilitada', entrada.get_data(as_text=True))

        otra = self.estudiante('luis@prueba.test')
        self.enviar(otra, '/admin/clientes/1/estado', estado='aprobado')
        self.assertIn('ana@prueba.test', admin.get('/admin/clientes?estado=bloqueado').get_data(as_text=True))
        self.assertEqual(self.enviar(admin, '/admin/clientes/99/estado', estado='aprobado').status_code, 404)

    def test_menu_del_cliente(self):
        ana, admin = self.estudiante(), self.admin()
        self.pedir(ana, titulo='Primero')
        self.pedir(ana, titulo='Segundo')
        self.pedir(self.estudiante('luis@prueba.test'), titulo='De otra persona')
        self.enviar(admin, '/admin/solicitud/1', estado='terminado')
        for ver, si, no in (('curso', 'Segundo', 'Primero'), ('terminadas', 'Primero', 'Segundo')):
            pagina = ana.get(f'/estudiante/solicitudes?ver={ver}').get_data(as_text=True)
            self.assertIn(si, pagina)
            self.assertNotIn(no, pagina)
        todas = ana.get('/estudiante/solicitudes').get_data(as_text=True)
        self.assertIn('Primero', todas)
        self.assertNotIn('De otra persona', todas)

    def test_pdf_del_cliente(self):
        ana, otra, admin = self.estudiante(), self.estudiante('luis@prueba.test'), self.admin()
        carpeta = self.app.config['CARPETA_ARCHIVOS']
        for contenido, nombre in ((b'MZ no es pdf', 'guia.pdf'), (b'%PDF-1.7', 'guia.exe')):
            self.assertIn('debe ser un PDF', self.pedir(ana, pdf=(io.BytesIO(contenido), nombre)))
        self.assertEqual(os.listdir(carpeta), [])

        self.assertIn('Guía.pdf', self.pedir(ana, pdf=(io.BytesIO(b'%PDF-1.7 hola'), 'Guía.pdf')))
        self.assertIn('Guía.pdf', admin.get('/admin/solicitud/1').get_data(as_text=True))
        with admin.get('/admin/solicitud/1/archivo/1') as descarga:
            self.assertEqual(descarga.data, b'%PDF-1.7 hola')
        self.assertEqual(otra.get('/estudiante/solicitud/1/archivo/1').status_code, 404)
        self.assertEqual(self.enviar(admin, '/admin/solicitud/1/archivo/1/eliminar').status_code, 404)

        grande = self.enviar(ana, '/estudiante/nueva', pdf=(io.BytesIO(b'%PDF-' + b'x' * 12 * 1024 * 1024), 'a.pdf'))
        self.assertEqual(grande.status_code, 413)
        self.assertEqual(len(os.listdir(carpeta)), 1)

    def test_indicadores_del_cliente(self):
        ana, otra, admin = self.estudiante(), self.estudiante('luis@prueba.test'), self.admin()
        self.assertIn('Todavía no ha pedido', ana.get('/estudiante/').get_data(as_text=True))
        self.pedir(ana, dias=1, titulo='Urgente')
        self.pedir(otra, titulo='De otra persona')
        self.enviar(admin, '/admin/solicitud/2', estado='en_proceso', mensaje='Mensaje ajeno')
        inicio = ana.get('/estudiante/').get_data(as_text=True)
        self.assertIn('Solicitudes por estado: 1 en total', inicio)
        self.assertIn('Aquí verá los avances', inicio)  # el "Recibido" automático no es una novedad
        self.enviar(admin, '/admin/solicitud/1', estado='terminado', mensaje='Quedó listo',
                    archivos=(io.BytesIO(b'x'), 'final.pdf'))
        inicio = ana.get('/estudiante/').get_data(as_text=True)
        for texto in ('Quedó listo', 'archivos entregados: 1', 'No tiene entregas pendientes'):
            self.assertIn(texto, inicio)
        for texto in ('De otra persona', 'Mensaje ajeno'):
            self.assertNotIn(texto, inicio)

    def test_correos_repetidos(self):
        self.estudiante()
        for correo in ('ana@prueba.test', 'admin@prueba.test'):
            respuesta = self.enviar(self.app.test_client(), '/acceso/registro',
                                    nombre='X', correo=correo, contrasena='clave-larga')
            self.assertIn('Ya existe una cuenta', respuesta.get_data(as_text=True))


if __name__ == '__main__':
    unittest.main()
