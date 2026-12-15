"""Contrato SIRA 1.0. Recibe filas horarias verificadas por el cargador de la zona."""
import json
import math
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import onnxruntime as ort


def cargar_modelo(ruta_artefactos):
    raiz = Path(ruta_artefactos)
    config = json.loads((raiz / "config.json").read_text(encoding="utf-8"))
    escala = json.loads((raiz / "escalador.json").read_text(encoding="utf-8"))
    media = np.asarray(escala["media"], dtype=float)
    desv = np.asarray(escala["desviacion"], dtype=float)
    if (config["variables"] != escala["variables"] or media.shape != (4,) or
            desv.shape != (4,) or not np.isfinite([media, desv]).all() or (desv <= 0).any()):
        raise ValueError("Escalador incompatible con el modelo")
    opciones = ort.SessionOptions()
    opciones.intra_op_num_threads = 1
    sesion = ort.InferenceSession(str(raiz / "modelo.onnx"), opciones, providers=["CPUExecutionProvider"])
    if sesion.get_inputs()[0].shape != [1, config["ventana_h"], 4]:
        raise ValueError("Ventana incompatible con el modelo")
    return config, media, desv, sesion


def _hora_local(corte):
    if not isinstance(corte, str):
        return False
    try:
        hora = datetime.fromisoformat(corte)
    except ValueError:
        return False
    return hora.utcoffset() == timedelta(hours=-5) and not (hora.minute or hora.second or hora.microsecond)


def predecir(modelo, entrada):
    config, media, desv, sesion = modelo
    datos = entrada if isinstance(entrada, dict) else {}
    identidad = datos.get("entrada_id")

    def respuesta(estado, aviso=None, resultado=None):
        return {"contrato": "1.0", "modulo": "serie_temporal", "version": config["version"],
                "entrada_id": identidad if isinstance(identidad, str) else None,
                "estado": estado, "resultado": resultado, "avisos": [aviso] if aviso else []}

    if not isinstance(identidad, str) or not identidad.strip() or not isinstance(datos.get("zona_id"), str):
        return respuesta("ERROR", "ESQUEMA_INVALIDO")
    if datos["zona_id"] != config["zona_id"]:
        return respuesta("SIN_DATOS", "FUERA_COBERTURA")
    if (datos.get("variables") != config["variables"] or datos.get("paso_min") != 60 or
            not _hora_local(datos.get("corte"))):
        return respuesta("ERROR", "ESQUEMA_INVALIDO")
    filas = datos.get("filas")
    if filas is None or (isinstance(filas, list) and len(filas) < config["ventana_h"]):
        return respuesta("SIN_DATOS", "VENTANA_INCOMPLETA")
    if not isinstance(filas, list) or len(filas) != config["ventana_h"]:
        return respuesta("ERROR", "ESQUEMA_INVALIDO")
    for fila in filas:
        if not isinstance(fila, list) or len(fila) != 4:
            return respuesta("ERROR", "ESQUEMA_INVALIDO")
        if None in fila:
            return respuesta("SIN_DATOS", "VENTANA_INCOMPLETA")
        if any(type(v) not in (int, float) for v in fila):
            return respuesta("ERROR", "ESQUEMA_INVALIDO")
    try:
        x = np.asarray(filas, dtype=float)
    except OverflowError:
        return respuesta("ERROR", "ESQUEMA_INVALIDO")
    if (not np.isfinite(x).all() or (x[:, 1] < 0).any() or (x[:, 1] > 100).any()
            or (x[:, 2] <= 0).any() or (x[:, 3] < 0).any()):
        return respuesta("ERROR", "ESQUEMA_INVALIDO")
    with np.errstate(over="ignore"):
        tensor = ((x - media) / desv).astype(np.float32)[None]
    if not np.isfinite(tensor).all():
        return respuesta("ERROR", "ESQUEMA_INVALIDO")
    valor = float(sesion.run(None, {"historia": tensor})[0].item())
    if not math.isfinite(valor) or valor < 0:
        return respuesta("ERROR", "FALLO_INFERENCIA")
    return respuesta("OK", resultado={
        "zona_id": config["zona_id"], "corte": datos["corte"], "horizonte_h": 6,
        "acumulado_mm": valor, "fuente": "ERA5", "modo": "HISTORICO",
    })
