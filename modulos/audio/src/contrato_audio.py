from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import numpy as np

SAMPLE_RATE = 16_000
CHUNK_LENGTH_S = 30
STRIDE_LENGTH_S = 5
SILENCE_PEAK_THRESHOLD = 1e-5


def validar_entrada(entrada: Mapping[str, Any]) -> None:
    required = {"entrada_id", "ruta", "idioma"}
    missing = required - set(entrada)
    if missing:
        raise ValueError(f"Faltan campos de entrada: {sorted(missing)}")
    for field in ("entrada_id", "ruta", "idioma"):
        if not isinstance(entrada[field], str) or not entrada[field].strip():
            raise ValueError(f"{field} debe ser texto no vacío.")
    if entrada["idioma"].strip().lower() != "es":
        raise ValueError("El contrato de audio actual solo acepta idioma 'es'.")


def _error_audio(detail: str) -> dict[str, Any]:
    return {
        "estado": "ERROR",
        "resultado": None,
        "aviso": "AUDIO_INVALIDO",
        "detalle": detail,
    }


def _resolve_audio_path(audio_root: Path, relative_path: str) -> Path:
    candidate = Path(relative_path)
    if candidate.is_absolute():
        raise ValueError("ruta debe ser relativa a la carpeta de audio.")
    root = Path(audio_root).resolve()
    resolved = (root / candidate).resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("ruta no puede salir de la carpeta de audio.")
    return resolved


def _chunks_temporales_validos(result: Mapping[str, Any], duration_s: float) -> bool:
    chunks = result.get("chunks")
    if not isinstance(chunks, list) or not chunks:
        return False
    previous_start = -1.0
    previous_end = -1.0
    for chunk in chunks:
        if not isinstance(chunk, Mapping):
            return False
        timestamp = chunk.get("timestamp")
        if not isinstance(timestamp, (tuple, list)) or len(timestamp) != 2:
            return False
        start, end = timestamp
        if start is None or end is None:
            return False
        try:
            start_s, end_s = float(start), float(end)
        except (TypeError, ValueError):
            return False
        if (
            start_s < previous_start
            or start_s < 0
            or start_s < previous_end
            or end_s < start_s
            or end_s > duration_s + 0.5
        ):
            return False
        previous_start = start_s
        previous_end = end_s
    return True


def predecir_entrada(
    entrada: Mapping[str, Any],
    transcriber: Callable[..., Any],
    audio_root: Path,
) -> dict[str, Any]:
    validar_entrada(entrada)
    try:
        audio_path = _resolve_audio_path(audio_root, entrada["ruta"])
    except ValueError as error:
        return _error_audio(str(error))
    if not audio_path.is_file():
        return _error_audio(f"No se encontró el archivo de audio: {entrada['ruta']}")

    try:
        import soundfile as sf
        info = sf.info(audio_path)
        if (
            info.format != "WAV"
            or info.subtype != "PCM_16"
            or info.samplerate != SAMPLE_RATE
            or info.channels != 1
        ):
            return _error_audio(
                "Se requiere un WAV PCM16 mono a 16 kHz; normaliza el audio "
                "en el backend antes de enviarlo."
            )
        audio, sample_rate = sf.read(audio_path, dtype="float32")
    except (OSError, RuntimeError, sf.LibsndfileError) as error:
        return _error_audio(f"No se pudo leer el WAV: {error}")

    if (
        sample_rate != SAMPLE_RATE
        or audio.ndim != 1
        or audio.size == 0
        or not np.isfinite(audio).all()
    ):
        return _error_audio("El WAV está vacío o contiene muestras no válidas.")

    duration_s = float(audio.size / sample_rate)
    peak = float(np.max(np.abs(audio)))
    if peak <= SILENCE_PEAK_THRESHOLD:
        return {
            "estado": "SIN_DATOS",
            "resultado": None,
            "aviso": "SIN_VOZ",
        }

    transcription_result = transcriber(
        {"array": audio, "sampling_rate": sample_rate},
        return_timestamps="word",
        generate_kwargs={
            "language": "spanish",
            "task": "transcribe",
            "num_beams": 1,
            "do_sample": False,
        },
    )
    if isinstance(transcription_result, str):
        text = transcription_result.strip()
        timestamps_present = False
        timestamps_valid = False
    elif isinstance(transcription_result, Mapping):
        text = str(transcription_result.get("text", "")).strip()
        timestamps_present = "chunks" in transcription_result
        timestamps_valid = _chunks_temporales_validos(
            transcription_result, duration_s
        )
    else:
        raise TypeError("El transcriptor debe devolver texto o un objeto con 'text'.")

    clipped_fraction = float(np.mean(np.abs(audio) >= 0.999))
    rms = float(np.sqrt(np.mean(np.square(audio, dtype=np.float64))))
    quality_doubtful = (
        not text
        or clipped_fraction > 0.01
        or rms < 0.003
        or duration_s < 0.25
        or (timestamps_present and not timestamps_valid)
        or duration_s > CHUNK_LENGTH_S
    )
    result = {
        "transcripcion": text,
        "idioma": "es",
        "duracion_s": round(duration_s, 3),
        "calidad": "DUDOSA" if quality_doubtful else "APTA",
    }
    if quality_doubtful:
        return {
            "estado": "REVISAR",
            "resultado": result,
            "aviso": "AUDIO_DUDOSO",
        }
    return {"estado": "OK", "resultado": result, "aviso": None}


def adaptar_a_polmar(
    respuesta_audio: Mapping[str, Any],
    entrada_id: str,
    reporte_id: str,
) -> dict[str, str]:
    result = respuesta_audio.get("resultado")
    if respuesta_audio.get("estado") != "OK" or not isinstance(result, Mapping):
        raise ValueError(
            "Solo se adapta a Polmar una transcripción con estado OK; "
            "resuelve primero SIN_DATOS, REVISAR o ERROR."
        )
    text = result.get("transcripcion")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("No se puede adaptar una transcripción vacía.")
    if (
        not isinstance(entrada_id, str)
        or not entrada_id.strip()
        or not isinstance(reporte_id, str)
        or not reporte_id.strip()
    ):
        raise ValueError("Se requieren entrada_id y reporte_id para conservar el vínculo.")
    return {
        "entrada_id": f"{entrada_id}-t1",
        "entrada_audio_id": entrada_id,
        "reporte_id": reporte_id,
        "texto": text,
        "idioma": str(result.get("idioma", "es")),
        "origen": "TRANSCRIPCION",
    }


def confirmar_transcripcion_humana(
    respuesta_audio: Mapping[str, Any],
    texto_confirmado: str,
) -> dict[str, Any]:
    result = respuesta_audio.get("resultado")
    if respuesta_audio.get("estado") != "REVISAR" or not isinstance(result, Mapping):
        raise ValueError("Solo se confirma manualmente una transcripción en REVISAR.")
    if not isinstance(texto_confirmado, str) or not texto_confirmado.strip():
        raise ValueError("La transcripción confirmada no puede estar vacía.")
    return {
        "estado": "OK",
        "resultado": {
            "transcripcion": texto_confirmado.strip(),
            "idioma": str(result.get("idioma", "es")),
            "duracion_s": result.get("duracion_s"),
            "calidad": "APTA",
        },
        "aviso": None,
        "revision_humana": True,
    }


def crear_revision_humana(
    entrada_audio_id: str,
    reporte_id: str,
    texto_corregido: str,
    revision: int = 2,
) -> dict[str, str]:
    if not isinstance(revision, int) or revision < 2:
        raise ValueError("Una corrección humana debe ser una revisión desde t2.")
    if (
        not isinstance(entrada_audio_id, str)
        or not entrada_audio_id.strip()
        or not isinstance(reporte_id, str)
        or not reporte_id.strip()
    ):
        raise ValueError("Se requieren entrada_audio_id y reporte_id.")
    if not isinstance(texto_corregido, str) or not texto_corregido.strip():
        raise ValueError("La corrección humana no puede estar vacía.")
    return {
        "entrada_id": f"{entrada_audio_id}-t{revision}",
        "entrada_audio_id": entrada_audio_id,
        "reporte_id": reporte_id,
        "texto": texto_corregido.strip(),
        "idioma": "es",
        "origen": "TRANSCRIPCION",
        "revision_humana": True,
    }


def crear_transcriptor_whisper(
    model_path: Path,
    device: str = "cpu",
) -> Callable[..., Any]:
    model_path = Path(model_path)
    if not model_path.is_dir():
        raise FileNotFoundError(
            f"El modelo Whisper local no existe o no es una carpeta: {model_path}"
        )
    if device not in {"cpu", "cuda"}:
        raise ValueError("device debe ser 'cpu' o 'cuda'.")

    import torch
    from transformers import pipeline

    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("Se solicitó CUDA, pero PyTorch no detecta una GPU.")
    return pipeline(
        "automatic-speech-recognition",
        model=str(model_path),
        device=0 if device == "cuda" else -1,
        dtype=torch.float16 if device == "cuda" else torch.float32,
        chunk_length_s=CHUNK_LENGTH_S,
        stride_length_s=STRIDE_LENGTH_S,
    )
