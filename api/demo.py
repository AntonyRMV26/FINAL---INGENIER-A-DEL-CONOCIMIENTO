"""Datos ficticios y reproducibles. Solo se crean con una petición del operador."""

from datetime import datetime, timedelta
from uuid import NAMESPACE_URL, uuid5

from .core import CORTE, Jsonb

CASOS = [
    (
        "El Tambo · Av. Mariscal Castilla",
        -12.0478,
        -75.2214,
        "Hay personas atrapadas en la casa. Necesitamos rescate urgente.",
        12,
    ),
    (
        "Chilca · Av. Real",
        -12.0852,
        -75.198,
        "Falta alojamiento para tres familias. Ya recibimos agua.",
        29,
    ),
    (
        "Huancayo · Plaza Constitución",
        -12.0683,
        -75.2106,
        "Necesitamos agua potable y alimentos.",
        58,
    ),
    (
        "San Carlos · Parque de la Identidad",
        -12.0561,
        -75.1942,
        "Ofrecemos agua y alimentos a los vecinos.",
        95,
    ),
    (
        "Pío Pata · Sector oeste",
        -12.0567,
        -75.2324,
        "No falta agua, falta abrigo.",
        143,
    ),
    (
        "Barrio de Ocopilla",
        -12.079,
        -75.1883,
        "Necesitamos atención médica urgente. Hay heridos graves.",
        162,
    ),
    ("Sector norte", None, None, "Necesitamos alimentos para dos familias.", 202),
    (
        "La Ribera · Cerca del río",
        -12.0704,
        -75.2275,
        "La calle se inundó, necesitamos alojamiento.",
        240,
    ),
]


def sembrar(c):
    for j, (ref, lat, lon, texto, minutos) in enumerate(CASOS):
        meta = dict(
            referencia=ref,
            texto=texto,
            lat=lat,
            lon=lon,
            ejemplo=True,
            hora=(
                datetime.fromisoformat(CORTE) - timedelta(minutes=minutos)
            ).isoformat(),
        )
        clave = "demo-sira-v1-" + str(j)
        c.execute(
            """INSERT INTO reportes (id,clave,huella,meta,punto)
          VALUES (%s,%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography)
          ON CONFLICT(clave) DO NOTHING""",
            (uuid5(NAMESPACE_URL, clave), clave, clave, Jsonb(meta), lon, lat),
        )
