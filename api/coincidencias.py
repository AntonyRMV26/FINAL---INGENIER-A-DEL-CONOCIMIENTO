"""R04 experimental. Pares para revisión humana, sin fusionar ni contar fuentes."""

import math
import re
from collections import Counter
from .demo import CASOS


def terminos(texto):
    palabras = re.findall(r"\w+", texto.casefold())
    return Counter(palabras + [a + " " + b for a, b in zip(palabras, palabras[1:])])


# Referencia congelada del escenario. No aprender vocabulario de los envíos nuevos.
frecuencias = Counter(t for caso in CASOS for t in terminos(caso[3]))
IDF = {k: math.log((1 + len(CASOS)) / (1 + v)) + 1 for k, v in frecuencias.items()}


def vector(texto):
    v = {k: n * IDF[k] for k, n in terminos(texto).items() if k in IDF}
    norma = math.sqrt(sum(x * x for x in v.values()))
    return {k: n / norma for k, n in v.items()}


def similitud(a, b, metros, minutos):
    va, vb = vector(a), vector(b)
    if not va or not vb:
        return None
    s = min(1, sum(n * vb.get(k, 0) for k, n in va.items()))
    return 0.4 * s + 0.35 * max(0, 1 - metros / 500) + 0.25 * max(0, 1 - minutos / 120)


def sugerir(c, uid):
    filas = c.execute(
        """
        SELECT b.id,b.numero,b.revision,b.ficha->>'situacion' as situacion,b.meta->>'referencia' AS lugar,
            concat_ws(' ', a.meta->>'texto', coalesce(a.ficha#>>'{modelos,audio,correccion,texto}',
              CASE WHEN a.ficha#>>'{modelos,audio,estado}'='OK' THEN a.ficha#>>'{modelos,audio,resultado,transcripcion}' END)) AS original,
            concat_ws(' ', b.meta->>'texto', coalesce(b.ficha#>>'{modelos,audio,correccion,texto}',
              CASE WHEN b.ficha#>>'{modelos,audio,estado}'='OK' THEN b.ficha#>>'{modelos,audio,resultado,transcripcion}' END)) AS otro,
            ST_Distance(a.punto,b.punto) AS metros,
            abs(extract(epoch FROM (
            coalesce((a.meta->>'hora')::timestamptz,a.recibido) -
            coalesce((b.meta->>'hora')::timestamptz,b.recibido))))::float/60 AS minutos,
            (a.meta->>'hora' IS NULL OR b.meta->>'hora' IS NULL) AS usa_recepcion
        FROM reportes a JOIN reportes b ON a.id<>b.id
        WHERE a.id=%s AND b.vinculo IS NULL AND b.ficha->>'situacion' <> 'DESCARTADO'
          AND ST_DWithin(a.punto,b.punto,500)
        ORDER BY metros, b.numero LIMIT 50""",
        (uid,),
    ).fetchall()
    pares = []
    for row in filas:
        s = similitud(row.pop("original"), row["otro"], row["metros"], row["minutos"])
        if s is not None and s >= 0.60:
            pares.append(
                {
                    **row,
                    "similitud": s,
                    "sugerencia": "Revisar vínculo"
                    if s >= 0.85
                    else "Posible coincidencia",
                }
            )
    return sorted(pares, key=lambda r: -r["similitud"])
