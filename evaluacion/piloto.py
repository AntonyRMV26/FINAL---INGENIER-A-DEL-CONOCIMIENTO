"""Pruebas funcionales sobre un Compose de ensayo en 127.0.0.1:8001. No usa el panel de la defensa."""

import csv
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4
from statistics import median
import httpx
from dotenv import dotenv_values

DIR = Path(__file__).resolve().parent
ROOT = DIR.parent
URL = "http://127.0.0.1:8001/api/v1"
FOTO = (ROOT / "modulos/imagen/ejemplos/patron.png").read_bytes()
MUESTRAS = {
    1: [
        "Falta alojamiento para tres familias.",
        "Necesitamos agua y alimentos.",
        "Hay personas atrapadas. Necesitamos rescate.",
        "No falta agua, falta abrigo.",
    ],
    2: [
        "Se inundó la calle. Necesitamos agua.",
        "Faltan alimentos para la familia.",
        "Necesitamos ropa y abrigo.",
        "Estamos sin alojamiento.",
    ],
    3: [
        "Ofrecemos agua.",
        "No necesitamos alimentos.",
        "Faltan medicinas.",
        "Ya recibimos agua. Falta alojamiento.",
    ],
    4: [
        "Necesitamos alimentos.",
        "Necesitamos alimentos para diez familias.",
        "Faltan kits de alimentos.",
        "Faltan alimentos.",
    ],
    5: [
        "No faltan dos kits, faltan doce.",
        "No necesitamos agua.",
        "Ya recibimos veinte mantas.",
        "Nos faltan cinco botellas.",
    ],
    6: [
        "Necesitamos abrigo en El Tambo.",
        "Faltan alimentos en Chilca.",
        "Necesitamos agua en otra provincia.",
        "Necesitamos atención médica fuera de la zona.",
    ],
}


# Los controles de flujo no miden rendimiento sobre datos reales.
def casos():
    for grupo, textos in MUESTRAS.items():
        for i, texto in enumerate(textos):
            lat, lon = [
                (-12.04, -75.22),
                (-12.08, -75.20),
                (-12.065, -75.21),
                (-12.07, -75.17),
            ][i]
            if grupo == 6 and i >= 2:
                lat = -12.5
            if grupo == 3 and i % 2 == 0:
                lat, lon = None, None
            yield {
                "caso": f"G{grupo}-I{i + 1:02}",
                "grupo": grupo,
                "lote": "AB"[i % 2],
                "texto": texto,
                "lat": lat,
                "lon": lon,
                "foto": grupo == 1,
                "audio_pendiente": grupo in (1, 5),
            }


def operar(c, ruta, f, accion, codigo="", **kw):
    r = c.post(
        ruta + "/revisiones",
        json={
            "revision": f["revision"],
            "motivo": "Ensayo controlado",
            "accion": accion,
            "codigo": codigo,
            **kw,
        },
    )
    r.raise_for_status()
    return r.json()


def enviar(c, caso):
    g = caso["grupo"]
    if g == 5:
        return {"caso": caso["caso"], "estado": "Pendiente de voz"}
    clave = str(uuid4())
    solicitud = dict(
        data={
            "meta": json.dumps(
                {
                    "texto": caso["texto"],
                    "lat": caso["lat"],
                    "lon": caso["lon"],
                    "referencia": caso["caso"],
                }
            )
        },
        headers={"Idempotency-Key": clave},
        files={"foto": ("patron.png", FOTO, "image/png")} if caso["foto"] else None,
    )
    inicio = monotonic()
    r = c.post("/reportes", **solicitud)
    r.raise_for_status()
    uid = r.json()["id"]
    aceptado = monotonic() - inicio
    if g == 2:
        assert c.post("/reportes", **solicitud).json()["id"] == uid
    ruta = "/incidentes/" + uid
    for _ in range(200):
        if c.get("/reportes/" + uid).json()["estado"] not in ("RECIBIDO", "PROCESANDO"):
            break
        sleep(0.15)
    f = c.get(ruta).raise_for_status().json()
    duracion = monotonic() - inicio
    m = f["modelos"]
    assert m["texto"]["estado"] in ("OK", "REVISAR")
    assert m["imagen"]["estado"] == ("OK" if g == 1 else "SIN_DATOS")
    assert f["prioridad"]["factores"]["M"] is None
    fuera = caso["lat"] is None or caso["lat"] < -12.125
    assert m["serie_temporal"]["estado"] == ("SIN_DATOS" if fuera else "OK")
    if g == 4:
        for a in ("revisar", "confirmar"):
            f = operar(c, ruta, f, a)
        if not any(x["codigo"] == "FOOD" for x in f["necesidades"]):
            f = operar(c, ruta, f, "agregar", "FOOD")
        n = next(x for x in f["necesidades"] if x["codigo"] == "FOOD")
        k = n["clave"]
        if n["estado"] == "DETECTADA":
            f = operar(c, ruta, f, "verificar", k)
        f = operar(
            c, ruta, f, "cuantificar", k, grupo=caso["caso"], cantidad=10, unidad="kits"
        )
        f = operar(c, ruta, f, "atender", k, referencia="E-" + clave, cantidad=8)
        assert next(x for x in f["necesidades"] if x["clave"] == k)["atendido"] == 8
        assert (
            c.post(
                ruta + "/revisiones",
                json={
                    "accion": "cerrar",
                    "revision": f["revision"],
                    "motivo": "Cierre prematuro",
                },
            ).status_code
            == 409
        )
    return {
        "caso": caso["caso"],
        "estado": "Parcial sin audio" if g == 1 else "Control ejecutado",
        "recepcion_ms": round(aceptado * 1000, 1),
        "fin_ms": round(duracion * 1000, 1),
        "banda": f["prioridad"]["visible"],
        "texto": m["texto"]["estado"],
        "imagen": m["imagen"]["estado"],
        "lluvia": m["serie_temporal"]["estado"],
    }


if __name__ == "__main__":
    ejemplos = list(casos())
    (DIR / "escenarios.json").write_text(
        json.dumps(ejemplos, ensure_ascii=False, indent=2), encoding="utf8"
    )
    with (DIR / "plantilla_revision.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as h:
        w = csv.writer(h)
        w.writerow(
            [
                "caso",
                "lote",
                "revisor",
                "necesidades",
                "intenciones",
                "prioridad",
                "accion",
                "grupo_real",
                "comentarios",
            ]
        )
        for x in ejemplos:
            w.writerow([x["caso"], x["lote"]] + [""] * 7)
    with httpx.Client(base_url=URL, timeout=25) as c:
        c.post(
            "/sesion", json={"clave": dotenv_values(ROOT / ".env")["SIRA_CLAVE"]}
        ).raise_for_status()
        assert c.get("/salud").json()["worker"]
        with ThreadPoolExecutor(max_workers=4) as pool:
            resultados = list(pool.map(lambda item: enviar(c, item), ejemplos))
    tiempos = [x["fin_ms"] for x in resultados if "fin_ms" in x]
    informe = {
        "concurrencia": 4,
        "n": len(tiempos),
        "mediana_ms": median(tiempos),
        "p95_ms": sorted(tiempos)[18],
        "detalle": resultados,
    }
    (DIR / "resultados.json").write_text(
        json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf8"
    )
    print({k: v for k, v in informe.items() if k != "detalle"})
