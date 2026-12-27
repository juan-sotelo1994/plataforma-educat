# Plataforma Educat

El estudiante pide un trabajo e indica para cuándo lo necesita. El administrador lo revisa y cambia su estado,
y el estudiante ve el avance en una barra: Recibido → En revisión → En proceso → Terminado (o Rechazado).
El cliente puede adjuntar un PDF (hasta 10 MB) al pedir el trabajo.
El administrador sube los archivos del trabajo (hasta 25 MB por envío) y el estudiante los descarga.

Hecha con Flask y PostgreSQL, con la misma organización de `Plataforma-1`.

## Puesta en marcha

1. `python -m pip install -r app/requirements.txt`
2. Copiar `app/.env.example` como `app/.env` y poner el correo y la contraseña del administrador.
3. En `DATABASE_URL`, cambiar la clave (letras y números) por una propia y crear la base una sola vez:
   `python app/crear_base.py` (pide la contraseña del usuario `postgres`)
4. `python app/app.py` y abrir http://127.0.0.1:5713

Los clientes crean su propia cuenta y pueden usarla de inmediato. Aparecen en **Clientes › Por revisar**, donde el
administrador elige **Habilitar** o **No habilitar**; una cuenta no habilitada no puede entrar.

El administrador entra por la misma pantalla que los estudiantes, con la cuenta del `.env`.
Los datos se guardan en la base `educat` de PostgreSQL y los archivos entregados en `app/instance/archivos/`.
Para un respaldo hacen falta los dos: `pg_dump -U educat_app -h localhost -Fc -f educat.dump educat` y esa carpeta. El `.env` se lee al arrancar: si cambia, reinicie la plataforma.

## Pruebas

Desde la carpeta `app`: `python -m unittest` (usan un esquema temporal de la misma base; no tocan los datos reales)
