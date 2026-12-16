"""Un proceso de CPU por instalación. Cola persistente con recuperación tras interrupción."""

import hashlib
import json
import logging
import threading
import time
from datetime import datetime
from importlib import import_module

from .core import CORTE, MEDIA, MOD, NOMBRES, Jsonb, db, guardar, preparar
from .reglas import VERSION_REGLAS, calcular, textos_de
from .voz import conflictos

log = logging.getLogger("sira")
VERSIONES = {}
CARGADOS = {}


def cargar():
    for nombre in ["texto", "imagen", "serie_temporal", "audio"]:
        if nombre in CARGADOS:
            continue
        try:
            ruta = MOD / nombre
            modulo = import_module("modulos." + nombre + ".inferencia")
            manifest = json.loads((ruta / "manifest.json").read_text("utf8"))
            CARGADOS[nombre] = (modulo, modulo.cargar_modelo(ruta / "artefactos"))
            VERSIONES[nombre] = manifest["version"]
        except Exception:
            log.exception("Error al cargar %s", nombre)
            VERSIONES[nombre] = "ERROR"


def ejecutar(nombre, datos):
    if datos is None:
        return {"estado": "SIN_DATOS", "avisos": ["SIN_ENTRADA"]}
    try:
        modulo, modelo = CARGADOS[nombre]
        return modulo.predecir(modelo, datos)
    except Exception:
        log.exception("Error en %s", nombre)
        return {"estado": "ERROR", "avisos": ["MODELO_NO_DISPONIBLE"]}


def analizar(r, clima):
    m = r["meta"]
    uid = str(r["id"])
    t = ejecutar(
        "texto",
        {"entrada_id": uid, "texto": m["texto"], "origen": "ESCRITO", "idioma": "es"}
        if m.get("texto")
        else None,
    )
    i = ejecutar(
        "imagen",
        {"entrada_id": uid, "ruta": str(MEDIA / r["foto"])} if r["foto"] else None,
    )
    a = ejecutar("audio", None)
    if r.get("audio"):
        from modulos.audio.src.contrato_audio import adaptar_a_polmar

        aid = uid + "-voz"
        ruta = MEDIA / r["audio"]
        a = ejecutar("audio", {"entrada_id": aid, "ruta": str(ruta), "idioma": "es"})
        a.update(entrada_id=aid, revision_texto=1)
        if ruta.is_file():
            a["sha256"] = hashlib.sha256(ruta.read_bytes()).hexdigest()
        if a["estado"] == "OK":
            a["analisis"] = ejecutar("texto", adaptar_a_polmar(a, aid, uid))
    lat, lon = m.get("lat"), m.get("lon")
    cubre = lat is not None and abs(lat + 12) <= 0.125 and abs(lon + 75.25) <= 0.125
    lluvia = (
        clima
        if cubre
        else {
            "estado": "SIN_DATOS",
            "avisos": ["FUERA_COBERTURA" if lat is not None else "SIN_PUNTO"],
        }
    )
    modelos = {"texto": t, "imagen": i, "serie_temporal": lluvia, "audio": a}
    textos = textos_de({"modelos": modelos})
    codigos = dict.fromkeys(
        n["codigo"]
        for texto in textos
        for n in texto.get("necesidades", [])
        if n["intencion"] == "SOLICITA"
    )
    necesidades = [
        {"codigo": k, "nombre": NOMBRES[k], "estado": "DETECTADA", "atendido": 0}
        for k in codigos
    ]
    tareas = []

    def tarea(regla, descripcion):
        tareas.append({"regla": regla, "descripcion": descripcion, "resuelta": False})

    if r.get("audio") and a["estado"] != "OK":
        tarea("VOZ", "Escuchar la grabación y verificar la transcripción con la fuente")
    if conflictos({"modelos": modelos}):
        tarea("R05", "Contrastar las intenciones incompatibles del reporte")
    if any(texto.get("peligro_mencionado") for texto in textos):
        tarea("R01", "Revisar de inmediato la mención de peligro")
    if (
        i["estado"] == "OK"
        and i["resultado"]["severidad"] == "SEVERO"
        and "SHELTER" in codigos
    ):
        tarea("R02", "Verificar el daño y la solicitud de alojamiento")
    if lat is None:
        tarea("R06", "Confirmar la ubicación del reporte")
    enviados = (
        ([t] if m.get("texto") else [])
        + ([i] if r["foto"] else [])
        + ([a] if r.get("audio") else [])
        + ([a["analisis"]] if a.get("analisis") else [])
        + ([lluvia] if cubre else [])
    )
    if any(d["estado"] != "OK" for d in enviados) or lat is not None and not cubre:
        tarea("R09", "Revisar evidencia incompleta o fuera de cobertura")
    tarea("REVISIÓN", "Contrastar el reporte con la fuente")
    validos = sum(d["estado"] in ("OK", "REVISAR") for d in enviados)
    estado = (
        "LISTO" if validos == len(enviados) else ("PARCIAL" if validos else "FALLIDO")
    )
    f = {
        "id": uid,
        "numero": r["numero"],
        "estado": estado,
        "situacion": "PROPUESTO",
        "meta": m,
        "foto": bool(r["foto"]),
        "audio": bool(r.get("audio")),
        "recibido": r["recibido"].isoformat(),
        "modelos": modelos,
        "versiones": VERSIONES,
        "reglas_texto": VERSION_REGLAS,
        "necesidades": necesidades,
        "tareas": tareas,
        "espera_h": 0,
        "corte": CORTE,
        "atenciones": [],
    }
    if m.get("ejemplo"):
        f["espera_h"] = max(
            0,
            (
                datetime.fromisoformat(CORTE) - datetime.fromisoformat(m["hora"])
            ).total_seconds()
            / 3600,
        )
    calcular(f)
    return f


def tomar():
    with db() as c:
        return c.execute("""UPDATE reportes SET estado='PROCESANDO',inicio=now(),intentos=intentos+1
             WHERE id=(SELECT id FROM reportes WHERE estado='RECIBIDO' OR
             (estado='PROCESANDO' AND inicio<now()-interval '3 minutes')
             ORDER BY recibido FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING *""").fetchone()


def mantener_latido(clima):
    while True:
        try:
            with db() as c:
                c.execute(
                    """INSERT INTO servicio VALUES ('worker',%s,now())
                         ON CONFLICT(nombre) DO UPDATE SET detalle=excluded.detalle,latido=now()""",
                    (Jsonb({"versiones": VERSIONES, "clima": clima}),),
                )
        except Exception:
            log.exception("No se pudo registrar el estado del trabajador")
        time.sleep(10)


def main():
    preparar()
    with db() as c:
        c.execute("DELETE FROM servicio WHERE nombre='worker'")
    cargar()
    ventana = json.loads(
        (MOD / "serie_temporal/ejemplos/entrada.json").read_text("utf8")
    )
    assert ventana["corte"] == CORTE
    clima = ejecutar("serie_temporal", ventana)
    threading.Thread(target=mantener_latido, args=(clima,), daemon=True).start()
    while True:
        r = tomar()
        if not r:
            time.sleep(1)
            continue
        try:
            f = analizar(r, clima)
            with db() as c:
                actual = c.execute(
                    "SELECT * FROM reportes WHERE id=%s FOR UPDATE", (r["id"],)
                ).fetchone()
                if actual["inicio"] == r["inicio"]:
                    guardar(c, r, f, "SIRA", f"Análisis inicial · reglas de texto {VERSION_REGLAS}")
        except Exception:
            log.exception("Error en reporte %s", r["id"])
            with db() as c:
                c.execute(
                    """UPDATE reportes SET estado=CASE WHEN intentos<3 THEN 'RECIBIDO' ELSE 'FALLIDO' END
                             WHERE id=%s AND inicio=%s""",
                    (r["id"], r["inicio"]),
                )


if __name__ == "__main__":
    main()
