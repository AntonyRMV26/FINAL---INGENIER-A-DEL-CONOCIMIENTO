from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence

import jiwer
from num2words import num2words


def normalizar(texto: str) -> str:
    if not isinstance(texto, str):
        raise TypeError("El texto debe ser una cadena.")

    texto = unicodedata.normalize("NFC", texto.lower())
    texto = re.sub(
        r"(\d+)[.,](\d+)",
        lambda match: (
            f" {num2words(int(match.group(1)), lang='es')} punto "
            f"{num2words(int(match.group(2)), lang='es')} "
        ),
        texto,
    )
    texto = re.sub(
        r"\d+",
        lambda match: f" {num2words(int(match.group()), lang='es')} ",
        texto,
    )
    texto = re.sub(r"[^\w\sáéíóúüñ]", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def _normalizar_pares(
    referencias: Sequence[str],
    hipotesis: Sequence[str],
) -> tuple[list[str], list[str]]:
    if len(referencias) != len(hipotesis):
        raise ValueError("Referencias e hipótesis deben tener la misma longitud.")
    if not referencias:
        raise ValueError("Se necesita al menos un par de textos para evaluar.")

    referencias_norm = [normalizar(texto) for texto in referencias]
    hipotesis_norm = [normalizar(texto) for texto in hipotesis]
    if any(not texto for texto in referencias_norm):
        raise ValueError(
            "La referencia no puede estar vacía; evalúa los silencios por separado."
        )
    return referencias_norm, hipotesis_norm


def metricas_error_asr(
    referencias: Sequence[str],
    hipotesis: Sequence[str],
) -> dict[str, int | float]:
    referencias_norm, hipotesis_norm = _normalizar_pares(
        referencias,
        hipotesis,
    )
    palabras = jiwer.process_words(referencias_norm, hipotesis_norm)
    caracteres = jiwer.process_characters(referencias_norm, hipotesis_norm)
    return {
        "n": len(referencias_norm),
        "wer": float(palabras.wer),
        "cer": float(caracteres.cer),
        "sustituciones_palabras": int(palabras.substitutions),
        "eliminaciones_palabras": int(palabras.deletions),
        "inserciones_palabras": int(palabras.insertions),
        "palabras_referencia": int(palabras.hits + palabras.substitutions + palabras.deletions),
    }


def wer(referencias: Sequence[str], hipotesis: Sequence[str]) -> float:
    return float(metricas_error_asr(referencias, hipotesis)["wer"])


def cer(referencias: Sequence[str], hipotesis: Sequence[str]) -> float:
    return float(metricas_error_asr(referencias, hipotesis)["cer"])
