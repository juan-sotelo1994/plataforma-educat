-- Las fechas están en hora de Colombia
CREATE TABLE IF NOT EXISTS estudiantes (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre TEXT NOT NULL,
    correo TEXT NOT NULL UNIQUE,
    contrasena_hash TEXT NOT NULL,
    creado_en TIMESTAMP NOT NULL
);

-- Toda cuenta nueva queda pendiente hasta que el administrador la revisa. Solo "bloqueado" impide entrar.
ALTER TABLE estudiantes ADD COLUMN IF NOT EXISTS estado TEXT NOT NULL DEFAULT 'pendiente'
    CHECK (estado IN ('pendiente', 'aprobado', 'bloqueado'));

CREATE TABLE IF NOT EXISTS solicitudes (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    estudiante_id BIGINT NOT NULL REFERENCES estudiantes(id),
    titulo TEXT NOT NULL,
    materia TEXT NOT NULL,
    descripcion TEXT NOT NULL,
    fecha_limite TIMESTAMP NOT NULL,
    estado TEXT NOT NULL DEFAULT 'recibido'
        CHECK (estado IN ('recibido', 'en_revision', 'en_proceso', 'terminado', 'rechazado')),
    creado_en TIMESTAMP NOT NULL
);

CREATE INDEX IF NOT EXISTS solicitudes_por_estudiante ON solicitudes(estudiante_id);

-- Cada cambio de estado, con el mensaje que el administrador le deja al estudiante
CREATE TABLE IF NOT EXISTS historial (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    solicitud_id BIGINT NOT NULL REFERENCES solicitudes(id),
    estado TEXT NOT NULL,
    mensaje TEXT NOT NULL DEFAULT '',
    creado_en TIMESTAMP NOT NULL
);

CREATE INDEX IF NOT EXISTS historial_por_solicitud ON historial(solicitud_id);

-- Archivos de una solicitud. El contenido está en instance/archivos con el nombre "guardado"
CREATE TABLE IF NOT EXISTS archivos (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    solicitud_id BIGINT NOT NULL REFERENCES solicitudes(id),
    nombre TEXT NOT NULL,
    guardado TEXT NOT NULL UNIQUE,
    tamano BIGINT NOT NULL,
    creado_en TIMESTAMP NOT NULL
);

-- Quién lo subió: el administrador (trabajo entregado) o el cliente (adjunto de su solicitud)
ALTER TABLE archivos ADD COLUMN IF NOT EXISTS origen TEXT NOT NULL DEFAULT 'admin'
    CHECK (origen IN ('admin', 'cliente'));

CREATE INDEX IF NOT EXISTS archivos_por_solicitud ON archivos(solicitud_id);
