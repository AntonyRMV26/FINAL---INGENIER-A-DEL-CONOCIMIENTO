from __future__ import annotations

import io
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

SAMPLE_RATE = 16_000


def convertir_a_wav16k(audio_path: Path, output_dir: Path) -> Path:
    audio_path = Path(audio_path)
    if not audio_path.is_file():
        raise FileNotFoundError(f"No se encontró el audio: {audio_path}")

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise RuntimeError(
            "FFmpeg no está disponible en PATH; no se puede normalizar el audio."
        )

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    suffix = audio_path.suffix.lower().lstrip(".") or "sin_extension"
    output_path = output_dir / f"{audio_path.stem}__{suffix}_16k_mono.wav"
    if (
        output_path.is_file()
        and output_path.stat().st_mtime_ns >= audio_path.stat().st_mtime_ns
    ):
        return output_path

    with tempfile.NamedTemporaryFile(
        prefix=f"{audio_path.stem}_",
        suffix=".wav",
        dir=output_dir,
        delete=False,
    ) as temporary_file:
        temporary_path = Path(temporary_file.name)

    command = [
        ffmpeg,
        "-nostdin",
        "-y",
        "-v",
        "error",
        "-i",
        str(audio_path),
        "-map",
        "0:a:0",
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(SAMPLE_RATE),
        "-c:a",
        "pcm_s16le",
        "-f",
        "wav",
        str(temporary_path),
    ]
    try:
        subprocess.run(command, check=True, capture_output=True)
        os.replace(temporary_path, output_path)
    except subprocess.CalledProcessError as ffmpeg_error:
        detail = (ffmpeg_error.stderr or b"").decode(
            "utf-8",
            errors="replace",
        ).strip()
        message = (
            f"FFmpeg no pudo convertir {audio_path}."
            f"{' Detalle: ' + detail if detail else ''}"
        )
        raise ValueError(message) from ffmpeg_error
    finally:
        temporary_path.unlink(missing_ok=True)
    return output_path


def leer_audio(audio_path: Path) -> tuple[np.ndarray, int]:
    audio_path = Path(audio_path)
    if not audio_path.is_file():
        raise FileNotFoundError(f"No se encontró el audio: {audio_path}")

    try:
        audio, sample_rate = sf.read(audio_path, dtype="float32")
        return np.asarray(audio, dtype=np.float32), int(sample_rate)
    except sf.LibsndfileError as soundfile_error:
        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg is None:
            raise RuntimeError(
                f"El formato de {audio_path} no es compatible con SoundFile. "
                "Instala FFmpeg y asegúrate de que esté disponible en PATH, "
                "o convierte el audio a WAV PCM."
            ) from soundfile_error

        command = [
            ffmpeg,
            "-nostdin",
            "-v",
            "error",
            "-i",
            str(audio_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE),
            "-c:a",
            "pcm_s16le",
            "-f",
            "wav",
            "pipe:1",
        ]
        try:
            converted = subprocess.run(
                command,
                check=True,
                capture_output=True,
            )
        except subprocess.CalledProcessError as ffmpeg_error:
            detail = (ffmpeg_error.stderr or b"").decode(
                "utf-8",
                errors="replace",
            ).strip()
            message = (
                f"FFmpeg no pudo decodificar {audio_path}."
                f"{' Detalle: ' + detail if detail else ''}"
            )
            raise ValueError(message) from ffmpeg_error

        try:
            audio, sample_rate = sf.read(
                io.BytesIO(converted.stdout),
                dtype="float32",
            )
        except sf.LibsndfileError as converted_error:
            raise RuntimeError(
                f"FFmpeg no generó un WAV válido al convertir {audio_path}."
            ) from converted_error
        return np.asarray(audio, dtype=np.float32), int(sample_rate)
