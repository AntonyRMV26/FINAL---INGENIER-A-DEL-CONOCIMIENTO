import os
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
MEDIA = ROOT / ".sira" / "fotos"
MOD = ROOT / "modulos"
SECRET = os.environ["SIRA_SECRET"]
CLAVE = os.environ["SIRA_CLAVE"]
if len(SECRET) < 32 or len(CLAVE) < 10:
    raise ValueError("Configura las claves de SIRA")
CORTE = "2025-11-09T12:00:00-05:00"
NOMBRES = {
    "WATER": "Agua y saneamiento",
    "FOOD": "Alimentos",
    "SHELTER": "Alojamiento",
    "CLOTHING": "Abrigo",
    "HEALTH": "Salud",
    "RESCUE": "Rescate",
    "OTHER": "Otras necesidades",
}


def ahora():
    return datetime.now(UTC)


def db():
    return psycopg.connect(
        host=os.getenv("PGHOST", "127.0.0.1"),
        port=os.getenv("PGPORT", "55432"),
        dbname="sira",
        user="sira",
        password=os.environ["POSTGRES_PASSWORD"],
        row_factory=dict_row,
        connect_timeout=5,
    )


def preparar():
    MEDIA.mkdir(parents=True, exist_ok=True)
    with db() as c:
        c.execute("SELECT pg_advisory_xact_lock(519867)")
        c.execute((ROOT / "api/esquema.sql").read_text("utf8"))


def guardar(c, fila, ficha, autor, motivo):
    rev = fila["revision"] + 1
    ficha.update(revision=rev, actualizado=ahora().isoformat())
    c.execute(
        "UPDATE reportes SET ficha=%s,revision=%s,estado=%s WHERE id=%s",
        (Jsonb(ficha), rev, ficha["estado"], fila["id"]),
    )
    c.execute(
        "INSERT INTO historial VALUES (%s,%s,%s,%s,%s,now())",
        (fila["id"], rev, Jsonb(ficha), autor, motivo),
    )
    return ficha
