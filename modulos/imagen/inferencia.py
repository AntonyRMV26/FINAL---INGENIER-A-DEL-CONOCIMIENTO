"""Inferencia del módulo de IMAGEN de SIRA (contrato 1.0).

Expone `cargar_modelo(ruta_artefactos)` y `predecir(modelo, entrada)`.
Funciona en CPU con ONNX Runtime, sin red y sin TensorFlow.

`preprocesar_imagen` es la ÚNICA función de preprocesamiento del proyecto:
el notebook de entrenamiento la importa de aquí.
"""
from __future__ import annotations

import json
import math
import warnings
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

CONTRATO = "1.0"
MODULO = "imagen"
VERSION = "1.0.0"
CLASES = ["LEVE", "POCO_O_NULO", "SEVERO"]  # orden de salida de la red
TAMANO = 224
UMBRAL_DEFECTO = 0.5
MAX_BYTES = 8 * 1024 * 1024      # límite del piloto (SIRA p. 12)
MAX_PIXELES = 20_000_000
FORMATOS = {"JPEG", "PNG"}


def preprocesar_imagen(imagen: Image.Image, tamano: int = TAMANO) -> np.ndarray:
    """Orienta por EXIF, convierte a RGB y redimensiona (bilineal, sin recorte).

    Devuelve uint8 (tamano, tamano, 3) en rango 0-255. La normalización ImageNet
    NO se aplica aquí: EfficientNetB0 de Keras la incluye dentro del grafo, y
    repetirla fuera degradaría el modelo sin lanzar ningún error.
    """
    imagen = ImageOps.exif_transpose(imagen)
    if imagen.mode in ("RGBA", "LA", "P"):
        # La transparencia se compone sobre blanco para no inventar negro.
        rgba = imagen.convert("RGBA")
        fondo = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        imagen = Image.alpha_composite(fondo, rgba)
    imagen = imagen.convert("RGB").resize((tamano, tamano), Image.Resampling.BILINEAR)
    return np.asarray(imagen, dtype=np.uint8)


def cargar_modelo(ruta_artefactos: Path) -> dict:
    """Carga una sola vez el modelo ONNX y su configuración.

    Lanza una excepción si el paquete está incompleto o es incompatible:
    es un fallo de despliegue, no de una entrada.
    """
    import onnxruntime as ort

    ruta = Path(ruta_artefactos)
    leer = lambda nombre: json.loads((ruta / nombre).read_text(encoding="utf-8"))
    config, etiquetas = leer("config.json"), leer("etiquetas.json")
    # La ejecución de Colab guardó la decisión y el preprocesamiento en config.json.
    if "preprocesamiento" in config:
        visual = config["preprocesamiento"]
        decision = config["decision"]
        etiquetas = etiquetas["clases"]
        if visual["tamano"] != [TAMANO, TAMANO] or visual["layout"] != "NHWC":
            raise ValueError("Formato de entrada incompatible")
        tamano = TAMANO
        umbral = decision["umbral_abstencion"]
        lado_minimo = decision["min_lado_px"]
        draft = visual["draft_jpeg_min_lado"]
    else:
        tamano = int(config["tamano"])
        umbral = leer("umbrales.json")["abstencion"]
        lado_minimo, draft = 0, None

    if etiquetas != CLASES:
        raise ValueError(f"Orden de clases incompatible: {etiquetas} != {CLASES}")
    if config["version"] != VERSION:
        raise ValueError(f"Versión de paquete incompatible: {config['version']}")

    opciones = ort.SessionOptions()
    opciones.intra_op_num_threads = 2
    sesion = ort.InferenceSession(
        str(ruta / "modelo.onnx"), opciones, providers=["CPUExecutionProvider"]
    )
    if len(sesion.get_inputs()) != 1 or sesion.get_inputs()[0].shape[1:] != [tamano, tamano, 3]:
        raise ValueError("El modelo ONNX debe recibir solamente imágenes NHWC")
    return {
        "sesion": sesion,
        "entrada": sesion.get_inputs()[0].name,
        "tamano": tamano,
        "umbral": float(umbral),
        "lado_minimo": lado_minimo,
        "draft": draft,
    }


def _respuesta(entrada_id, estado: str, resultado=None, avisos=None) -> dict:
    """Construye la envoltura común del contrato 1.0."""
    return {
        "contrato": CONTRATO,
        "modulo": MODULO,
        "version": VERSION,
        "entrada_id": entrada_id,
        "estado": estado,
        "resultado": resultado,
        "avisos": avisos or [],
    }


def _leer_imagen(ruta: Path, tamano: int, draft=None):
    """Valida peso, formato, dimensiones e integridad, y preprocesa."""
    if ruta.stat().st_size > MAX_BYTES:
        raise ValueError("archivo demasiado grande")
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(ruta) as imagen:
            if imagen.format not in FORMATOS:
                raise ValueError("formato no admitido")
            if imagen.width * imagen.height > MAX_PIXELES:
                raise ValueError("demasiados píxeles")
            lado = min(imagen.size)
            if draft and imagen.format == "JPEG" and lado > draft:
                imagen.draft("RGB", (draft, draft))
            imagen.load()
            if draft:
                # Reproducir el procesamiento de la ejecución original, incluso para PNG con alfa.
                rgb = ImageOps.exif_transpose(imagen).convert("RGB")
                pixeles = np.asarray(rgb.resize((tamano, tamano), Image.Resampling.BILINEAR))
            else:
                pixeles = preprocesar_imagen(imagen, tamano)
            return pixeles, lado


def predecir(modelo: dict, entrada: dict) -> dict:
    """Clasifica una fotografía. Nunca lanza excepciones por una mala entrada.

    Estados: OK, REVISAR (score máximo bajo el umbral), ERROR, SIN_DATOS.
    """
    entrada = entrada if isinstance(entrada, dict) else {}
    entrada_id = entrada.get("entrada_id")
    ruta = entrada.get("ruta")
    if ruta is None or (isinstance(ruta, str) and not ruta.strip()):
        return _respuesta(entrada_id, "SIN_DATOS", avisos=["RUTA_NO_PROPORCIONADA"])

    try:
        pixeles, lado = _leer_imagen(Path(ruta), modelo["tamano"], modelo.get("draft"))
    except Exception:  # cualquier fallo de lectura es una imagen inválida
        return _respuesta(entrada_id, "ERROR", avisos=["IMAGEN_INVALIDA"])

    try:
        lote = pixeles[None].astype(np.float32)
        probas = modelo["sesion"].run(None, {modelo["entrada"]: lote})[0][0]
        scores = {clase: float(p) for clase, p in zip(CLASES, probas)}
        if (len(probas) != len(CLASES) or not all(0 <= v <= 1 for v in scores.values())
                or not math.isclose(sum(scores.values()), 1.0, abs_tol=1e-3)):
            raise ValueError("salida no válida")
    except Exception:
        return _respuesta(entrada_id, "ERROR", avisos=["FALLO_INFERENCIA"])

    scores = {c: scores[c] for c in ("POCO_O_NULO", "LEVE", "SEVERO")}
    mejor = max(scores, key=scores.get)
    baja_resolucion = lado < modelo.get("lado_minimo", 0)
    if scores[mejor] < modelo["umbral"] or baja_resolucion:
        resultado = {"severidad": None, "scores": scores, "calidad": "DUDOSA"}
        avisos = ["EVIDENCIA_INSUFICIENTE"]
        if baja_resolucion:
            avisos.append("RESOLUCION_BAJA")
        return _respuesta(entrada_id, "REVISAR", resultado, avisos)
    resultado = {"severidad": mejor, "scores": scores, "calidad": "APTA"}
    return _respuesta(entrada_id, "OK", resultado)


if __name__ == "__main__":
    import sys

    base = Path(__file__).resolve().parent
    solicitud = {"entrada_id": "CLI-1", "ruta": sys.argv[1] if len(sys.argv) > 1 else None}
    print(json.dumps(predecir(cargar_modelo(base / "artefactos"), solicitud),
                     ensure_ascii=False, indent=2, allow_nan=False))
