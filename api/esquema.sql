CREATE TABLE IF NOT EXISTS reportes (
 id uuid PRIMARY KEY,
 numero bigint GENERATED ALWAYS AS IDENTITY,
 clave text NOT NULL UNIQUE,
 huella text NOT NULL,
 meta jsonb NOT NULL,
 foto text,
 punto geography(Point,4326),
 recibido timestamptz NOT NULL DEFAULT now(),
 estado text NOT NULL DEFAULT 'RECIBIDO',
 revision integer NOT NULL DEFAULT 0,
 ficha jsonb,
 intentos int NOT NULL DEFAULT 0,
 inicio timestamptz
);
CREATE INDEX IF NOT EXISTS puntos ON reportes USING gist(punto);
CREATE INDEX IF NOT EXISTS cola ON reportes(estado,recibido);
ALTER TABLE reportes ADD COLUMN IF NOT EXISTS vinculo uuid REFERENCES reportes(id);
ALTER TABLE reportes ADD COLUMN IF NOT EXISTS audio text;
CREATE INDEX IF NOT EXISTS vinculados ON reportes(vinculo);
CREATE TABLE IF NOT EXISTS personal(
 nombre text PRIMARY KEY, firma text UNIQUE NOT NULL, activo boolean NOT NULL DEFAULT true,
 creado timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS operaciones(
 id uuid PRIMARY KEY, incidente uuid NOT NULL REFERENCES reportes, autor text NOT NULL,
 solicitud jsonb NOT NULL, revision int NOT NULL
);
CREATE TABLE IF NOT EXISTS aclaraciones(
 id uuid PRIMARY KEY, reporte uuid NOT NULL REFERENCES reportes, texto text NOT NULL,
 creada timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS historial (
 id uuid REFERENCES reportes, revision int, ficha jsonb NOT NULL,
 autor text NOT NULL, motivo text NOT NULL, instante timestamptz NOT NULL,
 PRIMARY KEY(id,revision)
);
CREATE TABLE IF NOT EXISTS servicio (
 nombre text PRIMARY KEY, detalle jsonb, latido timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS informes (
 id uuid, revision int, autor text, momento timestamptz DEFAULT now(),
 FOREIGN KEY(id,revision) REFERENCES historial
);
