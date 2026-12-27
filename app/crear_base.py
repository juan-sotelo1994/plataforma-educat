"""Crea en PostgreSQL el usuario y la base que indica DATABASE_URL en app/.env.

Se ejecuta una sola vez:  python app/crear_base.py
Pide la contraseña del usuario "postgres" (la que se puso al instalar PostgreSQL) y no la guarda.
"""
import getpass
import os
import sys

import psycopg
from dotenv import load_dotenv
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict


def main():
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env'))
    if not os.environ.get('DATABASE_URL'):
        sys.exit('Falta DATABASE_URL en app/.env (vea .env.example)')
    datos = conninfo_to_dict(os.environ['DATABASE_URL'])
    usuario, base = datos['user'], datos['dbname']
    if usuario == 'postgres':
        sys.exit('DATABASE_URL debe usar un usuario propio de la plataforma, no "postgres".')

    clave = getpass.getpass('Contraseña del usuario postgres (no se ve al escribir): ')
    try:
        conexion = psycopg.connect(host=datos.get('host', 'localhost'), port=datos.get('port', 5432),
                                   user='postgres', password=clave, dbname='postgres',
                                   autocommit=True, connect_timeout=5)
    except psycopg.OperationalError as error:
        sys.exit(f'No se pudo entrar a PostgreSQL. Revise la contraseña.\n{error}')

    with conexion:
        existe = conexion.execute('SELECT 1 FROM pg_roles WHERE rolname = %s', (usuario,)).fetchone()
        conexion.execute(sql.SQL('{} ROLE {} LOGIN PASSWORD {}').format(
            sql.SQL('ALTER' if existe else 'CREATE'), sql.Identifier(usuario), sql.Literal(datos['password'])))
        if not conexion.execute('SELECT 1 FROM pg_database WHERE datname = %s', (base,)).fetchone():
            conexion.execute(sql.SQL("CREATE DATABASE {} OWNER {} ENCODING 'UTF8' TEMPLATE template0").format(
                sql.Identifier(base), sql.Identifier(usuario)))

    psycopg.connect(os.environ['DATABASE_URL'], connect_timeout=5).close()
    print(f'Listo: la base "{base}" está creada y la plataforma puede entrar.')


if __name__ == '__main__':
    main()
