"""Adaptador de la entrega de Bill al contrato 1.0 de SIRA."""

import hashlib
import json
import logging
import sys
from pathlib import Path

from .src.contrato_audio import crear_transcriptor_whisper, predecir_entrada

MANIFEST = json.loads(Path(__file__).with_name("manifest.json").read_bytes())
log = logging.getLogger(__name__)


def cargar_comparador(ruta_artefactos):
    import joblib

    from .src import texto

    info = MANIFEST["clasificador_experimental"]
    archivo = ruta_artefactos / info["nombre"]
    with archivo.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != info["sha256"]:
            raise ValueError("Clasificador de voz inválido")
        f.seek(0)
        # El artefacto se entrenó con la referencia absoluta texto.normalizar.
        anterior = sys.modules.get("texto")
        sys.modules["texto"] = texto
        try:
            return joblib.load(f)
        finally:
            if anterior is None:
                sys.modules.pop("texto", None)
            else:
                sys.modules["texto"] = anterior


def cargar_modelo(ruta_artefactos: Path):
    import torch

    torch.set_num_threads(4)
    ruta = ruta_artefactos / "whisper-small"
    if not ruta.is_dir():
        ruta = Path(__file__).resolve().parents[2] / ".sira/whisper-small"
    for nombre, firma in MANIFEST["pesos"]["sha256"].items():
        with (ruta / nombre).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != firma:
                raise ValueError(f"Peso de voz inválido: {nombre}")
    transcriptor = crear_transcriptor_whisper(ruta, device="cpu")
    try:
        comparador = cargar_comparador(ruta_artefactos)
    except Exception:
        log.exception("Comparador TF-IDF no disponible")
        comparador = None
    return transcriptor, comparador


def predecir(modelo, entrada: dict) -> dict:
    salida = {
        "contrato": "1.0",
        "modulo": "audio",
        "version": MANIFEST["version"],
        "entrada_id": entrada.get("entrada_id"),
        "estado": "ERROR",
        "resultado": None,
        "avisos": ["AUDIO_INVALIDO"],
    }
    try:
        ruta = Path(entrada["ruta"])
        if not ruta.is_absolute():
            return salida
        transcriptor, clasificador = modelo
        pred = predecir_entrada(
            {**entrada, "ruta": ruta.name}, transcriptor, ruta.parent
        )
        res = pred["resultado"]
        salida.update(
            estado=pred["estado"],
            resultado=res,
            avisos=[pred["aviso"]] if pred["aviso"] else [],
        )
        if pred["estado"] == "OK":
            if clasificador is None:
                salida["avisos"].append("SIN_COMPARACION")
                return salida
            try:
                # Mantener el comparador separado de la prioridad de revisión.
                res["urgencia_experimental"] = str(
                    clasificador.predict([res["transcripcion"]])[0]
                )
            except Exception:
                log.exception("Comparador TF-IDF no disponible")
                salida["avisos"].append("SIN_COMPARACION")
        return salida
    except (ValueError, TypeError, KeyError):
        return salida
